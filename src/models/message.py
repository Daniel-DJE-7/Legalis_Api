from typing import Optional, List
from sqlmodel import SQLModel, Field, Relationship
from datetime import datetime
from enum import Enum

class MessageStatusEnum(str, Enum):
    SENT = "message sent"
    DELIVERED = "message delivered"
    READ = "message read"
    ERROR = "error"
    
class Message(SQLModel):
    content: Optional[str] = Field(default=None, description="Contenido del mensaje")
    date_sent: datetime = Field(default_factory=datetime.now, description="Fecha en que se envio el mensaje")
    message_status: MessageStatusEnum = Field(default=MessageStatusEnum.SENT, description="Estado del mensaje enviado")
    emisor_id: int = Field(foreign_key="users.id")
    chat_id: int = Field(foreign_key="chats.id_chat")
    
class MessageModel(Message, table=True):
    __tablename__= "messages"
    
    id_message: Optional[int] = Field(default=None, primary_key=True)
    # Muchos mensajes pertenecen a un chat.
    chat: Optional["ChatModel"] = Relationship(back_populates="chat_messages")#type: ignore
    # Muchos mensajes pertenecen a un usuario emisor / usuario que envia el mensaje
    user: Optional["UsersModel"] = Relationship(back_populates="users_messages", sa_relationship_kwargs={"foreign_keys": "MessageModel.emisor_id"})#type: ignore
    # Un mensaje puede tener varios documentos adjuntos.
    messages_documents: List["DocumentModel"] = Relationship(back_populates="message")#type: ignore