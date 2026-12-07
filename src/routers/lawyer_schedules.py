
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from typing import List, Optional

import holidays

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from src.db.db import get_db

from src.models.lawyer import LawyersModel

from src.models.lawyer_schedule import (
    LawyerScheduleModel,
    LawyerScheduleHourModel
)

from src.models.appointment import (AppointmentModel, AppointmentStatus)

from src.shemas.relationship import (
    LawyerScheduleCreate,
    LawyerScheduleUpdate,
    LawyerScheduleResponse,
    LawyerAvailabilityResponse,
    AvailableTimeSlot
)

from src.dependencies import get_current_user
from src.models.user import UsersModel, AccountTypeEnum


router = APIRouter(prefix="/lawyer-schedules", tags=["Lawyer Schedules"])

BOGOTA_TZ = ZoneInfo("America/Bogota")

# =====================================================
# FUNCIONES AUXILIARES
# =====================================================

def get_lawyer_or_404(id_lawyer: int, db: Session) -> LawyersModel:

    lawyer = db.get(LawyersModel, id_lawyer)

    if not lawyer:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El abogado no existe"
        )

    return lawyer


def serialize_schedule(schedule: LawyerScheduleModel, db: Session) -> LawyerScheduleResponse:

    # Obtener las horas asociadas al día
    hours_db = db.exec(
        select(LawyerScheduleHourModel).where(
            LawyerScheduleHourModel.id_schedule
            == schedule.id_schedule
        )
    ).all()

    # Convertir los registros en una lista de horas
    hours = sorted(hour.start_time for hour in hours_db)

    return LawyerScheduleResponse(
        id_schedule=schedule.id_schedule,
        weekday=schedule.weekday,
        id_lawyer=schedule.id_lawyer,
        hours=hours
    )


def replace_schedule_hours(id_schedule: int, new_hours: List[time], db: Session):

    # Consultar las horas registradas anteriormente
    existing_hours = db.exec(
        select(LawyerScheduleHourModel).where(
            LawyerScheduleHourModel.id_schedule
            == id_schedule
        )
    ).all()

    # Eliminar las horas anteriores
    for hour in existing_hours:
        db.delete(hour)

    # Enviar las eliminaciones a la base de datos
    db.flush()

    # Registrar las nuevas horas
    for hour in new_hours:

        new_hour = LawyerScheduleHourModel(id_schedule=id_schedule, start_time=hour)

        db.add(new_hour)


def normalize_utc(value: datetime) -> datetime:

    # Los valores sin zona horaria se interpretan
    # como UTC. Esta convención debe coincidir
    # con la configuración de AppointmentModel.
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


def empty_availability(
    id_lawyer: int,
    target_date: date,
    is_holiday: bool = False,
    holiday_name: str | None = None) -> LawyerAvailabilityResponse:

    return LawyerAvailabilityResponse(
        id_lawyer=id_lawyer,
        date=target_date,
        is_holiday=is_holiday,
        holiday_name=holiday_name,
        available_slots=[]
    )


# =====================================================
# POST: CREAR HORARIO DE UN DÍA
# =====================================================

@router.post("/", response_model=LawyerScheduleResponse, status_code=status.HTTP_201_CREATED)
def create_lawyer_schedule(schedule: LawyerScheduleCreate, db: Session = Depends(get_db)):

    # 1. Comprobar que el abogado exista
    get_lawyer_or_404(schedule.id_lawyer, db)

    # 2. Comprobar que el día no esté registrado
    existing_schedule = db.exec(
        select(LawyerScheduleModel).where(
            LawyerScheduleModel.id_lawyer
            == schedule.id_lawyer,
            LawyerScheduleModel.weekday
            == schedule.weekday
        )
    ).first()

    if existing_schedule:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Este día ya tiene un horario registrado. "
                "Utiliza PUT para modificar sus horas."
            )
        )

    # 3. Crear el registro correspondiente al día
    schedule_db = LawyerScheduleModel(
    id_lawyer=schedule.id_lawyer,
    weekday=schedule.weekday,
    is_active=True)

    db.add(schedule_db)

    # Obtener el ID antes de guardar las horas
    db.flush()

    # 4. Crear cada hora seleccionada
    for hour in schedule.hours:

        hour_db = LawyerScheduleHourModel(id_schedule=schedule_db.id_schedule, start_time=hour)

        db.add(hour_db)

    # 5. Guardar todos los cambios
    db.commit()
    db.refresh(schedule_db)

    return serialize_schedule(schedule_db, db)


