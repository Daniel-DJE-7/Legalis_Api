from typing import Optional
from sqlmodel import SQLModel, Field, Relationship

class Review(SQLModel):
    raiting_description: Optional[str] = Field(default=None, description="calificación escrita del cliente al abogado", max_length=2000)
    rate: Optional[int] = Field(default=None, description="calificación numerica", gt=0, le=5)
    id_appointment: int = Field(foreign_key="appointments.id_appointment", unique=True)
    
class ReviewModel(Review, table=True):
    __tablename__= "reviews"
    
    id_review: Optional[int] = Field(default=None, description="id de la calificación", primary_key=True)
    # relacion 1 calificacion pertener a 1 sola cita
    appointment: "AppointmentModel" = Relationship(back_populates="review")#type: ignore