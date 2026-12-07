from fastapi import HTTPException, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from sqlmodel import Session

import jwt

from src.db.db import get_db

from src.models.user import UsersModel, AccountTypeEnum

from src.security import decode_access_token


bearer_scheme = HTTPBearer(auto_error=False)


# ==========================================
# OBTENER EL USUARIO AUTENTICADO
# ==========================================

def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        bearer_scheme
    ),
    db: Session = Depends(get_db)
) -> UsersModel:

    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token inválido o sesión expirada",
        headers={"WWW-Authenticate": "Bearer"}
    )

    # 1. Comprobar que se recibió un token

    if credentials is None:

        raise unauthorized

    # 2. Validar el JWT

    try:

        payload = decode_access_token(
            credentials.credentials
        )

        user_id = int(payload["sub"])

        account_type = AccountTypeEnum(
            payload["account_type"]
        )

        if user_id <= 0:

            raise unauthorized

    except (
        jwt.InvalidTokenError,
        ValueError,
        KeyError,
        TypeError
    ):

        raise unauthorized

    # 3. Buscar el usuario en PostgreSQL

    user = db.get(
        UsersModel,
        user_id
    )

    # 4. Comprobar que el perfil exista y esté activo

    if user is None or not user.is_active:

        raise unauthorized

    # 5. Comprobar que el rol coincida con el JWT

    if user.account_type != account_type:

        raise unauthorized

    return user


# ==========================================
# REQUERIR PERFIL CLIENTE
# ==========================================

def require_client(
    current_user: UsersModel = Depends(get_current_user)
) -> UsersModel:

    if current_user.account_type != AccountTypeEnum.CLIENT:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta operación requiere un perfil cliente"
        )

    return current_user


# ==========================================
# REQUERIR PERFIL ABOGADO
# ==========================================

def require_lawyer(
    current_user: UsersModel = Depends(get_current_user)
) -> UsersModel:

    if current_user.account_type != AccountTypeEnum.LAWYER:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta operación requiere un perfil abogado"
        )

    return current_user