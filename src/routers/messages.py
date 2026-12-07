from fastapi import APIRouter, HTTPException, status, Depends
from sqlmodel import Session, select
from typing import List
from src.db.db import get_db
from src.models.user import UsersModel
from src.models.message import Message, MessageModel
from src.models.chat import ChatModel
from src.shemas.relationship import (MessageResponse, MessageResponseWithDocuments, DocumentResponse)

router = APIRouter(prefix="/messages", tags=["Messages"])

#GET: Consultar todos los mensajes
@router.get("/", response_model=List[MessageResponse])
def get_list_of_all_messages(db: Session = Depends(get_db)):
    messages = db.exec(select(MessageModel)).all()# esto consulta la BD y devuelve todos los mensajes
    return messages

#POST: Crear chat
@router.post("/", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
def create_message(message: Message, db: Session = Depends(get_db)):
    #consulta la bd
    chat_db = db.get(ChatModel, message.chat_id)
    #verifica que el chat exista
    if not chat_db:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat doesn't exist")
    
    # Consultar la base de datos para comprobar que existe el emisor
    user_db = db.get(UsersModel, message.emisor_id)
    
    if not user_db:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User doesn't exist")
    
    # Comprobar que el emisor participa en ese chat
    
    if message.emisor_id not in(chat_db.id_client, chat_db.id_lawyer):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User doesn't participate in this chat")
    
    
    # Crear el objeto del modelo de base de datos
    message_db = MessageModel.model_validate(message)
    db.add(message_db)
    db.commit()
    db.refresh(message_db)

    return message_db


# GET: OBTENER LOS MENSAJES POR CHAT
@router.get("/chat/{chat_id}", response_model=List[MessageResponseWithDocuments])
def get_messages_by_chat(chat_id: int, db: Session = Depends(get_db)):
    chat_db = db.get(ChatModel, chat_id)
    
    if not chat_db:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat doesn't exist")
    
    #consultar los mensajes del chat
    messages = db.exec(select(MessageModel).where(MessageModel.chat_id == chat_id)).all()
    
    response = []
    
    for message in messages:
        response.append({**message.model_dump(), "documents": [
            DocumentResponse.model_validate(document)
            for document in message.messages_documents
            ]
        })
        
    return response


#DELETE: Borrar mensaje
@router.delete("/{message_id}", status_code=status.HTTP_200_OK)
def delete_message(message_id: int, db:Session = Depends(get_db)):
    #Consultat el mensaje en la bd
    message_db = db.get(MessageModel, message_id)
    
    #verificar que exista
    if not message_db:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="El mensaje no existe")
    
    #eliminar el mensaje
    db.delete(message_db)
    #confirmar la eliminación de los datos
    db.commit()
    #devolver una confirmación
    return {"message": "Message was deleted succesfully", "id_message": message_id}


