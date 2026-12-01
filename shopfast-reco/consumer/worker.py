"""event-consumer: consume la cola `interactions.persist` de RabbitMQ y escribe en RDS MySQL.

Idempotente: INSERT IGNORE con clave única event_id (RabbitMQ entrega "al menos una vez").
Mensajes con error se rechazan sin reencolar y van a la DLX `interactions.dlx`.
"""
import json
import logging
import os

import pika
import pymysql

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("event-consumer")

SQL = ("INSERT IGNORE INTO interactions (event_id, user_hash, product_id, type, ts) "
       "VALUES (%s, %s, %s, %s, %s)")


def validate(ev: dict) -> tuple:
    if ev.get("type") not in {"click", "purchase", "view"}:
        raise ValueError("tipo inválido")
    return (ev["event_id"], ev["user_hash"], int(ev["product_id"]), ev["type"], ev["ts"].replace("T", " ")[:19])


def main():
    db = pymysql.connect(host=os.environ["DB_HOST"], user=os.environ["DB_USER"],
                         password=os.environ["DB_PASSWORD"], database="shopfast", autocommit=True,
                         ssl={"ssl": {}})  # TLS hacia RDS
    conn = pika.BlockingConnection(pika.URLParameters(os.environ["RABBITMQ_URL"]))
    ch = conn.channel()
    ch.exchange_declare("interactions", "fanout", durable=True)
    ch.exchange_declare("interactions.dlx", "fanout", durable=True)
    ch.queue_declare("interactions.persist", durable=True,
                     arguments={"x-dead-letter-exchange": "interactions.dlx"})
    ch.queue_declare("interactions.dead", durable=True)
    ch.queue_bind("interactions.persist", "interactions")
    ch.queue_bind("interactions.dead", "interactions.dlx")
    ch.basic_qos(prefetch_count=50)

    def on_msg(chan, method, props, body):
        try:
            row = validate(json.loads(body))
            with db.cursor() as cur:
                cur.execute(SQL, row)
            chan.basic_ack(method.delivery_tag)
        except Exception as e:
            log.error(json.dumps({"event": "dead_letter", "error": str(e)}))
            chan.basic_nack(method.delivery_tag, requeue=False)

    ch.basic_consume("interactions.persist", on_msg)
    log.info("event-consumer escuchando interactions.persist")
    ch.start_consuming()


if __name__ == "__main__":
    main()
