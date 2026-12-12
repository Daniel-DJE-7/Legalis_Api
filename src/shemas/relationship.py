from sqlmodel import SQLModel, Field
from typing import Optional, List
from src.models.user import Users, AccountTypeEnum, SexEnum
from src.models.lawyer import Lawyer
from src.models.appointment import Appointment, AppointmentModalityEnum, AppointmentStatus
from src.models.payment import Payment, MethodPaymentEnum, PaymentStatusEnum
from src.models.chat import Chat
from src.models.message import Message
from src.models.document import Document
from src.models.review import Review
from datetime import datetime, date, time
from pydantic import AwareDatetime, field_validator


# ==========================================
# DATOS PARA REGISTRAR UNA CUENTA
# ==========================================

class UserCreate(Users):

    email: str = Field(
        min_length=2,
        max_length=254,
        description="Correo electrónico"
    )

    password: str = Field(
        min_length=8,
        description="Contraseña de la cuenta"
    )

    identity_card: str = Field(
        min_length=10,
        max_length=10,
        description="Documento de identidad"
    )

# Datos públicos del usuario: no devolver la contraseña
class UserPublicResponse(SQLModel):
    id: int
    name: str
    email: str
    identity_card: str
    phone_number: str
    sex: Optional[SexEnum] = None
    account_type: AccountTypeEnum
    is_active: bool

#respueste de un pago mostrando sus datos y su id
class UserResponse(UserPublicResponse):
    pass

# ==========================================
# DATOS PARA INICIAR SESIÓN
# ==========================================

class LoginRequest(SQLModel):

    email: str = Field(min_length=2)

    password: str = Field(min_length=8)


# ==========================================
# DATOS PARA CREAR UN SEGUNDO PERFIL
# ==========================================

class SecondaryProfileCreate(SQLModel):

    account_type: AccountTypeEnum = Field(
        description="Tipo de perfil adicional que desea crear"
    )

# ==========================================
# PERFIL AUTENTICADO
# ==========================================

class AuthenticatedProfileResponse(SQLModel):

    access_token: str

    token_type: str = "bearer"

    user: UserPublicResponse


# ==========================================
# RESPUESTA DEL INICIO DE SESIÓN
# ==========================================
class LoginResponse(SQLModel):

    id_account: int

    primary_account_type: AccountTypeEnum

    primary_user_id: int

    requires_profile_selection: bool = False

    profiles: List[AuthenticatedProfileResponse] = Field(
        default_factory=list
    )

# Respuesta de un cliente con los datos de su usuario
class ClientResponse(SQLModel):
    id_client: int
    user: UserPublicResponse

# Respuesta de un abogado con los datos de su usuario
class LawyerResponse(Lawyer):
    id_lawyer: int
    user: UserPublicResponse

# Datos necesarios para asignar un usuario como cliente
class ClientCreate(SQLModel):
    id_client: int


# Datos necesarios para asignar un usuario como abogado
class LawyerCreate(SQLModel):
    id_lawyer: int

# Datos para completar o actualizar el perfil del abogado
class LawyerUpdate(SQLModel):
    
    schooling: Optional[str] = Field(default=None,max_length=2000)

    type_excersise: Optional[str] = Field(default=None,max_length=50)

    company: Optional[str] = Field(default=None, max_length=250)

    hourly_rate: Optional[int] = Field(default=None, 
                                       ge=0,
                                       description="Tarifa por hora en pesos colombianos (COP)")

class PaymentResponse(Payment):
    id_payment: int
    
class PaymentCreate(SQLModel):
    appointment_id: int = Field(gt=0)
    payment_method: MethodPaymentEnum

# RESPUESTA BÁSICA DE UNA CITA
class AppointmentResponse(Appointment):
    id_appointment: int
    
# Datos que el cliente envía para reservar una cita
class AppointmentCreate(SQLModel):

    start_time: AwareDatetime = Field(description="Fecha y hora de inicio de la cita en UTC")

    duration_hours: int = Field(default=1, 
                                ge=1,
                                description="Cantidad de horas consecutivas que desea reservar")

    modality: AppointmentModalityEnum

    id_lawyer: int

# Datos necesarios para contratar una cita y registrar su pago
class AppointmentBookingCreate(AppointmentCreate):

    payment_method: MethodPaymentEnum = Field(
        description="Método de pago seleccionado por el cliente"
    )

    expected_price: int = Field(
        gt=0,
        description="Precio total mostrado al cliente antes de pagar"
    )


class ChatResponse(Chat):
    id_chat: int
    
class MessageResponse(Message):
    id_message: int

class DocumentResponse(Document):
    id_document: int

# Respuesta de una calificación mostrando sus datos y su ID
class ReviewResponse(Review):
    id_review: int

class ReviewCreate(SQLModel):
    id_client: int

    id_appointment: int

    rate: int = Field(gt=0, le=5, description="Calificación numérica de 1 a 5")

    raiting_description: Optional[str] = Field(default=None, 
                                               max_length=2000,
                                               description="Comentario del cliente sobre el abogado"
                                               )

# RELACIÓN: esquema de respuesta una cita pertenece a un cliente y a un abogado
class AppointmentResponseWithUsers(Appointment):
    id_appointment: int
    
    #Datos del cliente
    client: Optional[ClientResponse] = None
    
    #Datos del abogado
    lawyer: Optional[LawyerResponse] = None

class AppointmentParticipantResponse(SQLModel):
    
    id: int

    name: str

    account_type: AccountTypeEnum


class AppointmentClientResponse(SQLModel):

    id_client: int

    user: AppointmentParticipantResponse


class AppointmentLawyerResponse(Lawyer):

    id_lawyer: int

    user: AppointmentParticipantResponse


