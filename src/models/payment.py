
from typing import Optional
from datetime import datetime
from enum import Enum

from sqlmodel import SQLModel, Field, Relationship


class MethodPaymentEnum(str, Enum):
    CREDIT_CARD = "tarjeta de credito"
    DEBIT_CARD = "tarjeta debito"
    CASH = "efectivo"


class PaymentStatusEnum(str, Enum):
    PENDING = "pago pendiente"
    APPROVED = "pago aprobado"
    DECLINED = "pago rechazado"
    REIMBURSED = "pago reembolsado"
    PENDING_IN_PERSON_PAYMENT = "pendiente de pago presencial"
    PROCESSING = "procesando pago"
    NONE = "none"


class Payment(SQLModel):
    payment_method: MethodPaymentEnum = Field(
        description="Método de pago"
    )

    date: datetime = Field(
        description="Fecha del pago"
    )

    amount: float = Field(
        description="Valor a pagar"
    )

    token: Optional[str] = Field(
        default=None,
        max_length=250,
        description="Token de pago"
    )

    nuvei_reference: Optional[str] = Field(
        default=None,
        max_length=255,
        description="Referencia de pago de Nuvei"
    )

    payment_status: PaymentStatusEnum = Field(
        default=PaymentStatusEnum.NONE,
        description="Estado del pago"
    )

    # ID de la cita asociada al pago
    appointment_id: Optional[int] = Field(
        default=None,
        foreign_key="appointments.id_appointment"
    )


class PaymentModel(Payment, table=True):
    __tablename__ = "payments"

    id_payment: Optional[int] = Field(
        default=None,
        primary_key=True
    )

    # Muchos pagos pueden pertenecer a una cita
    appointment: Optional["AppointmentModel"] = Relationship( back_populates="payments")#type:ignore

    
