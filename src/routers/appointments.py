
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from typing import List, Optional

import holidays

from fastapi import APIRouter, HTTPException, status, Depends
from sqlmodel import Session, select

from src.db.db import get_db

from src.dependencies import (
    get_current_user,
    require_client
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
from src.models.user import UsersModel, AccountTypeEnum
from src.models.client import ClientModel
from src.models.lawyer import LawyersModel
from src.models.lawyer_schedule import (
    LawyerScheduleModel,
    LawyerScheduleHourModel
)

from src.shemas.relationship import (
    AppointmentBookingCreate,
    AppointmentResponseWithDetails,
    AppointmentUpdate,
    AppointmentClientResponse,
    AppointmentLawyerResponse,
    SafePaymentResponse,
    ReviewResponse
)


router = APIRouter(
    prefix="/appointments",
    tags=["Appointments"]
)

BOGOTA_TZ = ZoneInfo("America/Bogota")


# ==========================================
# FUNCIONES AUXILIARES
# ==========================================

def normalize_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La fecha debe incluir zona horaria"
        )

    return value.astimezone(timezone.utc)


def validate_appointment_status_transition(
    current_status: AppointmentStatus,
    new_status: AppointmentStatus
):
    allowed_transitions = {
        AppointmentStatus.PENDING: {
            AppointmentStatus.CONFIRMED,
            AppointmentStatus.CANCELLED
        },
        AppointmentStatus.CONFIRMED: {
            AppointmentStatus.CONCLUDED,
            AppointmentStatus.CANCELLED
        },
        AppointmentStatus.CONCLUDED: set(),
        AppointmentStatus.CANCELLED: set()
    }

    if current_status == new_status:
        return

    if new_status not in allowed_transitions[current_status]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"No se puede cambiar una cita de "
                f"{current_status.value} a {new_status.value}"
            )
        )


def build_appointment_response(appointment):
    
    return {
        **appointment.model_dump(),

        "client": (
            AppointmentClientResponse.model_validate(
                appointment.client
            )
            if appointment.client else None
        ),

        "lawyer": (
            AppointmentLawyerResponse.model_validate(
                appointment.lawyer
            )
            if appointment.lawyer else None
        ),

        "payments": [
            SafePaymentResponse.model_validate(payment)
            for payment in appointment.payments
        ],

        "review": (
            ReviewResponse.model_validate(
                appointment.review
            )
            if appointment.review else None
        )
    }


def get_lawyer_or_404(
    id_lawyer: int,
    db: Session
) -> LawyersModel:

    lawyer = db.get(LawyersModel, id_lawyer)

    if not lawyer:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El abogado no existe"
        )

    return lawyer


def validate_hourly_rate(lawyer: LawyersModel) -> int:
    if lawyer.hourly_rate is None or lawyer.hourly_rate <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "El abogado debe configurar una tarifa "
                "por hora mayor que cero."
            )
        )

    return lawyer.hourly_rate


def get_total_paid(
    db: Session,
    appointment_id: int
) -> float:

    """
    Suma únicamente los pagos aprobados
    que todavía no han sido reembolsados.
    """

    payments = db.exec(
        select(PaymentModel).where(
            PaymentModel.appointment_id == appointment_id,
            PaymentModel.payment_status ==
            PaymentStatusEnum.APPROVED
        )
    ).all()

    return sum(
        payment.amount
        for payment in payments
    )


# ==========================================
# VALIDAR CONFIRMACIÓN DE UNA CITA
# ==========================================

