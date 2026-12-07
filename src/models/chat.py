from typing import Optional, List
from sqlmodel import SQLModel, Field, Relationship
from datetime import datetime
from enum import Enum

class ChatStatusEnum(str, Enum):
    ACTIVE = "activo"
    ARCHIVED = "archivado"
    DELETED = "eliminado"
    SILENCED = "silenciado"
    
class Chat(SQLModel):
    opening_date: datetime = Field(default_factory=datetime.now, description="fecha de apertura del chat")
    chat_status: ChatStatusEnum = Field(ChatStatusEnum.ACTIVE, description="estado del chat")
    id_client: int = Field(foreign_key="users.id")
    id_lawyer: int = Field(foreign_key="users.id")

class ChatModel(Chat, table=True):
    
    __tablename__ = "chats"
    
    id_chat: Optional[int] = Field(default=None, description="Id del chat", primary_key=True)
    
    # Un chat puede contener muchos mensajes.
    chat_messages: List["MessageModel"] = Relationship(back_populates="chat") #type: ignore
    
    #usuario que participa como cliente en muchos chats
    user_client: Optional["UsersModel"] = Relationship(back_populates="users_client", sa_relationship_kwargs={"foreign_keys": "ChatModel.id_client"}) # type: ignore
    #usuario que participa como abogado en muchos chats
    user_lawyer: Optional["UsersModel"] = Relationship(back_populates="users_lawyer", sa_relationship_kwargs={"foreign_keys": "ChatModel.id_lawyer"}) # type: ignore
    