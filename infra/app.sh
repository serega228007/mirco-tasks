env_args=(-e PGHOST=10.77.3.2,10.77.3.7 -e PGTARGETSESSIONATTRS=read-write
          -e PGUSER=task_app -e PGDATABASE=tasks -e PGCONNECT_TIMEOUT=3
          -e PGPASSWORD="$DB_PASSWORD" -e CACHE_PASSWORD="$CACHE_PASSWORD"
          -e MQ_HOSTS=10.77.3.4,10.77.3.5,10.77.3.6 -e MQ_PASSWORD="$MQ_PASSWORD")
for i in 1 2; do
    podman pod create --name "tasks-api$i" --network "tasks-api:ip=10.77.2.1$i" \
        --network "tasks-data:ip=10.77.3.1$i" >/dev/null
    start "back$i" --pod "tasks-api$i" "${env_args[@]}" "$app"
done
start worker --init --network tasks-data:ip=10.77.3.13 "${env_args[@]}" "$app" python worker.py

