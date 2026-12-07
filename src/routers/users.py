from fastapi import APIRouter, HTTPException, status, Depends
from sqlmodel import Session, select
from sqlalchemy.exc import IntegrityError
from typing import List

from src.db.db import get_db

from src.dependencies import get_current_user

from src.models.account import AccountModel

from src.models.user import (
    UsersModel,
    UsersUpdate,
    AccountTypeEnum
)

from src.shemas.relationship import (
    UserCreate,
    UserResponse,
    UserPublicResponse,
    LoginRequest,
    LoginResponse,
    AuthenticatedProfileResponse,
    SecondaryProfileCreate
)

from src.security import (
    hash_password,
    verify_password,
    create_access_token
)

from src.models.client import ClientModel
from src.models.lawyer import LawyersModel
from src.models.appointment import AppointmentModel
from src.models.chat import ChatModel
from src.models.payment import PaymentModel
from src.models.review import ReviewModel
from src.models.message import MessageModel
from src.models.document import DocumentModel

from src.models.lawyer_schedule import (
    LawyerScheduleModel,
    LawyerScheduleHourModel
)


router = APIRouter(
    prefix="/users",
    tags=["Users"]
)

# ==========================================
# GET: OBTENER TODOS LOS USUARIOS
# ==========================================

@router.get(
    "/",
    response_model=List[UserResponse]
)
def get_list_of_all_users(
    db: Session = Depends(get_db)
):

    users = db.exec(
        select(UsersModel).where(
            UsersModel.is_active == True
        )
    ).all()

    return users


# ==========================================
# POST: REGISTRAR UNA CUENTA NUEVA
# ==========================================

@router.post(
    "/",
    response_model=UserPublicResponse,
    status_code=status.HTTP_201_CREATED
)
def create_new_user(
    user_data: UserCreate,
    db: Session = Depends(get_db)
):

    email = user_data.email.strip().lower()

    if len(email) < 2:

        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Correo electrónico inválido"
        )

    # Comprobar si el correo ya está registrado
    existing_email = db.exec(
        select(AccountModel).where(
            AccountModel.email == email
        )
    ).first()

    if existing_email:

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El correo electrónico ya está registrado"
        )

    # Comprobar si el documento ya está registrado
    existing_identity = db.exec(
        select(AccountModel).where(
            AccountModel.identity_card == user_data.identity_card
        )
    ).first()

    if existing_identity:

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El documento de identidad ya está registrado"
        )

    try:

        # 1. Crear la cuenta de autenticación
        account = AccountModel(
            email=email,
            password=hash_password(user_data.password),
            identity_card=user_data.identity_card,
            primary_account_type=user_data.account_type.value
        )

        db.add(account)
        db.flush()

        # 2. Crear el usuario asociado a la cuenta
        db_user = UsersModel(
            id_account=account.id_account,
            name=user_data.name,
            phone_number=user_data.phone_number,
            sex=user_data.sex,
            account_type=user_data.account_type
        )

        db.add(db_user)
        db.flush()

        # 3. Crear el perfil correspondiente
        if db_user.account_type == AccountTypeEnum.CLIENT:

            client = ClientModel(
                id_client=db_user.id
            )

            db.add(client)

        elif db_user.account_type == AccountTypeEnum.LAWYER:

            lawyer = LawyersModel(
                id_lawyer=db_user.id
            )

            db.add(lawyer)

        # 4. Guardar todos los cambios
        db.commit()
        db.refresh(db_user)

        return db_user

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El correo o documento ya está registrado"
        )

    except Exception:

        db.rollback()
        raise


# ==========================================
# POST: INICIAR SESIÓN
# ==========================================

