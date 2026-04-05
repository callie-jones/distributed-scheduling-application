from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.booking_service import (
    BookingError,
    SlotNotFound,
    SlotUnavailable,
    create_reservation,
)
from app.database import get_db
from app.deps import get_current_user
from app.models import Reservation, User
from app.schemas import ReservationCreate, ReservationOut

router = APIRouter(prefix="/reservations", tags=["reservations"])


@router.post("", response_model=ReservationOut, status_code=status.HTTP_201_CREATED)
def book_slot(
    payload: ReservationCreate,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> ReservationOut:
    try:
        res = create_reservation(db, current_user.id, payload.slot_id)
    except SlotNotFound as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from e
    except SlotUnavailable as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e
    except BookingError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    return res


@router.get("/me", response_model=list[ReservationOut])
def my_reservations(
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> list[ReservationOut]:
    stmt = select(Reservation).where(Reservation.user_id == current_user.id).order_by(Reservation.id)
    return list(db.execute(stmt).scalars().all())
