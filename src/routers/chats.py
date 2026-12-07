from fastapi import APIRouter, HTTPException, status, Depends
from sqlmodel import Session, select
from typing import List
from src.models.user import UsersModel
from src.db.db import get_db
from src.models.chat import Chat, ChatModel
from src.models.user import UsersModel
from src.shemas.relationship import (ChatsResponseWithUsers, UserResponse)

router = APIRouter(prefix="/chats", tags=["Chats"])

#GET ALL LIST OF CLIENTS
@router.get("/", response_model=List[ChatsResponseWithUsers])
def get_list_of_all_chats(db: Session = Depends(get_db)):
    #esto consulta la BD y devuelve todos los chats
    chats = db.exec(select(ChatModel)).all()
    
    ## Construir la respuesta con los datos relacionados
    response = []
    
    for chat in chats:
        response.append({**chat.model_dump(),
            "client": UserResponse.model_validate(chat.user_client) 
            if chat.user_client else None,
            "lawyer": UserResponse.model_validate(chat.user_lawyer) 
            if chat.user_lawyer else None
        })
    return response


# GET: obtener un chat con los datos de su cliente y abogado
@router.get("/{chat_id}/users", response_model=ChatsResponseWithUsers)
def get_chat_with_users(chat_id:int, db:Session = Depends(get_db)):
    # Buscar el chat por su ID
    chat_db = db.get(ChatModel, chat_id)
    
    if not chat_db:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail= f"Chat with id {chat_id} wasn't found")
    
    # Construir la respuesta
    return {
        **chat_db.model_dump(),
        "client": UserResponse.model_validate(chat_db.user_client)
        if chat_db.user_client else None,
        "lawyer": UserResponse.model_validate(chat_db.user_lawyer)
        if chat_db.user_lawyer else None
    }
    
#POST: CREAR un chat
@router.post("/", response_model=ChatsResponseWithUsers, status_code=status.HTTP_201_CREATED)
def create_chat(chat: Chat, db: Session = Depends(get_db)):
    # Obtener la información del cliente
    client = db.get(UsersModel, chat.id_client)
    #verificar que el cliente exista
    if not client:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client doesn't exist")
    
    # Comprobar que el abogado exista
    lawyer = db.get(UsersModel, chat.id_lawyer)
    
    if not lawyer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lawyer doesn't exist")
    
    # Crear el chat
    chat_db = ChatModel.model_validate(chat)
    
    db.add(chat_db)
    db.commit()
    db.refresh(chat_db)
    
    # Preparar respuesta con los usuarios relacionados
    return {
        **chat_db.model_dump(), 
        "client": UserResponse.model_validate(chat_db.user_client)
        if chat_db.user_client else None,
        "lawyer": UserResponse.model_validate(chat_db.user_lawyer)
        if chat_db.user_lawyer else None
    }
    
@router.delete("/{chat_id}", status_code=status.HTTP_200_OK)
def delete_chat(chat_id: int, db: Session = Depends(get_db)):
    
    #buscar chat en la BD
    chat_db = db.get(ChatModel, chat_id)
    
    #Comprobar que el chat exista
    if not chat_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail= "Chat doesn't exist")
    
    #recorrer los mensajes relacionados con el chat
    for message in chat_db.chat_messages:
        #eliminar primero los documentos del chat
        for document in message.messages_documents:
            #elimina el documento
            db.delete(document)
            
        #elimina el mensaje
        db.delete(message)
    
    #eliminar el chat
    db.delete(chat_db)
    
    #guardar los cambios en la base de datos
    db.commit()
    
    return {"message": "Char delelted succesfully", "id_chat": chat_id}