@router.post(
    "/login",
    response_model=LoginResponse,
    status_code=status.HTTP_200_OK
)
def login_user(
    login_data: LoginRequest,
    db: Session = Depends(get_db)
):

    email = login_data.email.strip().lower()

    # 1. Buscar la cuenta de autenticación
    account = db.exec(
        select(AccountModel).where(
            AccountModel.email == email
        )
    ).first()

    # 2. Verificar las credenciales
    if account is None or not verify_password(
        login_data.password,
        account.password
    ):

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Correo o contraseña incorrectos"
        )

    # 3. Obtener los perfiles activos
    users = db.exec(
        select(UsersModel).where(
            UsersModel.id_account == account.id_account,
            UsersModel.is_active == True
        )
    ).all()

    if not users:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La cuenta no tiene perfiles activos"
        )

    # 4. Identificar el perfil principal
    primary_user = next(
        (
            user for user in users
            if user.account_type.value == account.primary_account_type
        ),
        None
    )

    # Si el perfil principal ya no está disponible,
    # utilizar el otro perfil activo
    if primary_user is None:
        primary_user = users[0]

    # 5. Ordenar primero el perfil principal
    users = sorted(
        users,
        key=lambda user: user.id != primary_user.id
    )

    # 6. Generar un token por cada perfil
    authenticated_profiles = []

    for user in users:

        access_token = create_access_token(
            user_id=user.id,
            account_type=user.account_type.value
        )

        profile = AuthenticatedProfileResponse(
            access_token=access_token,
            token_type="bearer",
            user=UserPublicResponse.model_validate(user)
        )

        authenticated_profiles.append(profile)

    # 7. Devolver la cuenta y sus perfiles
    return LoginResponse(
        id_account=account.id_account,
        primary_account_type=primary_user.account_type,
        primary_user_id=primary_user.id,
        requires_profile_selection=False,
        profiles=authenticated_profiles
    )


# ==========================================
# POST: CREAR UN SEGUNDO PERFIL
# ==========================================

@router.post("/profiles", response_model=AuthenticatedProfileResponse, status_code=status.HTTP_201_CREATED)
def create_secondary_profile(
    profile_data: SecondaryProfileCreate,
    db: Session = Depends(get_db),
    current_user: UsersModel = Depends(get_current_user)
):

    try:

        # 1. Obtener y bloquear la cuenta durante
        # la creación del nuevo perfil

        account = db.exec(
            select(AccountModel)
            .where(
                AccountModel.id_account ==
                current_user.id_account
            )
            .with_for_update()
        ).first()

        if account is None:

            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="La cuenta no existe"
            )

        # 2. Comprobar si el perfil solicitado
        # ya pertenece a la cuenta

        existing_profile = db.exec(
            select(UsersModel).where(
                UsersModel.id_account == account.id_account,
                UsersModel.account_type ==
                profile_data.account_type
            )
        ).first()

        if existing_profile is not None:

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="La cuenta ya tiene un perfil de este tipo"
            )

        # 3. Crear el nuevo usuario utilizando
        # la misma cuenta de autenticación

        new_user = UsersModel(
            id_account=account.id_account,
            name=current_user.name,
            phone_number=current_user.phone_number,
            sex=current_user.sex,
            account_type=profile_data.account_type,
            is_active=True
        )

        db.add(new_user)
        db.flush()

        # 4. Crear el perfil correspondiente

        if new_user.account_type == AccountTypeEnum.CLIENT:

            new_client = ClientModel(
                id_client=new_user.id
            )

            db.add(new_client)

        elif new_user.account_type == AccountTypeEnum.LAWYER:

            new_lawyer = LawyersModel(
                id_lawyer=new_user.id
            )

            db.add(new_lawyer)

        db.flush()

        # 5. Generar un JWT para el nuevo perfil

        access_token = create_access_token(
            user_id=new_user.id,
            account_type=new_user.account_type.value
        )

        # 6. Construir la respuesta

        response = AuthenticatedProfileResponse(
            access_token=access_token,
            token_type="bearer",
            user=UserPublicResponse.model_validate(
                new_user
            )
        )

        # 7. Guardar todos los cambios

        db.commit()

        return response

    except HTTPException:

        db.rollback()
        raise

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No fue posible crear el perfil por un conflicto de integridad"
        )

    except Exception:

        db.rollback()
        raise

