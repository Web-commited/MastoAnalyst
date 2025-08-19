from elasticsearch import Elasticsearch
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import os
import traceback

# Initialize Elasticsearch client with in-cluster connection settings
es = Elasticsearch(
    'https://elasticsearch-master.elastic.svc.cluster.local:9200',
    verify_certs=False,
    ssl_show_warn=False,
    basic_auth=('elastic', 'elastic')# Basic authentication
)

async def get_post_trend(request: Request):
    try:
        json_data = await request.json()
        index = json_data.get("index", "mastodon_sentiment_analysis")

        query_body = {
            "size": 0,
            "aggs": {
                "by_month": {
                    "date_histogram": {
                        "field": "created_at",
                        "calendar_interval": "month"
                    }
                }
            }
        }

        res = es.search(index=index, body=query_body)
        results = []
        for month_bucket in res["aggregations"]["by_month"]["buckets"]:
            month = month_bucket["key_as_string"][:7]  # YYYY-MM
            post_count = month_bucket["doc_count"]     # Total posts in this month
            results.append({
                "month": month,
                "post_count": post_count
            })
        return JSONResponse(content={
            "status": "success",
            "results": results
        })


    except Exception as e:
        import traceback
        traceback.print_exc()
        return JSONResponse(content={"error": str(e)}, status_code=500)