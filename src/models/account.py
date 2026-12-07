from typing import Optional, List, TYPE_CHECKING

from sqlmodel import SQLModel, Field, Relationship
from sqlalchemy import CheckConstraint

if TYPE_CHECKING:
    from src.models.user import UsersModel


class AccountModel(SQLModel, table=True):

    __tablename__ = "accounts"

    __table_args__ = (
        CheckConstraint(
            "primary_account_type IN ('client', 'lawyer')",
            name="ck_accounts_primary_account_type"
        ),
        CheckConstraint(
            "email = LOWER(TRIM(email))",
            name="ck_accounts_normalized_email"
        ),
    )

    id_account: Optional[int] = Field(
        default=None,
        primary_key=True
    )

    email: str = Field(
        unique=True,
        min_length=2,
        max_length=254
    )

    password: str = Field(
        description="Contraseña protegida mediante hash"
    )

    identity_card: str = Field(
        unique=True,
        min_length=10,
        max_length=10
    )

    primary_account_type: str = Field(
        max_length=10,
        description="Perfil registrado originalmente"
    )

    users: List["UsersModel"] = Relationship(
        back_populates="account"
    )