# =====================================================
# GET: CONSULTAR HORARIOS SEMANALES
# =====================================================

@router.get( "/lawyer/{id_lawyer}",response_model=List[LawyerScheduleResponse])
def get_lawyer_schedules(id_lawyer: int, db: Session = Depends(get_db)):

    get_lawyer_or_404(id_lawyer, db)

    schedules = db.exec(
        select(LawyerScheduleModel).where(
            LawyerScheduleModel.id_lawyer == id_lawyer
        ).order_by(LawyerScheduleModel.weekday)
    ).all()

    return [serialize_schedule(schedule, db) for schedule in schedules]


# =====================================================
# PUT: ACTUALIZAR HORAS DE UN DÍA
# =====================================================

@router.put("/{id_schedule}",response_model=LawyerScheduleResponse)
def update_lawyer_schedule(id_schedule: int, schedule_data: LawyerScheduleUpdate, db: Session = Depends(get_db)):

    # 1. Buscar el horario
    schedule_db = db.get(LawyerScheduleModel,id_schedule)

    if not schedule_db:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="El horario no existe")

    # 2. Reemplazar las horas anteriores
    replace_schedule_hours(id_schedule=id_schedule, new_hours=schedule_data.hours, db=db)

    # 3. Guardar los cambios
    db.commit()
    db.refresh(schedule_db)

    return serialize_schedule(schedule_db, db)


# =====================================================
# DELETE: ELIMINAR HORARIO DE UN DÍA
# =====================================================

@router.delete("/{id_schedule}", status_code=status.HTTP_200_OK)
def delete_lawyer_schedule(id_schedule: int, db: Session = Depends(get_db)):

    # 1. Buscar el horario
    schedule_db = db.get(LawyerScheduleModel,id_schedule)

    if not schedule_db:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="El horario no existe")

    # 2. Buscar las horas asociadas a ese día
    hours = db.exec(
        select(LawyerScheduleHourModel).where(
            LawyerScheduleHourModel.id_schedule == id_schedule
        )
    ).all()

    # 3. Eliminar las horas individuales
    for hour in hours:
        db.delete(hour)

    db.flush()

    # 4. Eliminar el registro del día
    db.delete(schedule_db)

    # 5. Guardar los cambios
    db.commit()

    return {"message": "Horario eliminado correctamente"}
    
# =====================================================
# GET: DISPONIBILIDAD REAL DEL ABOGADO
# =====================================================

# =====================================================
# GET: DISPONIBILIDAD REAL DEL ABOGADO
# =====================================================