# ==========================================
# GET: CONSULTAR UN USUARIO POR ID
# ==========================================

@router.get(
    "/{user_id}",
    response_model=UserPublicResponse
)
def get_user_by_id(
    user_id: int,
    db: Session = Depends(get_db)
):

    user_db = db.get(UsersModel, user_id)

    if user_db is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El usuario no existe"
        )

    return user_db


# ==========================================
# PATCH: ACTUALIZAR UN USUARIO
# ==========================================

@router.patch(
    "/{user_id}",
    response_model=UserPublicResponse,
    status_code=status.HTTP_200_OK
)
def update_user_by_id(
    user_id: int,
    user_data: UsersUpdate,
    db: Session = Depends(get_db),
    current_user: UsersModel = Depends(get_current_user)
):

    user_db = db.get(UsersModel, user_id)

    if user_db is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El usuario no existe"
        )

    # Verificar que el perfil pertenezca a la cuenta
    if user_db.id_account != current_user.id_account:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No puedes modificar este perfil"
        )

    account = user_db.account

    update_data = user_data.model_dump(
        exclude_unset=True
    )

    # Validar campos que no admiten valores nulos
    for field in (
        "name",
        "email",
        "password",
        "identity_card",
        "phone_number"
    ):

        if field in update_data and update_data[field] is None:

            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"El campo {field} no puede ser null"
            )

    try:

        # ==================================
        # ACTUALIZAR DATOS DE ACCOUNTS
        # ==================================

        if "email" in update_data:

            new_email = update_data.pop(
                "email"
            ).strip().lower()

            if len(new_email) < 2:

                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Correo electrónico inválido"
                )

            existing_email = db.exec(
                select(AccountModel).where(
                    AccountModel.email == new_email,
                    AccountModel.id_account != account.id_account
                )
            ).first()

            if existing_email:

                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="El correo ya está registrado"
                )

            account.email = new_email

        if "identity_card" in update_data:

            new_identity = update_data.pop(
                "identity_card"
            )

            existing_identity = db.exec(
                select(AccountModel).where(
                    AccountModel.identity_card == new_identity,
                    AccountModel.id_account != account.id_account
                )
            ).first()

            if existing_identity:

                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="El documento ya está registrado"
                )

            account.identity_card = new_identity

        if "password" in update_data:

            new_password = update_data.pop(
                "password"
            )

            account.password = hash_password(
                new_password
            )

        # ==================================
        # ACTUALIZAR DATOS DE USERS
        # ==================================

        user_db.sqlmodel_update(update_data)

        db.add(account)
        db.add(user_db)

        db.commit()
        db.refresh(user_db)

        return user_db

    except HTTPException:

        db.rollback()
        raise

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El correo o documento ya está registrado"
        )

    except Exception:

        db.rollback()
        raise


# ==========================================
# DELETE: ELIMINAR UN PERFIL
# ==========================================

