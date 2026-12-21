"""Настройка локального входа журналов и двух уведомлений Graylog."""
import base64
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen

password = os.environ["GRAYLOG_PASSWORD"]
token = base64.b64encode(f"admin:{password}".encode()).decode()


def api(path, body=None, method=None):
    if method != "PUT" and body and path.startswith("events/"):
        body = {"entity": body, "share_request": None}
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Authorization": "Basic " + token, "Content-Type": "application/json",
               "X-Requested-By": "tasks", "Accept": "application/json"}
    request = Request("http://10.77.4.3:9000/api/" + path, data, headers, method=method)
    try:
        with urlopen(request, timeout=20) as response:
            return json.loads(response.read() or b"null")
    except HTTPError as error:
        raise SystemExit(f"{path}: HTTP {error.code} {error.read().decode()[:900]}") from error


if not any(i["title"] == "Tasks GELF" for i in api("system/inputs")["inputs"]):
    api("system/inputs", {
        "title": "Tasks GELF", "global": True,
        "type": "org.graylog2.inputs.gelf.udp.GELFUDPInput",
        "configuration": {"bind_address": "0.0.0.0", "port": 1514,
                          "recv_buffer_size": 262144, "number_worker_threads": 1,
                          "decompress_size_limit": 8388608},
    })

url = "http://10.77.4.8:9091/"
allowed = api("system/urlallowlist")
if not any(entry["value"] == url for entry in allowed["entries"]):
    allowed["entries"].append({"id": "tasks", "title": "Tasks webhook", "type": "literal", "value": url})
    api("system/urlallowlist", allowed, "PUT")

notifications = api("events/notifications")["notifications"]
hook = next((n for n in notifications if n["title"] == "Tasks webhook"), None)
if not hook:
    hook = api("events/notifications", {
        "title": "Tasks webhook", "description": "Уведомления в локальный журнал",
        "config": {"type": "http-notification-v1", "url": url},
    })

existing = api("events/definitions?per_page=100")["event_definitions"]
rules = [
    ("ALERT API unavailable", 3, 'source:ha AND message:"is DOWN"'),
    ("WARNING WAF blocked request", 2, 'source:front AND (message:WAF_METHOD OR message:WAF_SIZE)'),
]
for title, priority, query in rules:
    current = next((d for d in existing if d["title"] == title), None)
    rule = {
        "title": title, "description": query, "priority": priority, "alert": True,
        "config": {
            "type": "aggregation-v1", "query": query, "streams": [],
            "search_within_ms": 60000, "execute_every_ms": 15000,
            "event_limit": 50, "group_by": [], "series": [], "conditions": {},
        },
        "key_spec": [], "field_spec": {}, "storage": [{"type": "persist-to-streams-v1", "streams": []}],
        "notification_settings": {"grace_period_ms": 60000, "backlog_size": 1},
        "notifications": [{"notification_id": hook["id"]}],
    }
    if current:
        rule["id"] = current["id"]
        api("events/definitions/" + current["id"], rule, "PUT")
    else:
        api("events/definitions?schedule=true", rule)
    print(title)
