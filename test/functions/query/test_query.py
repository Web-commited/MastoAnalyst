import subprocess
import json
from datetime import datetime


def dump_post(post):
    return json.dumps(post, default=lambda o: o.isoformat() if isinstance(o, datetime) else None)


def test_get_income_sentiment():
    result = subprocess.run([
        "fission", "fn", "test",
        "--name", "get-income-sentiment",
        "--method", "GET",
    ], capture_output=True, text=True)
    output = json.loads(result.stdout)
    assert output.get("status") == "success", "Process incorrectly."
    print("✅ Succeessfully get data using get-income-sentiment")


def test_get_population_edu_income():
    result = subprocess.run([
        "fission", "fn", "test",
        "--name", "get-population-edu-income",
        "--method", "GET",
    ], capture_output=True, text=True)
    output = json.loads(result.stdout)
    assert output.get("status") == "success", "Process incorrectly."
    print("✅ Succeessfully get data using get-population-edu-income")


def test_get_post_trend():
    json_data = dump_post({"index": "mastodon_sentiment_analysis_combined"})
    result = subprocess.run([
        "fission", "fn", "test",
        "--name", "get-post-trend",
        "--method", "POST",
        "-b", json_data
    ], capture_output=True, text=True)
    output = json.loads(result.stdout)
    assert output.get("status") == "success", "Process incorrectly."
    print("✅ Succeessfully get data using get-post trend")


def test_happysad():
    json_data = dump_post({"index": "mastodon_sentiment_analysis_combined"})
    result = subprocess.run([
        "fission", "fn", "test",
        "--name", "happysad",
        "--method", "POST",
        "-b", json_data
    ], capture_output=True, text=True)
    output = json.loads(result.stdout)
    assert output.get("status") == "success", "Process incorrectly."
    print("✅ Succeessfully get data using happysad")


def test_party():
    json_data = dump_post({
        "index": "mastodon_sentiment_analysis_combined",
        "keywords": [
            "Liberal Party",
        ]
    })
    result = subprocess.run([
        "fission", "fn", "test",
        "--name", "party",
        "--method", "POST",
        "-b", json_data
    ], capture_output=True, text=True)
    output = json.loads(result.stdout)
    assert output.get("status") == "success", "Process incorrectly."
    print("✅ Succeessfully get data using party")


def test_trump():
    json_data = dump_post({
        "index": "mastodon_sentiment_analysis_combined",
        "keywords": [
            "Trump",
        ]
    })
    result = subprocess.run([
        "fission", "fn", "test",
        "--name", "trump",
        "--method", "POST",
        "-b", json_data
    ], capture_output=True, text=True)
    output = json.loads(result.stdout)
    assert output.get("status") == "success", "Process incorrectly."
    print("✅ Succeessfully get data using trump")
