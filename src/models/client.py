from typing import Optional, List
from sqlmodel import SQLModel, Field, Relationship
from datetime import datetime


class ClientModel(SQLModel, table = True):
    __tablename__ = "clients"
    
    id_client: int = Field(foreign_key="users.id", primary_key=True, description="ID del cliente")
    
    user: "UsersModel" = Relationship(back_populates="client")#type: ignore
    
    # Un cliente puede tener muchas citas
    client_appointments: List["AppointmentModel"] = Relationship(back_populates="client")#type: ignore