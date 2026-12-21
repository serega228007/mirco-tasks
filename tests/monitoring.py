"""Сверка работающих сервисов с метриками и источниками журналов."""
import json
import subprocess
from urllib.request import Request, urlopen


def get(url, body=None):
    data = json.dumps(body).encode() if body else None
    request = Request(url, data, {"Content-Type": "application/json"})
    with urlopen(request, timeout=15) as response:
        return json.load(response)


targets = get("http://10.77.4.9:9090/api/v1/targets")["data"]["activeTargets"]
for target in targets:
    print(target["labels"]["job"], target["scrapeUrl"], target["health"])
assert len(targets) == 18 and all(t["health"] == "up" for t in targets)

for metric in ("pg_up", "nginx_up", "mongodb_up", "redis_up", "node_memory_MemTotal_bytes",
               "elasticsearch_cluster_health_active_shards", "tasks_http_requests_total",
               "tasks_cache_hits_total", "tasks_messages_processed_total"):
    rows = get("http://10.77.4.9:9090/api/v1/query?query=" + metric)["data"]["result"]
    values = [float(row["value"][1]) for row in rows]
    print(metric, values)
    assert values and (not metric.endswith("_up") or min(values) == 1)

names = subprocess.check_output(
    ["podman", "ps", "-a", "--filter", "label=project=tasks-exam", "--format", "{{.Names}}"],
    text=True,
)
expected = {name.removeprefix("tasks-") for name in names.split()}
logs = get("http://10.77.4.4:9200/graylog_*/_search", {
    "size": 0, "aggs": {"sources": {"terms": {"field": "source", "size": 50}}},
})
sources = {item["key"] for item in logs["aggregations"]["sources"]["buckets"]}
print("Источники журналов:", sorted(sources))
assert expected and expected <= sources, expected - sources

events = get("http://10.77.4.4:9200/graylog_*/_search", {
    "size": 0, "query": {"term": {"source": "notifications"}},
    "aggs": {"priorities": {"terms": {"field": "priority"}}},
})
print("Доставленные уведомления:", events["aggregations"]["priorities"]["buckets"])
