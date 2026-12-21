start() {
    local name=$1
    shift
    echo "Запуск tasks-$name"
    podman run -d --name "tasks-$name" --label project=tasks-exam \
        --log-driver k8s-file --log-opt "path=$state/logs/$name.log" --log-opt max-size=5mb \
        "$@" >/dev/null
}

wait_for() {
    for attempt in {1..90}; do
        if "$@" >/dev/null 2>&1; then return; fi
        sleep 2
    done
    echo "Истекло время ожидания. Проверьте bash run.sh status и podman logs ИМЯ." >&2
    return 1
}

