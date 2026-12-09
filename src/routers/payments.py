from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, HTTPException, status, Depends
from sqlmodel import Session, select

from src.db.db import get_db

from src.dependencies import (
    get_current_user,
    require_client,
    require_lawyer
)

from src.models.user import (
    UsersModel,
    AccountTypeEnum
)

from src.models.appointment import (
    AppointmentModel,
    AppointmentStatus,
    AppointmentModalityEnum
)

from src.models.payment import (
    PaymentModel,
    PaymentStatusEnum,
    MethodPaymentEnum
)

from src.shemas.relationship import (
    SafePaymentResponse,
    PaymentCreate
)


router = APIRouter(
    prefix="/payments",
    tags=["Payments"]
)


# ==========================================
# VERIFICAR ACCESO A LOS PAGOS DE UNA CITA
# ==========================================

def validate_payment_access(
    appointment: AppointmentModel,
    current_user: UsersModel
):

    if current_user.account_type == AccountTypeEnum.CLIENT:

        has_access = (
            appointment.id_client == current_user.id
        )

    elif current_user.account_type == AccountTypeEnum.LAWYER:

        has_access = (
            appointment.id_lawyer == current_user.id
        )

    else:

        has_access = False

    if not has_access:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes acceso a los pagos de esta cita"
        )


# ==========================================
# GET: PAGOS DEL PERFIL AUTENTICADO
# ==========================================

@router.get(
    "/",
    response_model=List[SafePaymentResponse]
)
def get_list_of_all_payments(
    db: Session = Depends(get_db),
    current_user: UsersModel = Depends(get_current_user)
):

    statement = select(PaymentModel).join(
        AppointmentModel,
        PaymentModel.appointment_id ==
        AppointmentModel.id_appointment
    )

    if current_user.account_type == AccountTypeEnum.CLIENT:

        statement = statement.where(
            AppointmentModel.id_client == current_user.id
        )

    elif current_user.account_type == AccountTypeEnum.LAWYER:

        statement = statement.where(
            AppointmentModel.id_lawyer == current_user.id
        )

    else:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Perfil no autorizado"
        )

    return db.exec(
        statement.order_by(
            PaymentModel.date.desc()
        )
    ).all()


# ==========================================
# GET: PAGO POR ID
# ==========================================

@router.get(
    "/{payment_id}",
    response_model=SafePaymentResponse
)
def get_payment_with_appointment(
    payment_id: int,
    db: Session = Depends(get_db),
    current_user: UsersModel = Depends(get_current_user)
):

    payment = db.get(
        PaymentModel,
        payment_id
    )

    if not payment:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El pago no existe"
        )

    appointment = db.get(
        AppointmentModel,
        payment.appointment_id
    ) if payment.appointment_id is not None else None

    if not appointment:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="La cita asociada al pago no existe"
        )

    validate_payment_access(
        appointment,
        current_user
    )

    return payment


# ==========================================
# POST: CREAR PAGO
# ==========================================

@router.post(
    "/",
    response_model=SafePaymentResponse,
    status_code=status.HTTP_201_CREATED
)
def create_payment(
    payment_data: PaymentCreate,
    db: Session = Depends(get_db),
    current_user: UsersModel = Depends(require_client)
):

    # 1. Obtener y bloquear la cita

    appointment_db = db.exec(
        select(AppointmentModel)
        .where(
            AppointmentModel.id_appointment ==
            payment_data.appointment_id
        )
        .with_for_update()
    ).first()

    if not appointment_db:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="La cita no existe"
        )

    # 2. Verificar propiedad

    validate_payment_access(
        appointment_db,
        current_user
    )

    # 3. Validar estado de la cita

    if appointment_db.appointment_status in {
        AppointmentStatus.CANCELLED,
        AppointmentStatus.CONCLUDED
    }:

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No se puede iniciar un pago para esta cita"
        )

    # 4. Validar modalidad para pagos en efectivo

    if (
        payment_data.payment_method == MethodPaymentEnum.CASH
        and appointment_db.modality !=
        AppointmentModalityEnum.IN_PERSON
    ):

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "El pago en efectivo solamente está "
                "disponible para citas presenciales"
            )
        )

    # 5. Consultar pagos aprobados

    approved_payments = db.exec(
        select(PaymentModel).where(
            PaymentModel.appointment_id ==
            payment_data.appointment_id,

            PaymentModel.payment_status ==
            PaymentStatusEnum.APPROVED
        )
    ).all()

    # 6. Calcular total pagado

    total_paid = sum(
        payment.amount
        for payment in approved_payments
    )

    # 7. Calcular saldo pendiente

    pending_amount = max(
        0,
        appointment_db.price - total_paid
    )

    if pending_amount == 0:

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La cita ya está completamente pagada"
        )

    # 8. Comprobar pagos pendientes

    existing_payment = db.exec(
        select(PaymentModel).where(
            PaymentModel.appointment_id ==
            payment_data.appointment_id,

            PaymentModel.payment_status.in_([
                PaymentStatusEnum.PENDING,
                PaymentStatusEnum.PROCESSING,
                PaymentStatusEnum.PENDING_IN_PERSON_PAYMENT
            ])
        )
    ).first()

    if existing_payment:

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "La cita ya tiene un pago pendiente "
                "o en proceso"
            )
        )

    # 9. Definir estado inicial

    if payment_data.payment_method == MethodPaymentEnum.CASH:

        initial_status = (
            PaymentStatusEnum.PENDING_IN_PERSON_PAYMENT
        )

    else:

        initial_status = PaymentStatusEnum.PENDING

    # 10. Crear pago

    db_payment = PaymentModel(
        appointment_id=payment_data.appointment_id,
        payment_method=payment_data.payment_method,
        date=datetime.now(timezone.utc),
        amount=pending_amount,
        payment_status=initial_status,
        token=None,
        nuvei_reference=None
    )

    # 11. Guardar cambios

    try:

        db.add(db_payment)
        db.commit()
        db.refresh(db_payment)

    except Exception:

        db.rollback()
        raise

    return db_payment


