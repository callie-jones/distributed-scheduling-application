"""Seed demo facilities, resources, and slots if the database is empty."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Facility, FacilityType, Resource, Slot


def seed_if_empty(db: Session) -> None:
    if db.execute(select(Facility).limit(1)).scalar_one_or_none() is not None:
        return

    f1 = Facility(
        name="Riverside Tennis Center",
        description="Outdoor courts with lights",
        location="123 River Rd",
        facility_type=FacilityType.TENNIS,
        metadata_json={"courts": 4},
    )
    f2 = Facility(
        name="Community Pool",
        description="Olympic pool and lap lanes",
        location="456 Main St",
        facility_type=FacilityType.POOL,
        metadata_json={"lanes": 8},
    )
    db.add_all([f1, f2])
    db.flush()

    r1 = Resource(facility_id=f1.id, name="Court 1")
    r2 = Resource(facility_id=f1.id, name="Court 2")
    r3 = Resource(facility_id=f2.id, name="Lane 1")
    db.add_all([r1, r2, r3])
    db.flush()

    start = datetime.now(timezone.utc).replace(hour=10, minute=0, second=0, microsecond=0)
    if start < datetime.now(timezone.utc):
        start += timedelta(days=1)

    slots: list[Slot] = []
    for rid in (r1.id, r2.id, r3.id):
        for i in range(8):
            s = start + timedelta(hours=i)
            e = s + timedelta(hours=1)
            slots.append(Slot(resource_id=rid, start_time=s, end_time=e))
    db.add_all(slots)
    db.commit()
