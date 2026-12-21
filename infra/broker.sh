# Один Erlang cookie для межузловых соединений. Сохраняется в именованных томах.
for i in 1 2 3; do
    name="tasks-mq$i"
    podman volume exists "$name" || podman volume create "$name"
    dir=$(podman volume inspect --format '{{.Mountpoint}}' "$name")
    if [[ $i == 1 ]]; then
        if [[ ! -s $dir/.erlang.cookie ]]; then openssl rand -hex 24 > "$dir/.erlang.cookie"; fi
        cookie="$dir/.erlang.cookie"
    else
        cp "$cookie" "$dir/.erlang.cookie"
    fi
    chown 100:101 "$dir/.erlang.cookie"
    chmod 400 "$dir/.erlang.cookie"
    start "mq$i" --hostname "$name" --network "tasks-data:ip=10.77.3.$((3+i))" \
        -e RABBITMQ_DEFAULT_USER=tasks -e RABBITMQ_DEFAULT_PASS="$MQ_PASSWORD" \
        -e RABBITMQ_SERVER_ADDITIONAL_ERL_ARGS="+S 2:2" \
        -v "$PWD/infra/rabbit.conf:/etc/rabbitmq/conf.d/30-cluster.conf:ro" \
        -v "$name:/var/lib/rabbitmq" "$rabbit"
done
for i in 4 5 6; do
    wait_for curl -fs "http://10.77.3.$i:15692/metrics"
done