def validate_appointment_confirmation(
    db: Session,
    appointment: AppointmentModel,
    total_paid: float
):

    # 1. Validar estado actual

    if appointment.appointment_status != AppointmentStatus.PENDING:

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Solo se pueden confirmar citas pendientes"
        )

    # 2. Validar horario

    if normalize_utc(appointment.start_time) <= datetime.now(timezone.utc):

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No se puede confirmar una cita que ya comenzó"
        )

    # 3. Validar precio

    if appointment.price <= 0:

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La cita no tiene un precio válido"
        )

    # 4. Permitir confirmar citas completamente pagadas

    if total_paid >= appointment.price:

        return

    # 5. Permitir confirmar citas presenciales
    # con un pago en efectivo registrado

    if appointment.modality == AppointmentModalityEnum.IN_PERSON:

        cash_payment = db.exec(
            select(PaymentModel).where(
                PaymentModel.appointment_id ==
                appointment.id_appointment,

                PaymentModel.payment_method ==
                MethodPaymentEnum.CASH,

                PaymentModel.payment_status ==
                PaymentStatusEnum.PENDING_IN_PERSON_PAYMENT
            )
        ).first()

        if (
            cash_payment
            and cash_payment.amount > 0
            and total_paid + cash_payment.amount ==
            appointment.price
        ):

            return

    # 6. Rechazar citas que no cumplen las condiciones

    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=(
            "La cita debe estar completamente pagada "
            "o tener un pago presencial en efectivo "
            "registrado por el saldo pendiente"
        )
    )


# ==========================================
# GESTIONAR PAGOS AL CANCELAR UNA CITA
# ==========================================

def cancel_appointment_payments(
    db: Session,
    appointment_id: int
):

    payments = db.exec(
        select(PaymentModel)
        .where(
            PaymentModel.appointment_id == appointment_id
        )
        .with_for_update()
    ).all()

    # Estados que requieren gestión con la pasarela
    # de pagos antes de cancelar la cita.

    blocked_statuses = {
        PaymentStatusEnum.APPROVED,
        PaymentStatusEnum.PENDING,
        PaymentStatusEnum.PROCESSING
    }

    # 1. Validar todos los pagos antes de modificarlos.

    for payment in payments:

        if payment.payment_status in blocked_statuses:

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "La cita tiene un pago aprobado, pendiente "
                    "o en proceso que debe gestionarse antes "
                    "de realizar la cancelación"
                )
            )

        if (
            payment.payment_status ==
            PaymentStatusEnum.PENDING_IN_PERSON_PAYMENT
            and payment.payment_method != MethodPaymentEnum.CASH
        ):

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="El estado del pago no es válido"
            )

    # 2. Cancelar los pagos presenciales pendientes.

    for payment in payments:

        if (
            payment.payment_method == MethodPaymentEnum.CASH
            and payment.payment_status ==
            PaymentStatusEnum.PENDING_IN_PERSON_PAYMENT
        ):

            payment.payment_status = (
                PaymentStatusEnum.CANCELLED
            )

            db.add(payment)

    # No realizar commit aquí.
    # La cita y sus pagos se guardan juntos.


