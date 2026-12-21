import logging
import time

import pika
import psycopg
from prometheus_client import Counter, start_http_server

from common import invalidate_tasks, open_queue

processed = Counter("tasks_messages_processed", "Processed completion messages")


def complete(channel, method, properties, body):
    task_id = int(body)
    with psycopg.connect() as db:
        db.execute("UPDATE tasks SET done = true WHERE id = %s AND NOT done", (task_id,))
    # Подтверждение после коммита. Повторная доставка безопасна.
    invalidate_tasks()
    channel.basic_ack(method.delivery_tag)
    processed.inc()
    print(f"Обработано завершение задачи {task_id}")


if __name__ == "__main__":
    start_http_server(8001)
    while True:
        connection = None
        try:
            connection, channel = open_queue()
            channel.basic_qos(prefetch_count=1)
            channel.basic_consume(queue="complete", on_message_callback=complete)
            print("Ожидание команд")
            channel.start_consuming()
        except (pika.exceptions.AMQPError, psycopg.Error) as error:
            logging.warning("Повтор подключения через 3 с: %s", type(error).__name__)
        finally:
            if connection and connection.is_open:
                connection.close()
        time.sleep(3)
