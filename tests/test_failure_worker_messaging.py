"""
Failure: RabbitMQ redelivers if a consumer connection closes before ack (simulated worker crash).

The worker in worker/main.py uses basic_nack(..., requeue=False) on handler exceptions, so
application errors do *not* loop; a connection drop *without* nack/ack is what Rabbit
redelivers to another consumer. See test_rabbitmq_redelivers_unacked_message_on_connection_loss.
"""

from __future__ import annotations

import os
import time

import pika
import pytest

from app.config import get_settings
from app.messaging import BOOKING_QUEUE, connection_params_from_url, ensure_worker_queue

pytestmark = [pytest.mark.integration, pytest.mark.slow]


def _port_open(host: str, port: int) -> bool:
    import socket

    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def _connect() -> pika.adapters.blocking_connection.BlockingConnection:
    s = get_settings()
    if not _port_open("127.0.0.1", 5672):
        pytest.skip("RabbitMQ not on localhost:5672")
    return pika.BlockingConnection(connection_params_from_url(s.rabbitmq_url))


def test_rabbitmq_redelivers_unacked_message_on_connection_loss() -> None:
    """
    Consumer receives a message, closes the connection (no ack, no nack). Rabbit re-queues;
    a second client can read the same body again. This is the usual "at-least-once" behavior
    after a process crash.
    """
    test_q = f"test.redeliver.{os.getpid()}.{time.time_ns()}"
    with _connect() as conn0:
        ch0 = conn0.channel()
        ch0.queue_declare(queue=test_q, auto_delete=True, exclusive=False)
        ch0.basic_publish(
            exchange="",
            routing_key=test_q,
            body=b'{"ok": true}',
        )

    c1 = _connect()
    ch1 = c1.channel()
    ch1.queue_declare(queue=test_q, passive=True)
    m = ch1.basic_get(test_q, auto_ack=False)
    assert m[0] is not None, f"message should be present, got {m!r}"
    c1.close()
    time.sleep(0.15)

    c2 = _connect()
    ch2 = c2.channel()
    ch2.queue_declare(queue=test_q, passive=True)
    m2 = ch2.basic_get(test_q, auto_ack=False)
    assert m2[0] is not None, "message should be redelivered after unacked close"
    ch2.basic_ack(m2[0].delivery_tag)
    ch2.queue_delete(queue=test_q, if_empty=True)
    c2.close()


def test_worker_queue_declared() -> None:
    """Event pipeline exists: ensure_worker_queue is idempotent on booking.events.worker."""
    if not _port_open("127.0.0.1", 5672):
        pytest.skip("RabbitMQ not on localhost:5672")
    ensure_worker_queue()
    c = _connect()
    ch = c.channel()
    r = ch.queue_declare(queue=BOOKING_QUEUE, passive=True, durable=True)
    assert r.method is not None
    c.close()
