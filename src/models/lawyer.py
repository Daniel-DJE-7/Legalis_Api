from typing import Optional, List

from sqlmodel import SQLModel, Field, Relationship


class Lawyer(SQLModel):
    schooling: Optional[str] = Field(
        default=None,
        description="Estudios del abogado",
        max_length=2000
    )

    type_excersise: Optional[str] = Field(
        default=None,
        description="Tipo de ejercicio profesional",
        max_length=50
    )

    company: Optional[str] = Field(
        default=None,
        description="Empresa para la que trabaja",
        max_length=250
    )

    hourly_rate: Optional[int] = Field(
        default=None,
        ge=0,
        description="Precio por hora de consulta en pesos colombianos (COP)"
    )


class LawyersModel(Lawyer, table=True):
    __tablename__ = "lawyers"

    id_lawyer: int = Field(foreign_key="users.id", primary_key=True, description="ID del abogado")

    user: "UsersModel" = Relationship(back_populates="lawyer")  # type: ignore

    lawyer_appointments: List["AppointmentModel"] = Relationship(back_populates="lawyer")  # type: ignore
    
    lawyer_schedules: List["LawyerScheduleModel"] = Relationship(back_populates="lawyer")  # type: ignore