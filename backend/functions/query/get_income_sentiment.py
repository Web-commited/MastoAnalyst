from elasticsearch import Elasticsearch
from fastapi import Request, Response
import logging
import json
import pandas as pd


logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

es = Elasticsearch(
    'https://elasticsearch-master.elastic.svc.cluster.local:9200',
    verify_certs=False,
    ssl_show_warn=False,
    basic_auth=('elastic', 'elastic')
)

CRIME_INDEX = "population_edu_income_sa2"
SENTIMENT_INDEX = "mastodon_sentiment_analysis_combined"


def scroll_sentiment_by_lgas(selected_sa2, batch_size=5000):
    # get all posts related to lgas
    should_clauses = [{"match": {"content": lga}} for lga in selected_sa2]
    query = {
        "query": {
            "bool": {
                "should": should_clauses,
                "minimum_should_match": 1
            }
        },
        "sort": [
            {"id": "asc"},
            {"created_at": "asc"},
        ],
        "_source": ["content", "sentiment_score", "created_at"],
        "size": batch_size
    }

    docs = []
    response = es.search(index=SENTIMENT_INDEX, body=query)
    hits = response["hits"]["hits"]
    docs.extend(hits)

    while hits:
        last_sort = hits[-1]["sort"]
        query["search_after"] = last_sort
        response = es.search(index=SENTIMENT_INDEX, body=query)
        hits = response["hits"]["hits"]
        docs.extend(hits)
        logger.info(f"Current length of doc: {len(docs)}")

    return docs


def process_sentiment_results(docs, selected_sa2):
    records = []
    for doc in docs:
        src = doc["_source"]
        text = src.get("content", "")
        sentiment = src.get("sentiment_score")
        if sentiment is None:
            continue
        lga = next((name for name in selected_sa2 if name in text), None)
        if lga:
            records.append((lga, sentiment))
    df = pd.DataFrame(records, columns=["SA2", "sentiment_score"])
    grouped = df.groupby(["SA2"])["sentiment_score"].mean().round(3).reset_index()
    return grouped


async def sa2_sentiment_trend(request: Request):
    try:
        # query valid data of income
        income_query = {
            "query": {
                "exists": {
                    "field": "Median employee income"
                }
            },
            "size": 1000,
            "_source": ["SA2 name", "Median employee income"]
        }
        res = es.search(index=CRIME_INDEX, body=income_query)
        all_sa2 = [
            (hit["_source"]["SA2 name"], hit["_source"]["Median employee income"])
            for hit in res["hits"]["hits"]
        ]

        all_sa2_area = [x[0] for x in all_sa2]
        # query sentiment related data
        logger.info("Querying related data")
        doc = scroll_sentiment_by_lgas(all_sa2_area)
        logger.info("Processing data")
        result = process_sentiment_results(doc, all_sa2_area)
        
        logger.info("Combining data")
        income_df = pd.DataFrame(all_sa2, columns=["SA2", "Median employee income"])
        final = pd.merge(result, income_df, on="SA2", how="left")

        return Response(content=json.dumps({
                "status": "success",
                "sentiments": final.to_json(orient="records", indent=2)
            }),
            status_code=200,
            media_type="application/json"
        )

    except Exception as e:
        return Response(status_code=500, content=json.dumps({"status": "error", "message": str(e)}))
