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
# Main search function exposed via FastAPI
# Accepts a POST request with search parameters in JSON format

async def query_es(request: Request):
    try:
        # Get JSON body from request
        json_data = await request.json()

        # Extract parameters from JSON body
        index = json_data.get("index", "mastodon_posts")
        start_date = json_data.get("start_date")
        end_date = json_data.get("end_date")
        keyword = json_data.get("keyword")
        size = int(json_data.get("size", 100))
        from_offset = int(json_data.get("from", 0)) #get_all

        must_clauses = []
        if start_date and end_date:
            must_clauses.append({
                "range": {"created_at": {"gte": start_date, "lte": end_date}}
            })

        if keyword:
            must_clauses.append({
                "match": {"content": keyword}
            })
        query_body = {
            "query": {
                "bool": {
                    "must": must_clauses
                }
            },
            "size": size,
            "from": from_offset #get_all
        }
        # Execute the search query against Elasticsearch
        res = es.search(index=index, body=query_body)
        hits = [hit["_source"] for hit in res["hits"]["hits"]]
        return JSONResponse(content=hits)

    except Exception as e:
        # Handle any errors during execution, print traceback for debugging
        import traceback
        print("Search Error：")
        traceback.print_exc()
        return JSONResponse(content={"error": str(e)}, status_code=500)
