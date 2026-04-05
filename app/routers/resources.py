import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.booking_service import list_available_slots_for_resource
from app.database import get_db
from app.models import Facility, Resource
from app.redis_client import availability_cache_key, get_redis
from app.schemas import ResourceOut, SlotOut

router = APIRouter(prefix="/resources", tags=["resources"])


@router.get("/{resource_id}", response_model=ResourceOut)
def get_resource(resource_id: int, db: Session = Depends(get_db)) -> ResourceOut:
    row = db.get(Resource, resource_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found")
    return row


@router.get("/facility/{facility_id}/list", response_model=list[ResourceOut])
def list_resources_for_facility(facility_id: int, db: Session = Depends(get_db)) -> list[ResourceOut]:
    if db.get(Facility, facility_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Facility not found")
    stmt = select(Resource).where(Resource.facility_id == facility_id).order_by(Resource.name)
    return list(db.execute(stmt).scalars().all())


@router.get("/{resource_id}/slots", response_model=list[SlotOut])
def list_slots(
    resource_id: int,
    db: Session = Depends(get_db),
    after: datetime | None = Query(None, description="Only slots starting at or after this time (UTC)"),
    use_cache: bool = Query(True, description="Use Redis cache when available"),
) -> list[SlotOut]:
    if db.get(Resource, resource_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found")

    cache_key = availability_cache_key(resource_id)
    if use_cache:
        r = get_redis()
        cached = r.get(cache_key)
        if cached:
            raw = json.loads(cached)
            return [SlotOut(**item) for item in raw]

    rows = list_available_slots_for_resource(db, resource_id, after=after)
    out: list[SlotOut] = []
    for slot, available in rows:
        out.append(
            SlotOut(
                id=slot.id,
                resource_id=slot.resource_id,
                start_time=slot.start_time,
                end_time=slot.end_time,
                available=available,
            )
        )

    if use_cache:
        r = get_redis()
        r.setex(
            cache_key,
            60,
            json.dumps([s.model_dump(mode="json") for s in out]),
        )

    return out