@router.get("/availability/{id_lawyer}", response_model=LawyerAvailabilityResponse)
def get_lawyer_availability(id_lawyer: int, target_date: date, 
                            exclude_appointment_id: Optional[int] = None, db: Session = Depends(get_db),
                            current_user: UsersModel = Depends(get_current_user)):

    # 1. Verificar que el abogado exista

    get_lawyer_or_404(id_lawyer, db)

    # 2. Validar la cita que se está reagendando

    if exclude_appointment_id is not None:

        appointment_db = db.get(
            AppointmentModel,
            exclude_appointment_id
        )

        if not appointment_db:

            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="La cita no existe"
            )

        if (
            current_user.account_type != AccountTypeEnum.CLIENT
            or appointment_db.id_client != current_user.id
            or appointment_db.id_lawyer != id_lawyer
        ):

            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No tienes permiso para reagendar esta cita"
            )

        if appointment_db.appointment_status not in {
            AppointmentStatus.PENDING,
            AppointmentStatus.CONFIRMED
        }:

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Esta cita no se puede reagendar"
            )

    # 3. Obtener fecha y hora actual en Colombia

    now_local = datetime.now(BOGOTA_TZ)

    # 4. Comprobar festivos colombianos

    colombian_holidays = holidays.country_holidays(
        "CO",
        years=target_date.year
    )

    holiday_name = colombian_holidays.get(target_date)

    if holiday_name:

        return empty_availability(
            id_lawyer=id_lawyer,
            target_date=target_date,
            is_holiday=True,
            holiday_name=str(holiday_name)
        )

    # 5. Comprobar si la fecha ya pasó

    if target_date < now_local.date():

        return empty_availability(
            id_lawyer=id_lawyer,
            target_date=target_date
        )

    # 6. Identificar el día de la semana

    weekday = target_date.weekday()

    # 7. Buscar el horario habitual

    schedule = db.exec(
        select(LawyerScheduleModel).where(
            LawyerScheduleModel.id_lawyer == id_lawyer,
            LawyerScheduleModel.weekday == weekday,
            LawyerScheduleModel.is_active == True
        )
    ).first()

    if not schedule:

        return empty_availability(
            id_lawyer=id_lawyer,
            target_date=target_date
        )

    # 8. Obtener las horas configuradas

    schedule_hours = db.exec(
        select(LawyerScheduleHourModel)
        .where(
            LawyerScheduleHourModel.id_schedule
            == schedule.id_schedule
        )
        .order_by(
            LawyerScheduleHourModel.start_time
        )
    ).all()

    if not schedule_hours:

        return empty_availability(
            id_lawyer=id_lawyer,
            target_date=target_date
        )

    # 9. Calcular inicio y final del día

    local_day_start = datetime.combine(
        target_date,
        time.min,
        tzinfo=BOGOTA_TZ
    )

    local_day_end = local_day_start + timedelta(days=1)

    utc_day_start = local_day_start.astimezone(
        timezone.utc
    )

    utc_day_end = local_day_end.astimezone(
        timezone.utc
    )

    # 10. Consultar citas que ocupan tiempo

    statement = select(AppointmentModel).where(
        AppointmentModel.id_lawyer == id_lawyer,

        AppointmentModel.appointment_status.in_([
            AppointmentStatus.PENDING,
            AppointmentStatus.CONFIRMED
        ]),

        AppointmentModel.start_time < utc_day_end,

        AppointmentModel.final_hour > utc_day_start
    )

    # Excluir únicamente la cita que se está reagendando

    if exclude_appointment_id is not None:

        statement = statement.where(
            AppointmentModel.id_appointment
            != exclude_appointment_id
        )

    appointments = db.exec(statement).all()

    # 11. Generar bloques disponibles

    available_slots = []

    for schedule_hour in schedule_hours:

        slot_start_local = datetime.combine(
            target_date,
            schedule_hour.start_time,
            tzinfo=BOGOTA_TZ
        )

        slot_end_local = (
            slot_start_local + timedelta(hours=1)
        )

        # Excluir horas pasadas

        if slot_start_local <= now_local:

            continue

        slot_start_utc = slot_start_local.astimezone(
            timezone.utc
        )

        slot_end_utc = slot_end_local.astimezone(
            timezone.utc
        )

        # 12. Comprobar cruces con otras citas

        overlaps_appointment = any(

            normalize_utc(appointment.start_time)
            < slot_end_utc

            and

            normalize_utc(appointment.final_hour)
            > slot_start_utc

            for appointment in appointments
        )

        # 13. Agregar el bloque si está disponible

        if not overlaps_appointment:

            available_slots.append(
                AvailableTimeSlot(
                    start_time=slot_start_utc,
                    end_time=slot_end_utc
                )
            )

    # 14. Ordenar las horas disponibles

    available_slots.sort(
        key=lambda slot: slot.start_time
    )

    # 15. Devolver disponibilidad

    return LawyerAvailabilityResponse(
        id_lawyer=id_lawyer,
        date=target_date,
        is_holiday=False,
        holiday_name=None,
        available_slots=available_slots
    )
    
    
    # =====================================================
# GET: FESTIVOS COLOMBIANOS POR MES
# =====================================================

@router.get("/holidays/{year}/{month}")
def get_colombian_holidays(
    year: int,
    month: int,
    current_user: UsersModel = Depends(get_current_user)
):

    if not 1 <= month <= 12:

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El mes debe estar entre 1 y 12"
        )

    if not 1900 <= year <= 2100:

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Año no válido"
        )

    colombian_holidays = holidays.country_holidays(
        "CO",
        years=year,
        language="es"
    )

    return [
        {
            "date": holiday_date.isoformat(),
            "name": holiday_name
        }
        for holiday_date, holiday_name
        in sorted(colombian_holidays.items())
        if holiday_date.month == month
    ]