import os
import re
import time
import subprocess
import json
from datetime import datetime
import requests
from elasticsearch import Elasticsearch

host = "glasgow.social"
platform = "mastodon"
LIMIT = 2
MIN_ID = None  # optional
MAX_ID = None  # optional
ELASTICSEARCH_host = os.environ.get("ELASTICSEARCH_host", "https://localhost:9200")
ES_INDEX = os.environ.get("ES_INDEX", "formatted-posts")

params = {
    "local": "true",
    "remote": "false",
    "limit": LIMIT
}

if MIN_ID:
    params["min_id"] = MIN_ID
if MAX_ID:
    params["max_id"] = MAX_ID
    
es = Elasticsearch(
    hosts=["https://localhost:9200"],
    basic_auth=("elastic", "elastic"),
    verify_certs=False,
    ssl_show_warn=False
)

# -------------- Helper Functions --------------
def sanitize_index_name(name):
    import re
    return re.sub(r'[^a-z0-9_]', '_', name.lower())


def dump_post(post):
    return json.dumps(post, default=lambda o: o.isoformat() if isinstance(o, datetime) else None)


# -------------- Test Processor --------------
def test_processor_empty_body():
    result = subprocess.run([
        "fission", "fn", "test",
        "--name", "post-processor",
        "--method", "POST",
        "-b", ""
    ], capture_output=True, text=True)
    output = json.loads(re.search(r'({.*})', result.stderr).group(1))
    assert output.get("status") == "error", "Error is not caught."
    assert output.get("error") == "Invalid or empty task data", "Response error is incorrect."
    print("✅ Successfully processed empty task data.")


def test_processor_wrong_body_format():
    result = subprocess.run([
        "fission", "fn", "test",
        "--name", "post-processor",
        "--method", "POST",
        "-b", "test_data"
    ], capture_output=True, text=True)
    output = json.loads(re.search(r'({.*})', result.stderr).group(1))
    assert output.get("status") == "error", "Error is not caught."
    print("✅ Successfully processed wrong format data.")


def test_processor_empty_posts():
    es_index = sanitize_index_name(f"{platform}_{host}")
    json_data = dump_post({
        'platform': platform,
        'host': host,
        'posts': []
    })
    
    result = subprocess.run([
        "fission", "fn", "test",
        "--name", "post-processor",
        "--method", "POST",
        "-b", json_data
    ], capture_output=True, text=True)
    output = json.loads(result.stdout)
    assert output.get("status") == "empty", "Process incorrectly."
    assert output.get("details") == "No posts to process", "Response details are wrong."
    es.options(ignore_status=[400, 404]).indices.delete(index=es_index)
    print("✅ Succeessfully process empty posts.")
    

def test_processor_empty_content():
    es_index = sanitize_index_name(f"{platform}_{host}")
    json_data = dump_post({
        'platform': platform,
        'host': host,
        'posts': [{"content": ""}]
    })
    
    result = subprocess.run([
        "fission", "fn", "test",
        "--name", "post-processor",
        "--method", "POST",
        "-b", json_data
    ], capture_output=True, text=True)
    output = json.loads(result.stdout)
    assert output.get("status") == "empty", "Process incorrectly."
    assert output.get("details") == "No valid posts with content to process", "Response details are wrong."
    es.options(ignore_status=[400, 404]).indices.delete(index=es_index)
    print("✅ Succeessfully process empty content.")


def test_processor_success():
    es_index = sanitize_index_name(f"{platform}_{host}")
    es.options(ignore_status=[400, 404]).indices.delete(index=es_index)

    response = requests.get(f"https://{host}/api/v1/timelines/public", params=params)
    assert response.status_code == 200, f"Failed to fetch posts: {response.status_code} {response.text}"

    posts = response.json()
    assert len(posts) > 0, "No posts fetched from Mastodon"

    json_data = dump_post({
        'platform': platform,
        'host': host,
        'posts': posts
    })

    print("[>] Invoking processor via Fission...")
    result = subprocess.run([
        "fission", "fn", "test",
        "--name", "post-processor",
        "--method", "POST",
        "-b", json_data
    ], capture_output=True, text=True)

    output = json.loads(result.stdout)
    assert output.get("status") == "success", "Process incorrectly."
    assert output.get("processed_count") == LIMIT, "Processed count mismatch."

    print("✅ Succeessfully process data and insert into ElasticSearch.")