# ==========================================
# PATCH: CONFIRMAR RECEPCIÓN DE EFECTIVO
# ==========================================

@router.patch(
    "/{payment_id}/confirm-cash",
    response_model=SafePaymentResponse,
    status_code=status.HTTP_200_OK
)
def confirm_cash_payment(
    payment_id: int,
    db: Session = Depends(get_db),
    current_user: UsersModel = Depends(require_lawyer)
):

    # 1. Buscar el pago

    payment_db = db.get(
        PaymentModel,
        payment_id
    )

    if not payment_db:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El pago no existe"
        )

    if payment_db.appointment_id is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El pago no tiene una cita asociada"
        )

    appointment_id = payment_db.appointment_id

    # 2. Obtener y bloquear primero la cita

    appointment_db = db.exec(
        select(AppointmentModel)
        .where(
            AppointmentModel.id_appointment ==
            appointment_id
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()

    if not appointment_db:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="La cita asociada al pago no existe"
        )

    # 3. Verificar propiedad de la cita

    validate_payment_access(
        appointment_db,
        current_user
    )

    # 4. Bloquear y actualizar los datos del pago

    payment_db = db.exec(
        select(PaymentModel)
        .where(
            PaymentModel.id_payment == payment_id,
            PaymentModel.appointment_id == appointment_id
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()

    if not payment_db:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El pago no existe"
        )

    # 5. Verificar modalidad de la cita

    if appointment_db.modality != AppointmentModalityEnum.IN_PERSON:

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Solo se pueden confirmar pagos en efectivo "
                "de citas presenciales"
            )
        )

    # 6. Verificar método de pago

    if payment_db.payment_method != MethodPaymentEnum.CASH:

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "El abogado solamente puede confirmar "
                "pagos en efectivo"
            )
        )

    # 7. Verificar si el pago ya fue aprobado

    if payment_db.payment_status == PaymentStatusEnum.APPROVED:

        return payment_db

    # 8. Verificar estado de la cita

    if appointment_db.appointment_status != AppointmentStatus.CONFIRMED:

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "La cita debe estar confirmada "
                "antes de registrar la recepción del efectivo"
            )
        )

    # 9. Verificar estado del pago

    if (
        payment_db.payment_status !=
        PaymentStatusEnum.PENDING_IN_PERSON_PAYMENT
    ):

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "El pago no se encuentra pendiente "
                "de pago presencial"
            )
        )

    # 10. Consultar pagos aprobados

    approved_payments = db.exec(
        select(PaymentModel).where(
            PaymentModel.appointment_id == appointment_id,

            PaymentModel.payment_status ==
            PaymentStatusEnum.APPROVED
        )
    ).all()

    total_paid = sum(
        payment.amount
        for payment in approved_payments
    )

    # 11. Calcular saldo pendiente

    pending_amount = (
        appointment_db.price - total_paid
    )

    if pending_amount <= 0:

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La cita ya está completamente pagada"
        )

    # 12. Validar importe del pago

    if (
        payment_db.amount <= 0
        or payment_db.amount != pending_amount
    ):

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "El valor del pago no coincide "
                "con el saldo pendiente de la cita"
            )
        )

    # 13. Confirmar recepción del efectivo

    payment_db.payment_status = (
        PaymentStatusEnum.APPROVED
    )

    # 14. Guardar cambios

    try:

        db.add(payment_db)
        db.commit()
        db.refresh(payment_db)

    except Exception:

        db.rollback()
        raise

    return payment_db