def validate_appointment_schedule(
    db: Session,
    lawyer_id: int,
    start_time: datetime,
    duration_hours: int,
    exclude_appointment_id: Optional[int] = None
) -> datetime:

    if duration_hours < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La duración debe ser de al menos una hora"
        )

    start_utc = normalize_utc(start_time)

    final_utc = start_utc + timedelta(
        hours=duration_hours
    )

    now_utc = datetime.now(timezone.utc)

    if start_utc <= now_utc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No puedes reservar una fecha u hora pasada"
        )

    start_local = start_utc.astimezone(BOGOTA_TZ)

    if (
        start_local.minute != 0
        or start_local.second != 0
        or start_local.microsecond != 0
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Las citas deben comenzar en una hora exacta, "
                "por ejemplo 07:00 o 13:00"
            )
        )

    # Validar cada bloque de una hora
    for hour_index in range(duration_hours):

        current_local = (
            start_utc + timedelta(hours=hour_index)
        ).astimezone(BOGOTA_TZ)

        current_date = current_local.date()

        colombian_holidays = holidays.country_holidays(
            "CO",
            years=current_date.year
        )

        if current_date in colombian_holidays:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "No se pueden reservar citas "
                    "en festivos colombianos"
                )
            )

        schedule = db.exec(
            select(LawyerScheduleModel).where(
                LawyerScheduleModel.id_lawyer == lawyer_id,
                LawyerScheduleModel.weekday == current_local.weekday(),
                LawyerScheduleModel.is_active == True
            )
        ).first()

        if not schedule:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "El abogado no tiene un horario activo "
                    "para el día seleccionado"
                )
            )

        configured_hour = db.exec(
            select(LawyerScheduleHourModel).where(
                LawyerScheduleHourModel.id_schedule == schedule.id_schedule,
                LawyerScheduleHourModel.start_time == (
                    current_local.time().replace(tzinfo=None)
                )
            )
        ).first()

        if not configured_hour:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Una o más horas solicitadas no están "
                    "habilitadas en el horario del abogado"
                )
            )

    # Comprobar reservas existentes
    statement = select(AppointmentModel).where(
        AppointmentModel.id_lawyer == lawyer_id,
        AppointmentModel.appointment_status.in_([
            AppointmentStatus.PENDING,
            AppointmentStatus.CONFIRMED
        ]),
        AppointmentModel.start_time < final_utc,
        AppointmentModel.final_hour > start_utc
    )

    if exclude_appointment_id is not None:
        statement = statement.where(
            AppointmentModel.id_appointment != exclude_appointment_id
        )

    conflicting_appointment = db.exec(statement).first()

    if conflicting_appointment:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "El abogado ya tiene una cita pendiente "
                "o confirmada en ese horario"
            )
        )

    return final_utc


# ==========================================
# VERIFICAR PROPIEDAD DE LA CITA
# ==========================================

def validate_appointment_access(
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
            detail="No tienes acceso a esta cita"
        )


# ==========================================
# VALIDAR PERMISOS DE ACTUALIZACIÓN
# ==========================================

def validate_appointment_update_permissions(
    current_user: UsersModel,
    update_data: dict
):

    client_fields = {
        "start_time",
        "duration_hours",
        "modality",
        "appointment_status"
    }

    lawyer_fields = {
        "appointment_status"
    }

    if current_user.account_type == AccountTypeEnum.CLIENT:

        allowed_fields = client_fields

        allowed_statuses = {
            AppointmentStatus.CANCELLED
        }

    elif current_user.account_type == AccountTypeEnum.LAWYER:
        
        allowed_fields = lawyer_fields

        allowed_statuses = {
            AppointmentStatus.CONFIRMED,
            AppointmentStatus.CANCELLED,
            AppointmentStatus.CONCLUDED
    }

    else:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Perfil no autorizado"
        )

    if not set(update_data).issubset(allowed_fields):

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes permiso para modificar estos campos"
        )

    if "appointment_status" in update_data:

        if update_data["appointment_status"] not in allowed_statuses:

            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No tienes permiso para establecer este estado"
            )

# ==========================================
# GET: TODAS LAS CITAS DEL PERFIL AUTENTICADO
# ==========================================
@router.get(
    "/",
    response_model=List[AppointmentResponseWithDetails]
)
def get_list_of_all_appointments(
    db: Session = Depends(get_db),
    current_user: UsersModel = Depends(get_current_user)
):

    statement = select(AppointmentModel)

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

    appointments = db.exec(
        statement.order_by(
            AppointmentModel.start_time.desc()
        )
    ).all()

    return [
        build_appointment_response(appointment)
        for appointment in appointments
    ]



# ==========================================
# POST: CONTRATAR CITA Y REGISTRAR PAGO
# ==========================================

