
from typing import Optional
from enum import Enum

from sqlmodel import SQLModel, Field, Relationship


class FileTypeEnum(str, Enum):
    PDF = "PDF"
    PNG = "PNG"
    IMAGE = "IMAGE"
    JPG = "JPG"
    JPEG = "JPEG"
    VOICE_NOTE = "VOICE_NOTE"


class Document(SQLModel):
    filename: str = Field(
        min_length=1,
        description="Nombre del archivo"
    )

    store_url: str = Field(
        description="URL de almacenamiento del archivo"
    )

    file_type: FileTypeEnum = Field(
        default=FileTypeEnum.PDF,
        description="Tipo de archivo enviado"
    )

    file_size: int = Field(
        gt=0,
        description="Tamaño del archivo"
    )

    id_mensaje: Optional[int] = Field(
        default=None,
        foreign_key="messages.id_message"
    )


class DocumentModel(Document, table=True):
    __tablename__ = "documents"

    id_document: Optional[int] = Field(
        default=None,
        primary_key=True
    )

    message: Optional["MessageModel"] = Relationship(back_populates="messages_documents")#type: ignore

    