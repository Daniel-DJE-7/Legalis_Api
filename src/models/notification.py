# from typing import Optional
# from sqlmodel import SQLModel, Field, Relationship
# from datetime import datetime
# from enum import Enum

# class NotificationTypeEnum(str, Enum):
#     CHAT = "notification of chats"
#     APPOINTMENT = "notification of appointment"
#     PAYMENT = "notification of payment"

# class Notification(SQLModel):
#     title: str = Field(default=None, description="the notification's title", min_length=3, max_length=100)
#     content: str = Field(default=None, description="the notification's description", min_length=3, max_length=100)
#     notification_type: NotificationTypeEnum = Field(default=None, description="the notification's type")
#     read: bool = Field(default=False)
#     creation_date: datetime =  Field(default=None, description="the notification's date")
    
#     id_user_destiny: Optional[int] = Field(default=None, foreign_key="users.id")

# class NotificationModel(Notification, table=True):
#     __tablename__ = "notifications"
    
#     id_notification: int = Field(default=None, primary_key=True)
    
#     notification: Optional["UsersModel"] = Relationship(back_populates="notifications")# type: ignore #esto se escribe en singular para indicar que son muchas notificacion