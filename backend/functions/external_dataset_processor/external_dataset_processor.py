import logging
import json
import re
from fastapi import Request, Response
from elasticsearch import Elasticsearch, helpers
from get_dataset import (
    get_education_employment_dataset,
    get_crime_dataset,
    get_erp_dataset_SA2,
    get_erp_dataset_LGA,
    get_income_dataset
)

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Initialize Elasticsearch client
es_client = Elasticsearch(
    'https://elasticsearch-master.elastic.svc.cluster.local:9200',
    verify_certs=False,
    ssl_show_warn=False,
    basic_auth=('elastic', 'elastic')
)


def sanitize_index_name(name):
    """Sanitize the index name to be valid for Elasticsearch"""
    # Convert to lowercase, replace invalid chars with underscore
    return re.sub(r'[^a-z0-9_]', '_', name.lower())


def create_index_if_not_exists(index_name, mappings):
    index_settings = {
        "settings": {
            "index": {
                "number_of_shards": 3,
                "number_of_replicas": 1,
            }
        },
        "mappings": mappings
    }
    try:
        if not es_client.indices.exists(index=index_name):
            # Create index with proper settings and mappings
            logger.info(f"Creating index {index_name} with new settings and mappings")
            es_client.indices.create(index=index_name, body=index_settings)
            logger.info(f"Successfully created index {index_name}")
        return True
    except Exception as e:
        logger.error(f"Failed to create or replace index {index_name}: {str(e)}")
        return False


def update_to_es(dataset, index_name):
    try:
        actions = [
            {
                "_index": index_name,
                "_id": idx,
                "_source": row.dropna().to_dict()
            }
            for idx, row in dataset.iterrows()
        ]
        success, failed = helpers.bulk(es_client, actions, stats_only=True)
        logger.info(f"Successfully processed {success} posts, failed: {failed}")
        return success, failed
    except Exception as e:
        logger.error(f"Bulk insert error for {index_name}: {str(e)}")
        raise

async def construct_population_edu_income_dataset_sa2(request: Request):
    index_name = sanitize_index_name("population_edu_income_sa2")
    mappings = {
        "properties": {
            "SA2 code": {"type": "keyword"},
            "SA2 name": {"type": "text"},
            "2024 no.": {"type": "integer"},
            "km2": {"type": "float"},
            "persons/km2": {"type": "float"},
            "Median employee income": {"type": "float"},
            "unemployment rate": {"type": "float"},
            "adult_qual_pct": {"type": "float"}
        }
    }
    try:
        create_index_if_not_exists(index_name, mappings)
        df_sa2_stats = get_erp_dataset_SA2()
        df_income = get_income_dataset()
        df_edu = get_education_employment_dataset()

        # Basic table: SA2 population density table
        df_merged = df_sa2_stats.copy()

        # Consolidated income
        df_merged = df_merged.merge(df_income[['SA2 code', 'Median employee income']], on='SA2 code', how='left')

        # Merged Education
        df_merged = df_merged.merge(df_edu[['SA2 code', 'unemployment rate', 'adult_qual_pct']], on='SA2 code', how='left')

        success, failed = update_to_es(df_merged, index_name)
        return Response(
            status_code=200,
            media_type="application/json",
            content=json.dumps({"status": "success", "index": index_name, "success_count": success, "fail_count": failed}),
        )
    except Exception as e:
        return Response(
            status_code=500,
            content=json.dumps({"status": "error", "message": str(e)}),
            media_type="application/json"
        )


async def construct_population_crime_dataset_lga(request: Request):
    index_name = sanitize_index_name("population_crime_lga")
    mappings = {
        "properties": {
            "LGA code": {"type": "keyword"},
            "LGA name (a)": {"type": "text"},
            "2024 no.": {"type": "integer"},
            "km2": {"type": "float"},
            "persons/km2": {"type": "float"},
            "Local Government Area": {"type": "text"},
            "Incidents Recorded": {"type": "integer"},
            "Rate per 100,000 population": {"type": "float"}
        }
    }
    try:
        index_created = create_index_if_not_exists(index_name, mappings)
        if not index_created:
            return Response(
                content=json.dumps({
                    "status": "error",
                    "error": "Failed to create or verify Elasticsearch index",
                    "details": f"Could not create or verify index {index_name}"
                }),
                status_code=500,
                media_type="application/json"
            )
        logger.info(f"Getting crime dataset")
        df_crime = get_crime_dataset()
        logger.info(f"Getting erp dataset lga")
        df_lga_stats = get_erp_dataset_LGA()

        # Basic table: LGA population density table
        logger.info(f"Merge data")
        df_merged = df_lga_stats.copy()

        # Merged Crime Incidents
        df_merged = df_merged.merge(df_crime[['Local Government Area', 'Incidents Recorded', 'Rate per 100,000 population']], left_on='LGA name (a)', right_on='Local Government Area', how='left')

        success, failed = update_to_es(df_merged, index_name)
        return Response(
            status_code=200,
            media_type="application/json",
            content=json.dumps({"status": "success", "index": index_name, "success_count": success, "fail_count": failed}),
        )
    except Exception as e:
        return Response(
            status_code=500,
            content=json.dumps({"status": "error", "message": str(e)}),
            media_type="application/json"
        )
