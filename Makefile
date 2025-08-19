default:
	@echo "Available targets:"
	@echo "  - deploy-keda"
	@echo "  - deploy-redis"
	@echo "  - deploy-elasticsearch"
	@echo "  - deploy-fission"
	@echo "  - deploy-all"
	@echo "  - relay-redis"
	@echo "  - relay-redis-insight"
	@echo "  - relay-elasticsearch"
	@echo "  - relay-kibana"
	@echo "  - relay-fission"
	@echo "  - fission-apply"

deploy-keda:
	@echo "Deploying KEDA..."
	@bash deployment/k8s/keda.sh

deploy-redis:
	@echo "Deploying Redis..."
	@bash deployment/k8s/redis.sh

deploy-elasticsearch:
	@echo "Deploying Elasticsearch..."
	@bash deployment/k8s/elasticsearch.sh

deploy-fission:
	@echo "Deploying Fission..."
	@bash deployment/k8s/fission.sh

deploy-all: deploy-keda deploy-redis deploy-elasticsearch deploy-fission
	@echo "All components deployed successfully!"

relay-redis:
	@echo "Relaying Redis..."
	kubectl port-forward service/redis -n redis 6379:6379

relay-redis-insight:
	@echo "Relaying RedisInsight..."
	kubectl port-forward service/redis-insight -n redis 5540:5540

relay-elasticsearch:
	@echo "Relaying Elasticsearch..."
	kubectl port-forward service/elasticsearch-master -n elastic 9200:9200

relay-kibana:
	@echo "Relaying Kibana..."
	kubectl port-forward service/kibana-kibana -n elastic 5601:5601

relay-fission:
	@echo "Relaying Fission..."
	kubectl port-forward service/router -n fission 9090:80

fission-apply:
	@echo "Applying Fission resources..."
	fission spec apply --specdir ./backend/specs --wait

fission-destroy:
	@echo "Destroying Fission resources..."
	fission spec destroy --specdir ./backend/specs
