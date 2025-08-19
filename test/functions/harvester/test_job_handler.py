import requests
import redis
from datetime import datetime, timedelta
import os

# --- Configuration from ENV or default ---
FISSION_URL = os.environ.get("FISSION_CREATE_JOB_URL", "http://127.0.0.1:9090/job/create")
CHECK_URL_BASE = os.environ.get("FISSION_CHECK_JOB_URL", "http://127.0.0.1:9090/job/check?id=")
REDIS_HOST = os.environ.get("REDIS_HOST", "localhost")
REDIS_PORT = int(os.environ.get("REDIS_PORT", 6379))
REDIS_PASSWORD = os.environ.get("REDIS_PASSWORD")

payload = {
    "start_date": "2024-12-01",
    "end_date": "2024-12-03",
    "host": "example.social",
    "platform": "mastodon"
}

def log(msg):
    print(msg)


def test_job_with_missing_param():
    log("Testing missing parameter...")
    payload_missing_param = {
        "start_date": "2024-12-01",
        "host": "example.social",
        "platform": "mastodon"
    }
    response = requests.post(FISSION_URL, headers={"Content-Type": "application/json"}, json=payload_missing_param)
    assert response.status_code == 400, "Missing required parameter should return 400"
    log("✅ Succeessfully catch missing parameter error.")


def test_job_with_wrong_platform():
    log("Testing wrong platform...")
    payload_wrong_platform = {
        "start_date": "2024-12-01",
        "end_date": "2024-12-03",
        "host": "example.social",
        "platform": "mastodon_fake"
    }
    response = requests.post(FISSION_URL, headers={"Content-Type": "application/json"}, json=payload_wrong_platform)
    assert response.status_code == 400, "Invalid platform should return 400"
    log("✅ Successfully caught wrong platform error.")


def test_job_with_wrong_date_format():
    log("Testing wrong date format...")
    payload_wrong_date_format = {
        "start_date": "2024_12_01",
        "end_date": "2024-12-03",
        "host": "example.social",
        "platform": "mastodon"
    }
    response = requests.post(FISSION_URL, headers={"Content-Type": "application/json"}, json=payload_wrong_date_format)
    assert response.status_code == 400, "Wrong date format should return 400"
    log("✅ Successfully caught wrong date format error.")


def test_job_with_exceed_date():
    log("Testing exceed date...")
    payload_exceed_date = {
        "start_date": "2024-12-01",
        "end_date": "2026-12-03",
        "host": "example.social",
        "platform": "mastodon"
    }
    response = requests.post(FISSION_URL, headers={"Content-Type": "application/json"}, json=payload_exceed_date)
    assert response.status_code == 400, "Exceeding date range should return 400"
    log("✅ Successfully caught exceed date error.")


def test_job_success():

    log("[1] Sending job creation request...")
    response = requests.post(FISSION_URL, headers={"Content-Type": "application/json"}, json=payload)
    assert response.status_code == 202, f"Job creation failed: {response.text}"
    data = response.json()
    job_id = data.get("job_id")
    assert job_id, "No job_id returned."
    log(f"✅ Job created: {job_id}")

    # Connect to Redis
    log("[2] Connecting to Redis...")
    r = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, password=REDIS_PASSWORD, decode_responses=True)

    # Validate job content
    log("[3] Validating job content in Redis...")
    job_key = f"job:{job_id}"
    job_data = r.hgetall(job_key)
    expected_fields = {
        "start_date": payload["start_date"],
        "end_date": payload["end_date"],
        "host": payload["host"],
        "platform": payload["platform"]
    }
    for field, expected in expected_fields.items():
        actual = job_data.get(field)
        assert actual == expected, f"Mismatch in Redis field '{field}': expected '{expected}', got '{actual}'"
    log("✅ Job data matches payload.")

    # Validate day_tasks
    log("[4] Validating day_tasks content in Redis...")
    start_date = datetime.strptime(payload["start_date"], "%Y-%m-%d")
    end_date = datetime.strptime(payload["end_date"], "%Y-%m-%d")
    expected_days = [(start_date + timedelta(days=i)).strftime("%Y-%m-%d") for i in range((end_date - start_date).days + 1)]
    day_tasks_key = f"day_tasks:{payload['platform']}:{payload['host']}"
    day_tasks_data = r.hgetall(day_tasks_key)
    for day in expected_days:
        assert day in day_tasks_data, f"Missing day task entry in Redis: {day}"
    log("✅ Day tasks match expected dates.")

    # Check job API
    log("[5] Checking job status via HTTP...")
    check_response = requests.get(f"{CHECK_URL_BASE}{job_id}")
    assert check_response.status_code == 200, f"check_job failed: {check_response.text}"
    check_data = check_response.json()
    assert check_data.get("job_id") == job_id, "check_job returned wrong job_id"
    assert check_data.get("start_date") == payload["start_date"], "check_job: start_date mismatch"
    assert check_data.get("end_date") == payload["end_date"], "check_job: end_date mismatch"
    assert check_data.get("progress", {}).get("total_days") == len(expected_days), "check_job: progress data invalid"
    log("✅ check_job endpoint returned valid response.")


    # Cleanup
    log("[6] Cleaning up Redis keys...")
    r.delete(job_key)
    for day in expected_days:
        r.hdel(day_tasks_key, day)
    log("✅ Cleanup complete.")

    log("✅ All checks passed.")
