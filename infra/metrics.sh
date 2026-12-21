start linux --network tasks-monitor:ip=10.77.4.7 \
    -v /proc:/host/proc:ro -v /sys:/host/sys:ro \
    docker.io/prom/node-exporter:v1.10.2 --path.procfs=/host/proc --path.sysfs=/host/sys
for n in 0 1; do
    db=tasks-db
    if [[ $n == 1 ]]; then db=tasks-standby; fi
    start "pg-exporter$n" --network "tasks-data:ip=10.77.3.2$n" \
        -e DATA_SOURCE_NAME="postgresql://metrics:$METRICS_PASSWORD@$db:5432/tasks?sslmode=disable" \
        docker.io/prometheuscommunity/postgres-exporter:v0.18.1
done
start redis-exporter --network tasks-data:ip=10.77.3.22 \
    -e REDIS_ADDR=redis://tasks-cache:6379 -e REDIS_PASSWORD="$CACHE_PASSWORD" \
    docker.io/oliver006/redis_exporter:v1.80.1
start nginx-exporter --network tasks-edge:ip=10.77.1.5 \
    docker.io/nginx/nginx-prometheus-exporter:1.5.1 --nginx.scrape-uri=http://10.77.1.2:8081/status
start mongo-exporter --network tasks-monitor:ip=10.77.4.20 \
    docker.io/percona/mongodb_exporter:0.47.2 --mongodb.uri=mongodb://10.77.4.5:27017 --log.level=info
start search-exporter --network tasks-monitor:ip=10.77.4.21 \
    docker.io/prometheuscommunity/elasticsearch-exporter:v1.10.0 --es.uri=http://10.77.4.4:9200

start prometheus --network tasks-monitor:ip=10.77.4.9 --network tasks-edge:ip=10.77.1.9 \
    --network tasks-api:ip=10.77.2.9 --network tasks-data:ip=10.77.3.9 \
    -v "$PWD/infra/prometheus.yml:/etc/prometheus/prometheus.yml:ro" \
    -v tasks-prometheus:/prometheus docker.io/prom/prometheus:v3.5.0 \
    --config.file=/etc/prometheus/prometheus.yml --storage.tsdb.path=/prometheus \
    --storage.tsdb.retention.time=1d --web.external-url=https://localhost:9445
start grafana --network tasks-monitor:ip=10.77.4.6 \
    -e GF_SECURITY_ADMIN_PASSWORD="$GRAFANA_PASSWORD" -e GF_SERVER_ROOT_URL=https://localhost:9443/ \
    -e GF_ANALYTICS_REPORTING_ENABLED=false -e GF_ANALYTICS_CHECK_FOR_UPDATES=false \
    -e GF_PLUGINS_PREINSTALL_DISABLED=true -v tasks-grafana:/var/lib/grafana \
    -v "$PWD/infra/grafana:/etc/grafana/provisioning:ro" docker.io/grafana/grafana:12.3.6
