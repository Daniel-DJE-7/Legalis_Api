# from fastapi import APIRouter, HTTPException, status, Depends
# from sqlmodel import Session, select
# from typing import List, Optional
# from src.db.db import get_db
# from src.models.notification import Notification, NotificationModel

# router = APIRouter(prefix="/notifications", tags=["Notifications"])

# #GET ALL LIST OF CLIENTS
# @router.get("/", response_model=List[NotificationModel])
# def get_list_of_all_notifications(db: Session = Depends(get_db)):
#     notification = db.exec(select(NotificationModel)).all()# esto consulta la BD y devuelve todos las notificaciones
#     return notification