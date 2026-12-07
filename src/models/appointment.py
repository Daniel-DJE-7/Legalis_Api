from typing import Optional, List
from pydantic import AwareDatetime
from enum import Enum

from sqlmodel import SQLModel, Field, Relationship


class AppointmentStatus(str, Enum):
    CONFIRMED = "CONFIRMED"
    PENDING = "PENDING"
    CONCLUDED = "CONCLUDED"
    CANCELLED = "CANCELLED"


class AppointmentModalityEnum(str, Enum):
    VIRTUAL = "VIRTUAL"
    IN_PERSON = "IN_PERSON"


class Appointment(SQLModel):
    start_time: AwareDatetime = Field(
        description="Hora inicial de la cita en UTC"
    )

    final_hour: AwareDatetime = Field(
        description="Hora final de la cita en UTC"
    )

    duration_hours: int = Field(
        default=1,
        ge=1,
        description="Cantidad de horas reservadas"
    )

    price: int = Field(
        default=0,
        ge=0,
        description="Precio total de la cita en pesos colombianos (COP)"
    )

    modality: AppointmentModalityEnum = Field(
        description="Modalidad de la cita"
    )

    appointment_status: AppointmentStatus = Field(
        default=AppointmentStatus.PENDING,
        description="Estado de la cita"
    )

    booked_hourly_rate: int = Field(
        default=0,
        ge=0,
        description="Tarifa por hora fijada al crear la cita"
    )
    
    url_conference: Optional[str] = Field(
        default=None,
        max_length=255,
        description="URL de la videoconferencia"
    )

    id_lawyer: int = Field(
        foreign_key="lawyers.id_lawyer"
    )

    id_client: int = Field(
        foreign_key="clients.id_client"
    )


class AppointmentModel(Appointment, table=True):
    __tablename__ = "appointments"

    id_appointment: Optional[int] = Field(default=None, primary_key=True)

    client: "ClientModel" = Relationship(back_populates="client_appointments")  # type: ignore

    lawyer: "LawyersModel" = Relationship(back_populates="lawyer_appointments")  # type: ignore

    payments: List["PaymentModel"] = Relationship(back_populates="appointment")  # type: ignore

    review: Optional["ReviewModel"] = Relationship(back_populates="appointment")  # type: ignore