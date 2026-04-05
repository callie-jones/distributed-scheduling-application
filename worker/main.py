import json
import logging
import signal
import sys
from typing import Any

import pika

from app.config import get_settings
from app.messaging import BOOKING_QUEUE, connection_params_from_url, ensure_worker_queue
from app.redis_client import invalidate_availability_cache

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

_channel: Any = None


def _stop(_sig=None, _frame=None) -> None:
    if _channel is not None:
        _channel.stop_consuming()


def main() -> None:
    global _channel
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    settings = get_settings()
    ensure_worker_queue()
    params = connection_params_from_url(settings.rabbitmq_url)
    connection = pika.BlockingConnection(params)
    _channel = connection.channel()
    _channel.basic_qos(prefetch_count=10)

    def on_message(
        ch: pika.channel.Channel,
        method: pika.spec.Basic.Deliver,
        _props: pika.spec.BasicProperties,
        body: bytes,
    ) -> None:
        try:
            data = json.loads(body.decode("utf-8"))
            resource_id = data.get("resource_id")
            if resource_id is not None:
                invalidate_availability_cache(int(resource_id))
                logger.info(
                    "Processed reservation.created res=%s resource=%s",
                    data.get("reservation_id"),
                    resource_id,
                )
            ch.basic_ack(delivery_tag=method.delivery_tag)
        except Exception:
            logger.exception("Message handling failed; nack without requeue")
            ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)

    _channel.basic_consume(queue=BOOKING_QUEUE, on_message_callback=on_message)
    logger.info("Worker consuming queue %s", BOOKING_QUEUE)
    _channel.start_consuming()
    connection.close()
    logger.info("Worker stopped")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    sys.exit(0)
