
from fastapi import APIRouter, HTTPException, status, Depends
from sqlmodel import Session, select
from typing import List

from src.db.db import get_db
from src.models.document import Document, DocumentModel
from src.models.message import MessageModel
from src.shemas.relationship import (DocumentResponse, MessageResponseWithDocuments)


router = APIRouter(prefix="/documents", tags=["Documents"])


# POST: crear un documento
@router.post("/",response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
def create_document( document: Document,db: Session = Depends(get_db)):
    # 1. Comprobar si se proporcionó un mensaje asociado
    if document.id_mensaje is not None:

        # 2. Consultar si el mensaje existe
        message_db = db.get(MessageModel, document.id_mensaje)

        if not message_db:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, 
                                detail="El mensaje asociado no existe")

    # 3. Crear el documento
    document_db = DocumentModel.model_validate(document)

    # 4. Guardar en la sesión
    db.add(document_db)

    # 5. Confirmar los cambios en la base de datos
    db.commit()

    # 6. Recuperar el ID generado
    db.refresh(document_db)

    return document_db


# GET: consultar todos los documentos
@router.get("/", response_model=List[MessageResponseWithDocuments])
def get_list_of_all_messages(db: Session = Depends(get_db)):
    messages = db.exec(select(MessageModel)).all()

    response = []

    for message in messages:
        response.append({**message.model_dump(),"documents": [
            DocumentResponse.model_validate(document) for document in message.messages_documents
            ]
        })

    return response

# DELETE: eliminar un documento por su ID
@router.delete("/{document_id}", status_code=status.HTTP_200_OK)
def delete_document(document_id: int, db: Session = Depends(get_db)):
    # 1. Buscar el documento en la base de datos
    document_db = db.get(DocumentModel, document_id)

    # 2. Comprobar si existe
    if not document_db:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="El documento no existe")

    # 3. Eliminar el documento
    db.delete(document_db)

    # 4. Guardar la eliminación
    db.commit()

    return {"message": "Documento eliminado correctamente", "id_document": document_id}