@router.post(
    "/",
    response_model=AppointmentResponseWithDetails,
    status_code=status.HTTP_201_CREATED
)
def create_appointment(
    appointment: AppointmentBookingCreate,
    db: Session = Depends(get_db),
    current_user: UsersModel = Depends(require_client)
):

    try:

        # 1. Obtener el cliente autenticado

        client_id = current_user.id

        client_db = db.get(
            ClientModel,
            client_id
        )

        if not client_db:

            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="El cliente no existe"
            )

        # 2. Validar método de pago y modalidad

        if (
            appointment.payment_method == MethodPaymentEnum.CASH
            and appointment.modality != AppointmentModalityEnum.IN_PERSON
        ):

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "El pago en efectivo solamente está "
                    "disponible para citas presenciales"
                )
            )

        # 3. Impedir pagos con tarjeta hasta integrar Nuvei

        if appointment.payment_method in {
            MethodPaymentEnum.CREDIT_CARD,
            MethodPaymentEnum.DEBIT_CARD
        }:

            raise HTTPException(
                status_code=status.HTTP_501_NOT_IMPLEMENTED,
                detail=(
                    "Los pagos con tarjeta todavía "
                    "no están disponibles"
                )
            )

        # 4. Obtener y bloquear el abogado durante la contratación

        lawyer_db = db.exec(
            select(LawyersModel)
            .where(
                LawyersModel.id_lawyer == appointment.id_lawyer
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        ).first()

        if not lawyer_db:

            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="El abogado no existe"
            )

        # 5. Validar que el abogado esté activo

        lawyer_user = db.get(
            UsersModel,
            appointment.id_lawyer
        )

        if not lawyer_user or not lawyer_user.is_active:

            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="La cuenta del abogado está inactiva"
            )

        # 6. Impedir contratar el perfil propio

        if lawyer_user.id_account == current_user.id_account:

            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No puedes reservar una cita contigo mismo"
            )

        # 7. Obtener la tarifa actual del abogado

        hourly_rate = validate_hourly_rate(
            lawyer_db
        )

        # 8. Calcular el precio real de la cita

        total_price = (
            hourly_rate * appointment.duration_hours
        )

        # 9. Comprobar que el precio no haya cambiado

        if appointment.expected_price != total_price:

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "El precio de la cita ha cambiado. "
                    "Consulta nuevamente la tarifa del abogado"
                )
            )

        # 10. Validar nuevamente la disponibilidad

        start_utc = normalize_utc(
            appointment.start_time
        )

        final_utc = validate_appointment_schedule(
            db=db,
            lawyer_id=appointment.id_lawyer,
            start_time=start_utc,
            duration_hours=appointment.duration_hours
        )

        # 11. Crear la cita sin confirmar la transacción

        appointment_db = AppointmentModel(
            start_time=start_utc,
            final_hour=final_utc,
            duration_hours=appointment.duration_hours,
            price=total_price,
            booked_hourly_rate=hourly_rate,
            modality=appointment.modality,
            appointment_status=AppointmentStatus.PENDING,
            id_lawyer=appointment.id_lawyer,
            id_client=client_id
        )

        db.add(appointment_db)

        # Obtener el ID de la cita sin ejecutar commit

        db.flush()

        # 12. Crear el pago presencial asociado a la cita

        payment_db = PaymentModel(
            payment_method=MethodPaymentEnum.CASH,
            date=datetime.now(timezone.utc),
            amount=total_price,
            token=None,
            nuvei_reference=None,
            payment_status=(
                PaymentStatusEnum.PENDING_IN_PERSON_PAYMENT
            ),
            appointment_id=appointment_db.id_appointment
        )

        db.add(payment_db)

        db.flush()

        # 13. Construir y validar la respuesta completa

        response = AppointmentResponseWithDetails.model_validate(
            build_appointment_response(appointment_db)
        )

        # 14. Guardar la cita y el pago en una única transacción

        db.commit()

        return response

    except Exception:

        # Si ocurre un error, revertir tanto la cita como el pago

        db.rollback()

        raise

# ==========================================
# PATCH: ACTUALIZAR O REAGENDAR CITA
# ==========================================

