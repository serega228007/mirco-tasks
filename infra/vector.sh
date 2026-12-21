start vector --network tasks-monitor:ip=10.77.4.8 \
    -v "$state/logs:/logs:ro" -v "$PWD/infra/vector.yaml:/etc/vector/vector.yaml:ro" \
    -v tasks-vector:/var/lib/vector docker.io/timberio/vector:0.51.1-alpine
