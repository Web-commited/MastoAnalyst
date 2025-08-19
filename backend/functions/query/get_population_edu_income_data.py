import json
import logging
import pandas as pd
from elasticsearch import Elasticsearch
from fastapi import Request, Response


logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def get_population_edu_income_data(request: Request):
    try:
        # Initialize Elasticsearch client
        es_client = Elasticsearch(
            'https://elasticsearch-master.elastic.svc.cluster.local:9200',
            verify_certs=False,
            ssl_show_warn=False,
            basic_auth=('elastic', 'elastic')
        )

        index_name = "population_edu_income_sa2"
        query_body = {
            "query": {
                "match_all": {}
            },
            "size": 1000
        }

        # Execute search
        logger.info("Searching")
        response = es_client.search(index=index_name, body=query_body)

        # Get result
        logger.info("Fetching results")
        hits = response["hits"]["hits"]
        logger.info(f"Fetched {len(hits)} documents from index '{index_name}'")
        source_list = [hit["_source"] for hit in hits]

        # Convert to dataframe
        df = pd.DataFrame(source_list)

        # Get related columns from all data
        cols = ["Median employee income", "adult_qual_pct", "unemployment rate"]
        df_corr = df[cols].dropna()

        # Calculate the Pearson correlation matrix
        logger.info("Cauculating Pearson correlation matrix")
        correlation_matrix = df_corr.corr(method="pearson")
        result = correlation_matrix.round(3).to_dict()

        return Response(
            content=json.dumps({
                "status": "success",
                "correlation_matrix": result
            }),
            status_code=200,
            media_type="application/json"
        )
    except Exception as e:
        logger.error(f"Error processing posts: {str(e)}")
        return Response(
            content=json.dumps({
                "status": "error",
                "details": str(e)
            }),
            status_code=500,
            media_type="application/json"
        )
