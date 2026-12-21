#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if (( EUID != 0 )); then echo "Используйте sudo bash run.sh" >&2; exit 1; fi

state=/var/lib/tasks-exam
app=localhost/tasks-app
postgres=docker.io/library/postgres:17-alpine
rabbit=docker.io/library/rabbitmq:4.2-alpine
redis=docker.io/library/redis:7.4-alpine
proxy=docker.io/library/haproxy:3.2-alpine
front=docker.io/owasp/modsecurity-crs@sha256:7d0a37cc689ef3b4f87ddea23ac74da12bdd55240c99c2f0073601d215b935f9

source infra/services.sh

stop() {
    podman stop -t 30 --filter label=project=tasks-exam >/dev/null
    for pod in tasks-api1 tasks-api2; do
        if podman pod exists "$pod"; then
            podman pod stop "$pod"
            podman pod rm "$pod"
        fi
    done
    podman rm --filter label=project=tasks-exam >/dev/null
    if nft list table inet tasks >/dev/null 2>&1; then nft delete table inet tasks; fi
}

case ${1:-up} in
    down) stop; exit ;;
    renew)
        bash infra/cert.sh
        podman exec tasks-front nginx -s reload -c /site/nginx.conf
        exit ;;
    status) podman ps -a --filter label=project=tasks-exam; podman pod ps; exit ;;
    user)
        source "$state/secrets"
        args=(-i)
        if [[ -t 0 ]]; then args+=(-t); fi
        podman run --rm "${args[@]}" --network tasks-data:ip=10.77.3.14 \
            -e PGHOST=tasks-db -e PGDATABASE=tasks -e PGUSER=postgres \
            -e PGPASSWORD="$DB_ADMIN" "$app" python user.py "${@:2}"
        exit ;;
    up) ;;
    *) echo "run.sh up | down | status | renew | user LOGIN reader|editor"; exit 1 ;;
esac

install -d -m 700 "$state"
mkdir -p "$state/logs"
for key in DB_ADMIN DB_PASSWORD CACHE_PASSWORD MQ_PASSWORD REPL_PASSWORD METRICS_PASSWORD \
           GRAYLOG_SECRET GRAYLOG_PASSWORD GRAFANA_PASSWORD; do
    if ! grep -qs "^$key=" "$state/secrets"; then
        echo "$key=$(openssl rand -hex 32)" >> "$state/secrets"
    fi
done
source "$state/secrets"
if [[ ! -s $state/ca/root.crt ]]; then bash infra/cert.sh; fi

for img in "$postgres" "$redis" "$rabbit" "$proxy" "$front"; do
    podman image exists "$img" || podman pull "$img"
done
podman build -t "$app" app
nft -c -f infra/firewall.nft
if [[ -n $(podman ps -aq --filter label=project=tasks-exam) ]] || podman pod exists tasks-api1; then
    stop
fi
for net in edge:1 api:2 data:3 monitor:4; do
    name="tasks-${net%:*}"
    podman network exists "$name" || podman network create --subnet "10.77.${net#*:}.0/24" "$name"
done
nft -f infra/firewall.nft

source db/cluster.sh
start cache --network tasks-data:ip=10.77.3.3 "$redis" redis-server --requirepass "$CACHE_PASSWORD" --save ""
source infra/broker.sh

source infra/app.sh
start ha --network tasks-api:ip=10.77.2.2 --network tasks-edge:ip=10.77.1.3 \
    -v "$PWD/infra/haproxy.cfg:/usr/local/etc/haproxy/haproxy.cfg:ro" "$proxy"
start front --network tasks-edge:ip=10.77.1.2 --network tasks-monitor:ip=10.77.4.2 \
    -p 127.0.0.1:8443:8443 -p 127.0.0.1:9443-9445:9443-9445 \
    -v "$PWD/front:/site:ro" -v "$state/tls:/tls:ro" --entrypoint nginx "$front" \
    -c /site/nginx.conf -g "daemon off;"

wait_for curl -fs --max-time 4 http://10.77.3.13:8001/metrics
wait_for curl -fs --max-time 4 http://10.77.1.3:8080/hello
wait_for curl -fs --max-time 4 --cacert "$state/ca/root.crt" https://localhost:8443/hello
source infra/logs.sh
source infra/metrics.sh
wait_for curl -fs http://10.77.4.3:9000/api/system/lbstatus
GRAYLOG_PASSWORD="$GRAYLOG_PASSWORD" python3 infra/graylog.py
source infra/vector.sh
wait_for curl -fs http://10.77.4.8:9598/metrics
echo "Готово: https://localhost:8443/"