@router.delete(
    "/{user_id}",
    status_code=status.HTTP_200_OK
)
def delete_user_by_id(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: UsersModel = Depends(get_current_user)
):

    # 1. Buscar el perfil
    user_db = db.get(UsersModel, user_id)

    if user_db is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El perfil no existe"
        )

    # 2. Verificar la propiedad del perfil
    if user_db.id_account != current_user.id_account:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No puedes eliminar este perfil"
        )

    account = user_db.account

    account_id = account.id_account

    account_type = user_db.account_type

    try:

        # 3. Buscar las citas
        if account_type == AccountTypeEnum.CLIENT:

            appointments = db.exec(
                select(AppointmentModel).where(
                    AppointmentModel.id_client == user_id
                )
            ).all()

        else:

            appointments = db.exec(
                select(AppointmentModel).where(
                    AppointmentModel.id_lawyer == user_id
                )
            ).all()

        # 4. Eliminar pagos y reseñas
        for appointment in appointments:

            payments = db.exec(
                select(PaymentModel).where(
                    PaymentModel.appointment_id ==
                    appointment.id_appointment
                )
            ).all()

            reviews = db.exec(
                select(ReviewModel).where(
                    ReviewModel.id_appointment ==
                    appointment.id_appointment
                )
            ).all()

            for payment in payments:
                db.delete(payment)

            for review in reviews:
                db.delete(review)

        db.flush()

        # 5. Eliminar citas
        for appointment in appointments:
            db.delete(appointment)

        db.flush()

        # 6. Buscar chats relacionados
        chats = db.exec(
            select(ChatModel).where(
                (ChatModel.id_client == user_id) |
                (ChatModel.id_lawyer == user_id)
            )
        ).all()

        messages_to_delete = {}

        for chat in chats:

            for message in chat.chat_messages:

                messages_to_delete[
                    message.id_message
                ] = message

        # 7. Buscar mensajes enviados por el usuario
        user_messages = db.exec(
            select(MessageModel).where(
                MessageModel.emisor_id == user_id
            )
        ).all()

        for message in user_messages:

            messages_to_delete[
                message.id_message
            ] = message

        # 8. Eliminar documentos
        for message in messages_to_delete.values():

            documents = db.exec(
                select(DocumentModel).where(
                    DocumentModel.id_mensaje ==
                    message.id_message
                )
            ).all()

            for document in documents:
                db.delete(document)

        db.flush()

        # 9. Eliminar mensajes
        for message in messages_to_delete.values():
            db.delete(message)

        db.flush()

        # 10. Eliminar chats
        for chat in chats:
            db.delete(chat)

        db.flush()

        # 11. Eliminar el perfil correspondiente
        if account_type == AccountTypeEnum.CLIENT:

            client_db = db.get(
                ClientModel,
                user_id
            )

            if client_db:
                db.delete(client_db)

        else:

            # Eliminar horarios del abogado
            schedules = db.exec(
                select(LawyerScheduleModel).where(
                    LawyerScheduleModel.id_lawyer == user_id
                )
            ).all()

            for schedule in schedules:

                schedule_hours = db.exec(
                    select(LawyerScheduleHourModel).where(
                        LawyerScheduleHourModel.id_schedule ==
                        schedule.id_schedule
                    )
                ).all()

                for schedule_hour in schedule_hours:
                    db.delete(schedule_hour)

                db.flush()

                db.delete(schedule)

            db.flush()

            lawyer_db = db.get(
                LawyersModel,
                user_id
            )

            if lawyer_db:
                db.delete(lawyer_db)

        db.flush()

        # 12. Eliminar el usuario
        db.delete(user_db)
        db.flush()

        # 13. Comprobar si quedan perfiles vinculados
        remaining_profiles = db.exec(
            select(UsersModel).where(
                UsersModel.id_account == account_id
            )
        ).all()

        account_deleted = False

        if not remaining_profiles:

            # Si no quedan perfiles, eliminar la cuenta
            db.delete(account)

            account_deleted = True

        elif account.primary_account_type == account_type.value:

            # Si se eliminó el perfil principal,
            # el perfil restante pasa a ser el principal
            account.primary_account_type = (
                remaining_profiles[0].account_type.value
            )

            db.add(account)

        # 14. Guardar los cambios
        db.commit()

        return {
            "message": "El perfil fue eliminado correctamente",
            "user_id": user_id,
            "id_account": account_id,
            "account_type": account_type.value,
            "account_deleted": account_deleted
        }

    except Exception as error:

        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                "No fue posible eliminar el perfil. "
                "Se revirtieron los cambios."
            )
        ) from error