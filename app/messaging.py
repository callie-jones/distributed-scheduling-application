import json
import logging
from urllib.parse import urlparse

import pika

from app.config import get_settings

logger = logging.getLogger(__name__)

BOOKING_EXCHANGE = "booking.events"
BOOKING_QUEUE = "booking.events.worker"


def connection_params_from_url(url: str) -> pika.ConnectionParameters:
    parsed = urlparse(url)
    credentials = pika.PlainCredentials(parsed.username or "guest", parsed.password or "guest")
    vhost = parsed.path[1:] if parsed.path and parsed.path != "/" else "/"
    return pika.ConnectionParameters(
        host=parsed.hostname or "localhost",
        port=parsed.port or 5672,
        virtual_host=vhost,
        credentials=credentials,
    )


def publish_booking_created(
    reservation_id: int,
    user_id: int,
    resource_id: int,
    slot_id: int,
) -> None:
    settings = get_settings()
    body = {
        "event": "reservation.created",
        "reservation_id": reservation_id,
        "user_id": user_id,
        "resource_id": resource_id,
        "slot_id": slot_id,
    }
    params = connection_params_from_url(settings.rabbitmq_url)
    connection = pika.BlockingConnection(params)
    try:
        channel = connection.channel()
        channel.exchange_declare(exchange=BOOKING_EXCHANGE, exchange_type="topic", durable=True)
        channel.basic_publish(
            exchange=BOOKING_EXCHANGE,
            routing_key="reservation.created",
            body=json.dumps(body).encode("utf-8"),
            properties=pika.BasicProperties(
                content_type="application/json",
                delivery_mode=2,
            ),
        )
    finally:
        connection.close()


def ensure_worker_queue() -> None:
    """Declare exchange + queue + binding (idempotent). Called at worker startup."""
    settings = get_settings()
    params = connection_params_from_url(settings.rabbitmq_url)
    connection = pika.BlockingConnection(params)
    try:
        channel = connection.channel()
        channel.exchange_declare(exchange=BOOKING_EXCHANGE, exchange_type="topic", durable=True)
        channel.queue_declare(queue=BOOKING_QUEUE, durable=True)
        channel.queue_bind(
            exchange=BOOKING_EXCHANGE,
            queue=BOOKING_QUEUE,
            routing_key="reservation.created",
        )
    finally:
        connection.close()
