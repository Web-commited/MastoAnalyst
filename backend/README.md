# Backend Guide

## Overview

This directory contains the backend components of the system, primarily consisting of Fission functions that handle various operations. The system architecture includes:

- HTTP endpoints
- Message queue triggered functions (internal)
- Sentiment analysis re-processing functions
- Analytics functions for Elasticsearch queries

## System Components

### Main Functions

#### HTTP Endpoint fission functions
These are exposed API endpoints for external interactions
| Function/Directory | Description | 
|-----------|-------------|
|`harvester/job_handler.create_job`|create an Ingestion and processing job
|`harvester/job_handler.check_job`|check a created job's status
|`query/`| querying functions for analytic scenarios

#### MQ triggered functions
These are internal functions triggered by Redis events
| Function/Directory | Description | 
|-----------|-------------|
|`harvester/day_crawler.process_day_crawl_task`|fetch a day's worth of posts from a mastodon data source
|`processor/`| supporting modules for retrieving fetched raw posts from redis and processing

#### Other
| Function/Directory | Description | 
|-----------|-------------|
|`sentiment/`|calculating and attaching sentiment analysis from Elasticsearch index documents
|`external_dataset_processor`| Ingestion and processing of non-Mastodon Datasets



## Usage

### Creating Ingestion and Processing Jobs

1. Enable Port Forwarding:
```bash
make relay-fission
```

2. Submit Job Request:
```bash
curl -X POST http://127.0.0.1:9090/job/create \
-H "Content-Type: application/json" \
-d '{
    "start_date": "2024-12-01",
    "end_date": "2024-12-03",
    "host": "example.social",
    "platform": "mastodon"
}'
```

### Request Parameters

| Parameter | Description | Example |
|-----------|-------------|---------|
| start_date | Beginning date for data collection | "2024-12-01" |
| end_date | End date for data collection | "2024-12-03" |
| host | Target host domain | "example.social" |
| platform | Social media platform(only supports mastodon) | "mastodon" |

**Note**: Parameters can be modified according to specific requirements.