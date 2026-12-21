# Выполняется из run.sh
primary=tasks-db
standby=tasks-standby
if [[ -f $state/primary ]]; then
    primary=$(cat "$state/primary")
    standby="tasks-standby-$(stat -c %Y "$state/primary")"
fi
start db --network tasks-data:ip=10.77.3.2 \
    -e POSTGRES_DB=tasks -e POSTGRES_PASSWORD="$DB_ADMIN" \
    -v "$primary:/var/lib/postgresql/data" "$postgres" -c wal_keep_size=128MB
wait_for podman exec tasks-db pg_isready -h 127.0.0.1 -U postgres -d tasks -q

podman exec -i tasks-db psql -U postgres -d tasks -v ON_ERROR_STOP=1 <<SQL
SELECT 'CREATE ROLE task_app LOGIN PASSWORD ''$DB_PASSWORD'''
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname='task_app') \gexec
SELECT 'CREATE ROLE replicator LOGIN REPLICATION PASSWORD ''$REPL_PASSWORD'''
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname='replicator') \gexec
SELECT 'CREATE ROLE metrics LOGIN PASSWORD ''$METRICS_PASSWORD'''
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname='metrics') \gexec
GRANT pg_monitor TO metrics;
SQL
podman exec -i tasks-db psql -U postgres -d tasks -v ON_ERROR_STOP=1 < db/schema.sql

podman exec -u postgres tasks-db sh -ec '
    rule="host replication replicator 10.77.3.7/32 scram-sha-256"
    grep -qxF "$rule" "$PGDATA/pg_hba.conf" || echo "$rule" >> "$PGDATA/pg_hba.conf"
    pg_ctl reload
'
start standby --network tasks-data:ip=10.77.3.7 -e PGPASSWORD="$REPL_PASSWORD" \
    -v "$standby:/var/lib/postgresql/data" --entrypoint sh "$postgres" -ec '
    if [ ! -f "$PGDATA/PG_VERSION" ]; then
        chown postgres:postgres "$PGDATA"
        chmod 700 "$PGDATA"
        gosu postgres pg_basebackup -h tasks-db -U replicator -D "$PGDATA" -R -X stream
    fi
    exec gosu postgres postgres -c wal_keep_size=128MB
'
wait_for podman exec tasks-standby pg_isready -h 127.0.0.1 -U postgres -d tasks -q
