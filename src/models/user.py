from typing import Optional, List, TYPE_CHECKING
from sqlmodel import SQLModel, Field, Relationship
from sqlalchemy import UniqueConstraint
from datetime import datetime
from enum import Enum

if TYPE_CHECKING:
    from src.models.account import AccountModel
    from src.models.message import MessageModel
    from src.models.chat import ChatModel
    from src.models.client import ClientModel
    from src.models.lawyer import LawyersModel


# -----------------------------------
# ENUMS
# -----------------------------------

class AccountTypeEnum(str, Enum):
    CLIENT = "client"
    LAWYER = "lawyer"


class SexEnum(str, Enum):
    MALE = "male"
    FEMALE = "female"
    NONE = "none"


# -----------------------------------
# BASE MODEL: DATOS DEL USUARIO
# -----------------------------------

class Users(SQLModel):

    name: str = Field(
        min_length=3,
        max_length=100,
        description="Nombre del usuario"
    )

    phone_number: str = Field(
        min_length=10,
        max_length=10,
        description="Número de teléfono"
    )

    sex: Optional[SexEnum] = Field(
        default=SexEnum.NONE,
        nullable=True,
        description="Sexo del usuario"
    )

    account_type: AccountTypeEnum


# -----------------------------------
# DATABASE MODEL: TABLA USERS
# -----------------------------------

class UsersModel(Users, table=True):

    __tablename__ = "users"

    __table_args__ = (
        UniqueConstraint(
            "id_account",
            "account_type",
            name="uq_users_account_account_type"
        ),
    )

    id: Optional[int] = Field(
        default=None,
        primary_key=True
    )

    id_account: int = Field(
        foreign_key="accounts.id_account",
        index=True,
        nullable=False
    )

    # Estado del perfil
    is_active: bool = Field(default=True)

    # Fecha de eliminación del perfil
    account_deleted_at: Optional[datetime] = Field(
        default=None
    )

    # Relación con la cuenta
    account: "AccountModel" = Relationship(
        back_populates="users"
    )

    # Relación con los mensajes
    users_messages: List["MessageModel"] = Relationship(
        back_populates="user",
        sa_relationship_kwargs={
            "foreign_keys": "MessageModel.emisor_id"
        }
    )

    # Relación con chats como cliente
    users_client: List["ChatModel"] = Relationship(
        back_populates="user_client",
        sa_relationship_kwargs={
            "foreign_keys": "ChatModel.id_client"
        }
    )

    # Relación con chats como abogado
    users_lawyer: List["ChatModel"] = Relationship(
        back_populates="user_lawyer",
        sa_relationship_kwargs={
            "foreign_keys": "ChatModel.id_lawyer"
        }
    )

    # Relación con el perfil de cliente
    client: Optional["ClientModel"] = Relationship(
        back_populates="user"
    )

    # Relación con el perfil de abogado
    lawyer: Optional["LawyersModel"] = Relationship(
        back_populates="user"
    )

    # Propiedades obtenidas desde accounts
    @property
    def email(self) -> str:
        return self.account.email

    @property
    def identity_card(self) -> str:
        return self.account.identity_card


# -----------------------------------
# UPDATE MODEL: ACTUALIZAR USUARIO
# -----------------------------------

class UsersUpdate(SQLModel):

    name: Optional[str] = Field(
        default=None,
        min_length=3,
        max_length=100
    )

    email: Optional[str] = Field(
        default=None,
        min_length=2,
        max_length=254
    )

    password: Optional[str] = Field(
        default=None,
        min_length=8
    )

    identity_card: Optional[str] = Field(
        default=None,
        min_length=10,
        max_length=10
    )

    phone_number: Optional[str] = Field(
        default=None,
        min_length=10,
        max_length=10
    )

    sex: Optional[SexEnum] = Field(
        default=None,
        nullable=True
    )