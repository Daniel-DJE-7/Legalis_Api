
from datetime import time
from typing import Optional

from sqlmodel import SQLModel, Field, Relationship


# ==========================================
# HORARIO SEMANAL DEL ABOGADO
# ==========================================

class LawyerSchedule(SQLModel):

    weekday: int = Field(
        ge=0,
        le=6,
        description="Día de la semana: lunes 0, domingo 6"
    )

    is_active: bool = Field(default=True)

    id_lawyer: int = Field(
        foreign_key="lawyers.id_lawyer",
        index=True
    )


class LawyerScheduleModel(LawyerSchedule, table=True):

    __tablename__ = "lawyer_schedules"

    id_schedule: Optional[int] = Field(
        default=None,
        primary_key=True
    )

    lawyer: "LawyersModel" = Relationship(back_populates="lawyer_schedules")  # type: ignore

    hours: list["LawyerScheduleHourModel"] = Relationship(
        back_populates="schedule"
    )


# ==========================================
# HORAS INDIVIDUALES DE CADA DÍA
# ==========================================

class LawyerScheduleHour(SQLModel):

    id_schedule: int = Field(
        foreign_key="lawyer_schedules.id_schedule",
        index=True
    )

    start_time: time = Field(
        description="Hora de inicio de una cita de 60 minutos"
    )


class LawyerScheduleHourModel(
    LawyerScheduleHour,
    table=True
):

    __tablename__ = "lawyer_schedule_hours"

    id_hour: Optional[int] = Field(
        default=None,
        primary_key=True
    )

    schedule: LawyerScheduleModel = Relationship(
        back_populates="hours"
    )