@router.patch(
    "/{appointment_id}",
    response_model=AppointmentResponseWithDetails,
    status_code=status.HTTP_200_OK
)
def update_appointment(
    appointment_id: int,
    appointment_data: AppointmentUpdate,
    db: Session = Depends(get_db),
    current_user: UsersModel = Depends(get_current_user)
):

    # 1. Buscar la cita

    appointment_db = db.get(
        AppointmentModel,
        appointment_id
    )

    if not appointment_db:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="La cita no existe"
        )

    # Verificar propiedad de la cita

    validate_appointment_access(
        appointment_db,
        current_user
    )

    # Bloquear primero el abogado

    db.exec(
        select(LawyersModel)
        .where(
            LawyersModel.id_lawyer ==
            appointment_db.id_lawyer
        )
        .with_for_update()
    ).first()

    # Bloquear y actualizar los datos de la cita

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
            detail="La cita no existe"
        )

    # Verificar nuevamente la propiedad

    validate_appointment_access(
        appointment_db,
        current_user
    )

    # 2. Impedir modificar citas cerradas

    if appointment_db.appointment_status in {
        AppointmentStatus.CANCELLED,
        AppointmentStatus.CONCLUDED
    }:

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "No se puede modificar una cita "
                "cancelada o finalizada"
            )
        )

    # 3. Obtener campos enviados

    update_data = appointment_data.model_dump(
        exclude_unset=True
    )

    # No aceptar valores nulos en campos obligatorios

    required_fields = {
        "start_time",
        "duration_hours",
        "modality",
        "appointment_status"
    }

    for field in required_fields:

        if field in update_data and update_data[field] is None:

            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"El campo {field} no puede ser null"
            )

    # Verificar permisos según el perfil autenticado

    validate_appointment_update_permissions(
        current_user=current_user,
        update_data=update_data
    )

    # 4. Validar transición de estado

    if "appointment_status" in update_data:

        validate_appointment_status_transition(
            current_status=appointment_db.appointment_status,
            new_status=update_data["appointment_status"]
        )

    # 5. Calcular nuevos valores

    new_start = normalize_utc(
        update_data.get(
            "start_time",
            appointment_db.start_time
        )
    )

    new_duration = update_data.get(
        "duration_hours",
        appointment_db.duration_hours
    )

    new_status = update_data.get(
        "appointment_status",
        appointment_db.appointment_status
    )

    new_final = new_start + timedelta(
        hours=new_duration
    )

    # 6. Consultar pagos aprobados

    total_paid = get_total_paid(
        db=db,
        appointment_id=appointment_id
    )

    # Consultar si existe un pago pendiente o en proceso

    pending_payment = db.exec(
        select(PaymentModel).where(
            PaymentModel.appointment_id == appointment_id,
            PaymentModel.payment_status.in_([
                PaymentStatusEnum.PENDING,
                PaymentStatusEnum.PROCESSING,
                PaymentStatusEnum.PENDING_IN_PERSON_PAYMENT
            ])
        )
    ).first()

    # Identificar cambios en la reserva

    booking_changed = any(
        field in update_data
        for field in (
            "start_time",
            "duration_hours",
            "modality"
        )
    )

    # Impedir combinar la cancelación con cambios en la reserva

    if (
        new_status == AppointmentStatus.CANCELLED
        and booking_changed
    ):

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "No puedes modificar y cancelar "
                "una cita en la misma solicitud"
            )
        )

    # Impedir modificaciones mientras existe un pago pendiente
    # Validar modificaciones cuando existe un pago pendiente

    if pending_payment and booking_changed:

        if (
            pending_payment.payment_status
            == PaymentStatusEnum.PENDING_IN_PERSON_PAYMENT
        ):

            # Permitir reagendar conservando la duración
            # y la modalidad originales.

            if (
                new_duration != appointment_db.duration_hours
                or update_data.get(
                    "modality",
                    appointment_db.modality
                ) != appointment_db.modality
            ):

                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "Puedes reagendar la cita, pero no modificar "
                        "su duración o modalidad mientras tenga "
                        "un pago presencial pendiente"
                    )
                )

        else:

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Debes resolver el pago pendiente "
                    "antes de modificar la reserva"
                )
            )

    # 7. Validar cambios de duración en citas pagadas

    # Impedir reducir horas de una cita pagada

    if (
        total_paid > 0
        and new_duration < appointment_db.duration_hours
    ):

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "No puedes reducir las horas de una cita pagada. "
                "Debes cancelar la cita, solicitar el reembolso "
                "total y crear una nueva reserva."
            )
        )

    # Impedir temporalmente aumentar horas de una cita pagada

    if (
        total_paid > 0
        and new_duration > appointment_db.duration_hours
    ):

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Por ahora no puedes aumentar la duración "
                "de una cita que ya tiene pagos aprobados"
            )
        )

    # 8. Validar confirmación y finalización de citas

    if "appointment_status" in update_data:

        # CONFIRMAR CITA

        if (
            new_status == AppointmentStatus.CONFIRMED
            and appointment_db.appointment_status !=
            AppointmentStatus.CONFIRMED
        ):

            validate_appointment_confirmation(
                db=db,
                appointment=appointment_db,
                total_paid=total_paid
            )

        # FINALIZAR CITA

        elif new_status == AppointmentStatus.CONCLUDED:

            # Verificar estado actual

            if appointment_db.appointment_status != AppointmentStatus.CONFIRMED:

                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "Solo se pueden finalizar "
                        "citas confirmadas"
                    )
                )

            # Verificar que terminó el horario

            if new_final > datetime.now(timezone.utc):

                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "No se puede finalizar una cita antes de que "
                        "termine su horario programado"
                    )
                )

            # Verificar que está completamente pagada

            if (
                appointment_db.price <= 0
                or total_paid < appointment_db.price
            ):

                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "No se puede finalizar una cita "
                        "que tiene un saldo pendiente"
                    )
                )

            # Verificar que no existan pagos en proceso

            if pending_payment:

                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "La cita tiene un pago pendiente "
                        "o en proceso"
                    )
                )

    # 9. Identificar cambio de horario

    schedule_changed = (
        "start_time" in update_data
        or "duration_hours" in update_data
    )

    # 10. Comprobar disponibilidad

    if new_status in {
        AppointmentStatus.PENDING,
        AppointmentStatus.CONFIRMED
    }:

        if (
            schedule_changed
            or new_status != appointment_db.appointment_status
        ):

            validate_appointment_schedule(
                db=db,
                lawyer_id=appointment_db.id_lawyer,
                start_time=new_start,
                duration_hours=new_duration,
                exclude_appointment_id=appointment_id
            )

    # 11. Recalcular precio utilizando la tarifa original

    if "duration_hours" in update_data:

        booked_rate = appointment_db.booked_hourly_rate

        if booked_rate <= 0:

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "La cita no tiene una tarifa original válida"
                )
            )

        appointment_db.price = (
            booked_rate * new_duration
        )

    # 12. Actualizar únicamente campos autorizados

    if "modality" in update_data:

        appointment_db.modality = update_data["modality"]

    if "appointment_status" in update_data:

        appointment_db.appointment_status = (
            update_data["appointment_status"]
        )

    if "duration_hours" in update_data:

        appointment_db.duration_hours = new_duration

    # 13. Actualizar fechas

    if schedule_changed:

        appointment_db.start_time = new_start

        appointment_db.final_hour = new_final

    # 14. Guardar cambios

    try:

        # Gestionar pagos asociados cuando se cancela la cita.

        if new_status == AppointmentStatus.CANCELLED:

            cancel_appointment_payments(
                db=db,
                appointment_id=appointment_id
            )

        db.add(appointment_db)

        # Guardar la cita y sus pagos en una misma transacción.

        db.commit()

    except Exception:

        db.rollback()

        raise

    db.refresh(appointment_db)

    return build_appointment_response(
        appointment_db
    )