class SafePaymentResponse(SQLModel):

    id_payment: int

    appointment_id: Optional[int] = None

    payment_method: MethodPaymentEnum

    date: datetime

    amount: float

    payment_status: PaymentStatusEnum

# ESQUEMA DE RESPUESTA COMPLETA DE UNA CITA
class AppointmentResponseWithDetails(Appointment):
    
    id_appointment: int

    client: Optional[AppointmentClientResponse] = None

    lawyer: Optional[AppointmentLawyerResponse] = None

    payments: List[SafePaymentResponse] = Field(
        default_factory=list
    )

    review: Optional[ReviewResponse] = None

# RELACIÓN: esquema de respuesta una cita tiene muchos pagos
class PaymentResponseWithAppointmets(Payment):
    id_payment: int
    appointment: Optional[AppointmentResponse] = None
    
# esquema para responder una cita tiene muchos pagos
class AppointmentResponseWithPayments(Appointment):
    id_appointment: int
    payments: List[PaymentResponse] = Field(default_factory=list)######payment: List[PaymentResponse] = []
    

# RELACIÓN: un usuario puede tener muchos chats  
class UserResponseWithChats(UserResponse):
    # Chats en los que participa como cliente
    client_chats: List[ChatResponse] = Field(default_factory=list)
    # Chats en los que participa como abogado
    lawyer_chats: List[ChatResponse] = Field(default_factory=list)

# RELACIÓN: un chat tiene un cliente y un abogado
class ChatsResponseWithUsers(Chat):
    id_chat: int

    client: Optional[UserResponse] = None
    lawyer: Optional[UserResponse] = None

# RELACIÓN: un chat puede tener muchos mensajes
class ChatResponseWithMessages(Chat):
    id_chat: int

    messages: List[MessageResponse] = Field(default_factory=list)

# RELACIÓN: un mensaje pertenece a un chat
# y tiene un usuario emisor
class MessageResponseWithChat(Message):
    id_message: int

    chat: Optional[ChatResponse] = None
    user: Optional[UserResponse] = None

# RELACIÓN: un mensaje puede tener muchos documentos
class MessageResponseWithDocuments(Message):
    id_message: int

    documents: List[DocumentResponse] = Field(default_factory=list)

# RELACIÓN: un documento pertenece a un mensaje
class DocumentResponseWithMessages(Document):
    id_document: int

    message: Optional[MessageResponse] = None
    

#RELACIÓN: esquema de Respuesta de una cita que puede tener cero o una calificación
class AppointmentResponseWithReview(Appointment):
    id_appointment: int
    review: Optional[ReviewResponse] = None

# Respuesta de una calificación incluyendo los datos de su cita
class ReviewResponseWithAppointment(Review):
    id_review: int
    appointment: AppointmentResponse

# Datos para actualizar o reagendar una cita
class AppointmentUpdate(SQLModel):

    start_time: Optional[AwareDatetime] = None

    duration_hours: Optional[int] = Field(default=None, ge=1)

    modality: Optional[AppointmentModalityEnum] = None

    appointment_status: Optional[AppointmentStatus] = None

# ==========================================
# ESQUEMAS DE HORARIOS DE LOS ABOGADOS
# ==========================================

# Función compartida para validar las horas
def validate_schedule_hours(hours: List[time]) -> List[time]:

    # Comprobar que no existan horas repetidas
    if len(hours) != len(set(hours)):
        raise ValueError("No puedes repetir una hora")

    # Comprobar que las horas sean exactas
    for hour in hours:
        if (hour.minute != 0 
            or hour.second != 0 
            or hour.microsecond != 0 
            or hour.tzinfo is not None):
            raise ValueError("Las horas deben ser exactas, por ejemplo 07:00")

    # Ordenar las horas de menor a mayor
    return sorted(hours)

# Recibe los datos cuando el abogado registra un horario
class LawyerScheduleCreate(SQLModel):

    weekday: int = Field(ge=0, le=6, description="Día de la semana: lunes 0, domingo 6")

    id_lawyer: int = Field(gt=0)

    hours: List[time] = Field(default_factory=list)

    @field_validator("hours")
    @classmethod
    def validate_hours(cls, hours: List[time]) -> List[time]:
        return validate_schedule_hours(hours)


# Permite modificar las horas de un horario existente
class LawyerScheduleUpdate(SQLModel):

    hours: List[time]

    @field_validator("hours")
    @classmethod
    def validate_hours(cls, hours: List[time]) -> List[time]:
        return validate_schedule_hours(hours)


# Define los datos que devolverá la API
class LawyerScheduleResponse(SQLModel):

    id_schedule: int

    weekday: int

    id_lawyer: int

    hours: List[time] = Field(default_factory=list)

# ==========================================
# DISPONIBILIDAD DE LOS ABOGADOS
# ==========================================

class AvailableTimeSlot(SQLModel):
    start_time: datetime
    end_time: datetime


class LawyerAvailabilityResponse(SQLModel):
    id_lawyer: int
    date: date
    is_holiday: bool
    holiday_name: Optional[str] = None
    available_slots: List[AvailableTimeSlot] = Field(default_factory=list)


PaymentResponseWithAppointmets.model_rebuild()
AppointmentResponseWithUsers.model_rebuild()
AppointmentResponseWithPayments.model_rebuild()
AppointmentResponseWithReview.model_rebuild()
AppointmentResponseWithDetails.model_rebuild()
ReviewResponseWithAppointment.model_rebuild()
UserResponseWithChats.model_rebuild()
ChatsResponseWithUsers.model_rebuild()
ChatResponseWithMessages.model_rebuild()
MessageResponseWithChat.model_rebuild()
MessageResponseWithDocuments.model_rebuild()
DocumentResponseWithMessages.model_rebuild()



