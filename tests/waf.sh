#!/usr/bin/env bash
# Запуск от root после минуты без обращений к странице.
set -eu
request() {
    local expected=$1 ip=$2
    shift 2
    code=$(curl -sS -o /dev/null -w '%{http_code}' --max-time 8 \
        --cacert /var/lib/tasks-exam/ca/root.crt --interface "$ip" \
        --resolve localhost:8443:${ip%.*}.2 "$@" https://localhost:8443/hello)
    echo "$ip -> $code (ожидалось $expected)"
    [[ $code == "$expected" ]]
}

# Из контейнера запрос имеет адрес 127.0.0.1, отсутствующий в ACL.
code=$(podman exec tasks-front curl -ks -o /dev/null -w '%{http_code}' \
    -H 'X-Forwarded-For: 10.77.1.1' https://127.0.0.1:8443/hello)
echo "ACL -> $code"
[[ $code == 403 ]]
request 403 10.77.4.1 -X PUT
head -c 4100 /dev/zero | request 413 10.77.4.1 -X POST --data-binary @-
for i in {1..10}; do request 200 10.77.1.1; done
request 429 10.77.1.1
request 200 10.77.4.1
until_time=$(($(date +%s) + 62))
while (( $(date +%s) < until_time )); do sleep 2; done
request 200 10.77.1.1
