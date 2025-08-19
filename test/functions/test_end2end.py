import os
import requests
import redis
import time
import json
from elasticsearch import Elasticsearch

# --- Configuration from ENV or default ---
FISSION_URL = os.environ.get("FISSION_CREATE_JOB_URL", "http://127.0.0.1:9090/job/create")
CHECK_URL_BASE = os.environ.get("FISSION_CHECK_JOB_URL", "http://127.0.0.1:9090/job/check?id=")
REDIS_HOST = os.environ.get("REDIS_HOST", "localhost")
REDIS_PORT = int(os.environ.get("REDIS_PORT", 6379))
REDIS_PASSWORD = os.environ.get("REDIS_PASSWORD")
ELASTICSEARCH_HOST = os.environ.get("ELASTICSEARCH_HOST", "https://localhost:9200")
ES_INDEX = os.environ.get("ES_INDEX", "formatted-posts")

# --- Test Payload ---
payload = {
    "start_date": "2024-12-02",
    "end_date": "2024-12-02",
    "host": "glasgow.social",
    "platform": "mastodon"
}

# --- Helper Functions ---
def sanitize_index_name(name):
    import re
    return re.sub(r'[^a-z0-9_]', '_', name.lower())


def wait_for_job_completion(job_id, timeout=90):
    check_url = f"{CHECK_URL_BASE}{job_id}"
    for _ in range(timeout):
        resp = requests.get(check_url)
        if resp.status_code == 200:
            job_info = resp.json()
            status = job_info.get("status")
            if status in ["completed", "completed_with_errors"]:
                return job_info
        time.sleep(1)
    raise TimeoutError("Job did not complete within timeout")


def wait_for_es_docs(es_client, index_name, expected_count, timeout=60):
    for _ in range(timeout):
        try:
            resp = es_client.count(index=index_name)
            if resp["count"] >= expected_count:
                return True
        except:
            pass
        time.sleep(1)
    return False


def get_fetched_post_count_from_redis(redis_client, key, date_str):
    raw = redis_client.hget(key, date_str)
    assert raw, "No task info in Redis for date"
    task_data = json.loads(raw)
    assert task_data.get("status") == "completed", f"Task not completed: {task_data.get('status')}"
    return int(task_data.get("posts_fetched", 0))


# --- Test Case ---
def test_end_to_end_pipeline():
    redis_client = redis.StrictRedis(
        host=REDIS_HOST,
        port=REDIS_PORT,
        password=REDIS_PASSWORD,
        decode_responses=True
    )
    es = Elasticsearch(
        hosts=[ELASTICSEARCH_HOST],
        basic_auth=("elastic", "elastic"),
        verify_certs=False,
        ssl_show_warn=False
    )
    assert es.ping(), "Cannot connect to Elasticsearch"

    platform = payload["platform"]
    host = payload["host"]
    date_str = payload["start_date"]
    redis_day_task_key = f"day_tasks:{platform}:{host}"
    es_index = sanitize_index_name(f"{platform}_{host}")

    # --- Clear any existing test data ---
    redis_client.hdel(redis_day_task_key, date_str)
    es.indices.delete(index=es_index, ignore=[400, 404])
    # --- Step 1: Trigger job ---
    print("Creating job...")
    response = requests.post(FISSION_URL, json=payload)
    assert response.status_code in [200, 202], response.text
    job_id = response.json().get("job_id")
    assert job_id, "Job ID missing from response"
    print(f"Job: {job_id} created.")

    # --- Step 2: Wait for job to complete ---
    print("Crawling data...(waiting for 3 mins at most)")
    job_info = wait_for_job_completion(job_id, 180)
    job_status = job_info.get("status")
    assert job_status == "completed", f"Day task status: {job_status}"
    print(f"Job: {job_id} completed.")

    # --- Step 3: Check Redis day task for fetched post count ---
    fetched_post_count = get_fetched_post_count_from_redis(redis_client, redis_day_task_key, date_str)
    assert fetched_post_count > 0, "No posts fetched in Redis record"
    print(f"{fetched_post_count} posts fetched.")

    # --- Step 4: Wait for Elasticsearch doc count to match ---
    print("Processing data...(waiting for 3 mins at most)")
    assert wait_for_es_docs(es, es_index, fetched_post_count, 180), "ES documents not ready"
    actual_count = es.count(index=es_index)["count"]

    # --- Final Assertion ---
    assert actual_count == fetched_post_count, f"Mismatch: ES has {actual_count}, expected {fetched_post_count}"
    print(f"{actual_count} posts inserted into elastic search with index: {es_index}.")

    # --- Cleanup ---
    print("Cleanup...")
    redis_client.hdel(redis_day_task_key, date_str)
    es.indices.delete(index=es_index, ignore=[400, 404])
    print("✅ All checks passed in End2End test (harvest+initial process).")
