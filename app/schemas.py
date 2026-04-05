from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.models import FacilityType


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    full_name: str | None = None


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class FacilityOut(BaseModel):
    id: int
    name: str
    description: str | None
    location: str | None
    facility_type: FacilityType
    created_at: datetime

    model_config = {"from_attributes": True}


class ResourceOut(BaseModel):
    id: int
    facility_id: int
    name: str

    model_config = {"from_attributes": True}


class SlotOut(BaseModel):
    id: int
    resource_id: int
    start_time: datetime
    end_time: datetime
    available: bool

    model_config = {"from_attributes": True}


class ReservationCreate(BaseModel):
    slot_id: int


class ReservationOut(BaseModel):
    id: int
    user_id: int
    resource_id: int
    slot_id: int
    created_at: datetime

    model_config = {"from_attributes": True}


class HealthOut(BaseModel):
    status: str = "ok"
