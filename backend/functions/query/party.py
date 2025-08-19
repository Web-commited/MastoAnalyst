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

async def party_handler(request: Request):
    try:
        json_data = await request.json()
        index = json_data.get("index", "mastodon_sentiment_analysis_combined")
        keywords = json_data.get("keywords")

        if not keywords or not isinstance(keywords, list):
            return JSONResponse(content={"error": "Missing or invalid 'keywords' list"}, status_code=400)

        all_results = []
        # for keyword in keywords:
        logger.info(f"Embedding for keyword: {keywords}")
        embeddings, _, error = get_embeddings(keywords, logger)

        if error or not embeddings:
            logger.warning(f"Embedding failed for {keywords}: {error}")
            raise Exception(error)

        query_vector = np.mean(embeddings, axis=0).tolist()
        query_body = {
            "size": 0,
            "min_score": 1.6,
            "query": {
                "script_score": {
                    "query": {"match_all": {}},
                    "script": {
                        "source": "cosineSimilarity(params.query_vector, 'semantic_embedding') + 1.0",
                        "params": {"query_vector": query_vector}
                    }
                }
            },
            "aggs": {
                "by_month": {
                    "date_histogram": {
                        "field": "created_at",
                        "calendar_interval": "month"
                    },
                    "aggs": {
                        "avg_sentiment": {
                            "avg": {"field": "sentiment_score"}
                        },
                        "sentiment_counts": {
                            "terms": {
                                "field": "sentiment_label",  # positive / neutral / negative
                                "size": 3
                            }
                        }
                    }
                }
            }
        }

        res = es.search(index=index, body=query_body)

        for bucket in res["aggregations"]["by_month"]["buckets"]:
            counts = {b["key"]: b["doc_count"] for b in bucket["sentiment_counts"]["buckets"]}
            result = {
                "keyword": keywords,
                "month": bucket["key_as_string"][:7],
                "avg_sentiment": bucket["avg_sentiment"]["value"],
                "positive": counts.get("positive", 0),
                "neutral": counts.get("neutral", 0),
                "negative": counts.get("negative", 0)
            }
            all_results.append(result)

        return JSONResponse(content={"status": "success", "results": all_results})

    except Exception as e:
        traceback.print_exc()
        return JSONResponse(content={"error": str(e)}, status_code=500)
