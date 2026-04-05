from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Facility
from app.schemas import FacilityOut

router = APIRouter(prefix="/facilities", tags=["facilities"])


@router.get("", response_model=list[FacilityOut])
def search_facilities(
    db: Session = Depends(get_db),
    q: str | None = Query(None, description="Substring match on name or location"),
) -> list[FacilityOut]:
    stmt = select(Facility).order_by(Facility.name)
    if q:
        pattern = f"%{q}%"
        stmt = stmt.where(
            or_(
                Facility.name.ilike(pattern),
                Facility.location.ilike(pattern),
            )
        )
    return list(db.execute(stmt).scalars().all())


@router.get("/{facility_id}", response_model=FacilityOut)
def get_facility(facility_id: int, db: Session = Depends(get_db)) -> FacilityOut:
    row = db.get(Facility, facility_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Facility not found")
    return row
