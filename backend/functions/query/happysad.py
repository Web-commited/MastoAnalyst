from fastapi import Request
from fastapi.responses import JSONResponse
from embed import get_embeddings
import numpy as np
import logging
from elasticsearch import Elasticsearch
import traceback

logger = logging.getLogger(__name__)
es = Elasticsearch(
    'https://elasticsearch-master.elastic.svc.cluster.local:9200',
    verify_certs=False,
    ssl_show_warn=False,
    basic_auth=('elastic', 'elastic')
)

async def happysad_handler(request: Request):
    try:
        json_data = await request.json()
        index = json_data.get("index", "mastodon_sentiment_analysis_combined")

        query_body = {
            "size": 0,
            "aggs": {
                "by_month": {
                    "date_histogram": {
                        "field": "created_at",
                        "calendar_interval": "month"
                    },
                    "aggs": {
                        "by_hour": {
                            "date_histogram": {
                                "field": "created_at",
                                "calendar_interval": "hour"
                            },
                            "aggs": {
                                "avg_sentiment": {
                                    "avg": {
                                        "field": "sentiment_score"
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        res = es.search(index=index, body=query_body)
        results = []
        for month_bucket in res["aggregations"]["by_month"]["buckets"]:
            month = month_bucket["key_as_string"][:7]  # YYYY-MM
            for hour_bucket in month_bucket["by_hour"]["buckets"]:
                hour = hour_bucket["key_as_string"]
                sentiment = hour_bucket["avg_sentiment"].get("value")
                results.append({
                    "month": month,
                    "hour": hour,
                    "sentiment": sentiment
                })
        return JSONResponse(content={
            "status": "success",
            "results": results
        })


    except Exception as e:
        import traceback
        traceback.print_exc()
        return JSONResponse(content={"error": str(e)}, status_code=500)

