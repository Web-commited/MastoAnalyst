
# COMP90024_team_100 - Data Harvesting System

## Team member
|Name|Student Number|
|--|--|
Bojin Li|1636521|
Saite Guo|1346671|
Xinyu Yao|1545688|
Shuoyu Wang|1449830|
Yuhan Li|1403640|


## Project Structure

```
├── backend/
│   ├── functions/     # Serverless function implementations
│   └── specs/         # Fission function deployment specifications
├── data/              # External datasets, excluding platform data obtained by crawlers 
├── database/          # Elasticsearch mappings and queries 
├── deployment/        # Infrastructure deployment configurations
│   └── k8s/           # Kubernetes manifests and configurations
├── docs/              # Documentation 
├── frontend/          # Jupyter notebooks for system interaction & analysis
└── test/              # Test suites for unit and end-to-end testing
```

### Key Components

- **Backend**: Houses the core serverless functions and their deployment specifications
- **Data**: External datasets, excluding platform data obtained by crawlers
- **Database**: Contains database-related configurations and setup scripts
- **Deployment**: Infrastructure-as-code for both Kubernetes and Fission deployments
- **Docs**: Documentation
- **Frontend**: Interactive Jupyter notebooks for system management and data analysis
- **Test**: Comprehensive testing suite ensuring system reliability

## Architecture Overview
This is a simplification of our architecture, for more details, see report.
![alt text](image.png)




## Installation

To deploy the infrastucture supporting application onto an existing Kubernetes cluster, run the following command
```
make deploy-all
```
then, run this command to create fission function deployments
make fission-apply

#### Deployment

| k8s | command |
| --- | --- |
| keda | `make deploy-keda` |
| redis | `make deploy-redis` |
| elasticsearch ⚠️ | `make deploy-elasticsearch` |
| fission | `make deploy-fission` |
| **all** ⚠️ | `make deploy-all` |

(deployments with ⚠️ are not idempotent)

#### Port Forwarding Reference
| Service | Command | Port | Usage |
| --- | --- | --- | --- |
| Redis | `make relay-redis` | 6379 | Direct Redis CLI access for database operations and debugging |
| RedisInsight | `make relay-redis-insight` | 5540 | GUI-based Redis management and monitoring |
| Elasticsearch | `make relay-elasticsearch` | 9200 | Direct REST API access for data operations  |
| Kibana | `make relay-kibana` | 5601 | Web interface for data visualization|
| Fission | `make relay-fission` | 9090:80 | HTTP endpoint access for function testing and development |

### How to use the client
#### Creating Ingestion and Processing Jobs

1. Enable Port Forwarding for fission:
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
    "host": "glasgow.social",
    "platform": "mastodon"
}'
```

3. Monitor Redis During execution
```bash
make relay-redis-insight
```
Redis insight dashboard will be available in localhost:5540

#### Analytics notebooks
To access analytic scenario notebooks, see [frontend guide](frontend/README.md).

#### Backend
To see more accessible endpoints, see [backend guide](backend/README.md).

#### Test
To run tests, see [test guide](test/README.md).






# MastoAnalyst
# MastoAnalyst
