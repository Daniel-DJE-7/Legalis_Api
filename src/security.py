import os
import jwt

from datetime import datetime, timedelta, timezone
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError


password_hash = PasswordHash.recommended()

SECRET_KEY = os.environ["JWT_SECRET_KEY"]

ALGORITHM = "HS256"

ACCESS_TOKEN_EXPIRE_MINUTES = 60


# ==========================================
# PROTEGER CONTRASEÑA
# ==========================================

def hash_password(password: str) -> str:

    return password_hash.hash(password)


# ==========================================
# VERIFICAR CONTRASEÑA
# ==========================================

def verify_password(plain_password: str, hashed_password: str) -> bool:

    try:

        return password_hash.verify(
            plain_password,
            hashed_password
        )

    except (UnknownHashError, ValueError):

        return False


# ==========================================
# GENERAR TOKEN DE ACCESO
# ==========================================

def create_access_token(user_id: int, account_type: str) -> str:

    now = datetime.now(timezone.utc)

    expiration = now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

    payload = {
        "sub": str(user_id),
        "account_type": account_type,
        "token_type": "access",
        "iat": now,
        "exp": expiration
    }

    return jwt.encode(
        payload,
        SECRET_KEY,
        algorithm=ALGORITHM
    )


# ==========================================
# VERIFICAR TOKEN DE ACCESO
# ==========================================

def decode_access_token(token: str) -> dict:

    payload = jwt.decode(
        token,
        SECRET_KEY,
        algorithms=[ALGORITHM],
        options={
            "require": [
                "sub",
                "account_type",
                "token_type",
                "iat",
                "exp"
            ]
        }
    )

    if payload.get("token_type") != "access":

        raise jwt.InvalidTokenError("Tipo de token inválido")

    return payload