import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.messaging import publish_booking_created
from app.models import Reservation, Slot
from app.redis_client import booking_lock, invalidate_availability_cache

logger = logging.getLogger(__name__)


class BookingError(Exception):
    pass


class SlotUnavailable(BookingError):
    pass


class SlotNotFound(BookingError):
    pass


def create_reservation(db: Session, user_id: int, slot_id: int) -> Reservation:
    settings = get_settings()
    slot = db.execute(select(Slot).where(Slot.id == slot_id)).scalar_one_or_none()
    if slot is None:
        raise SlotNotFound("Slot does not exist")

    resource_id = slot.resource_id

    with booking_lock(resource_id, slot_id, settings.booking_lock_ttl_seconds):
        existing = db.execute(
            select(Reservation).where(Reservation.slot_id == slot_id)
        ).scalar_one_or_none()
        if existing is not None:
            raise SlotUnavailable("Slot is already reserved")

        reservation = Reservation(
            user_id=user_id,
            resource_id=resource_id,
            slot_id=slot_id,
        )
        db.add(reservation)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise SlotUnavailable("Slot is already reserved") from None

        db.refresh(reservation)

    invalidate_availability_cache(resource_id)

    try:
        publish_booking_created(
            reservation.id,
            user_id,
            resource_id,
            slot_id,
        )
    except Exception:
        logger.exception("Failed to publish booking event; reservation %s is committed", reservation.id)

    return reservation


def list_available_slots_for_resource(
    db: Session,
    resource_id: int,
    after: datetime | None = None,
) -> list[tuple[Slot, bool]]:
    """Return slots with availability (no reservation row)."""
    q = select(Slot).where(Slot.resource_id == resource_id).order_by(Slot.start_time)
    if after is not None:
        q = q.where(Slot.start_time >= after)
    slots = list(db.execute(q).scalars().all())
    if not slots:
        return []

    slot_ids = [s.id for s in slots]
    reserved = set(
        db.execute(select(Reservation.slot_id).where(Reservation.slot_id.in_(slot_ids))).scalars().all()
    )
    return [(s, s.id not in reserved) for s in slots]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
