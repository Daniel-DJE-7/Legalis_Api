from fastapi import FastAPI
from sqlmodel import SQLModel
from src.db.db import engine
from src.routers import (users, payments, appointments, lawyers, clients, reviews, chats, messages, documents, lawyer_schedules)

# Registrar los modelos de la base de datos
from src.models.user import UsersModel
from src.models.account import AccountModel
from src.models.client import ClientModel
from src.models.lawyer import LawyersModel
from src.models.message import MessageModel
from src.models.chat import ChatModel
from src.models.document import DocumentModel
from src.models.appointment import AppointmentModel
from src.models.payment import PaymentModel
from src.models.review import ReviewModel
from src.models.lawyer_schedule import (
    LawyerScheduleModel,
    LawyerScheduleHourModel
)

app = FastAPI(title="Legalis App", 
              description="API for Legalis App", 
              version="1.0.0")

# Crear las tablas que no existan
SQLModel.metadata.create_all(engine)

# Registrar las rutas
app.include_router(users.router)
app.include_router(payments.router)
app.include_router(appointments.router)
app.include_router(lawyers.router)
app.include_router(clients.router)
app.include_router(reviews.router)
# app.include_router(notifications.router)
app.include_router(chats.router)
app.include_router(messages.router)
app.include_router(documents.router)
app.include_router(lawyer_schedules.router)