start mongo --network tasks-monitor:ip=10.77.4.5 --memory 420m \
    -v tasks-mongo:/data/db -v tasks-mongo-config:/data/configdb \
    docker.io/library/mongo:8.0 --wiredTigerCacheSizeGB 0.25
start search --network tasks-monitor:ip=10.77.4.4 --memory 850m \
    -e discovery.type=single-node -e DISABLE_SECURITY_PLUGIN=true -e DISABLE_INSTALL_DEMO_CONFIG=true \
    -e "OPENSEARCH_JAVA_OPTS=-Xms256m -Xmx256m -XX:ActiveProcessorCount=2" \
    -v tasks-search:/usr/share/opensearch/data docker.io/opensearchproject/opensearch:2.19.5
wait_for curl -fs http://10.77.4.4:9200/
start graylog --network tasks-monitor:ip=10.77.4.3 --memory 950m \
    -e GRAYLOG_PASSWORD_SECRET="$GRAYLOG_SECRET" \
    -e GRAYLOG_ROOT_PASSWORD_SHA2="$(printf %s "$GRAYLOG_PASSWORD" | sha256sum | cut -d' ' -f1)" \
    -e GRAYLOG_MONGODB_URI=mongodb://10.77.4.5/graylog \
    -e GRAYLOG_ELASTICSEARCH_HOSTS=http://10.77.4.4:9200 \
    -e GRAYLOG_HTTP_EXTERNAL_URI=https://localhost:9444/ \
    -e GRAYLOG_PROMETHEUS_EXPORTER_ENABLED=true \
    -e GRAYLOG_PROMETHEUS_EXPORTER_BIND_ADDRESS=0.0.0.0:9833 \
    -e "GRAYLOG_SERVER_JAVA_OPTS=-Xms256m -Xmx384m -XX:ActiveProcessorCount=2" \
    -v tasks-graylog:/usr/share/graylog/data docker.io/graylog/graylog:7.1
