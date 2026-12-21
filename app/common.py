import logging
import os

import pika
from redis import Redis, RedisError

cache = Redis(host="tasks-cache", password=os.environ["CACHE_PASSWORD"],
              socket_timeout=1, socket_connect_timeout=1, decode_responses=True)


def invalidate_tasks():
    try:
        # DEL отсутствующего ключа не прерывает параллельный WATCH при первом чтении.
        cache.set("tasks", "", ex=15)
    except RedisError:
        logging.warning("Не удалось сбросить кэш, записи истекут по TTL")


def open_queue():
    credentials = pika.PlainCredentials("tasks", os.environ["MQ_PASSWORD"])
    servers = [
        pika.ConnectionParameters(host, credentials=credentials, socket_timeout=2,
                                  stack_timeout=4, blocked_connection_timeout=3)
        for host in os.environ["MQ_HOSTS"].split(",")
    ]
    connection = pika.BlockingConnection(servers)
    channel = connection.channel()
    channel.queue_declare(queue="complete", durable=True, arguments={"x-queue-type": "quorum"})
    return connection, channel
