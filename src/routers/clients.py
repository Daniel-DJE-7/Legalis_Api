

from fastapi import APIRouter, HTTPException, status, Depends
from sqlmodel import Session, select
from typing import List
from src.db.db import get_db
from src.models.client import ClientModel
from src.models.user import UsersModel
from src.shemas.relationship import ClientCreate, ClientResponse

router = APIRouter(prefix="/clients", tags=["Clients"])


# POST: asignar un usuario existente como cliente
# @router.post("/",response_model=ClientResponse,status_code=status.HTTP_201_CREATED)
# def create_client(client: ClientCreate,db: Session = Depends(get_db)):
#    #consulta el usuario
#     user_db = db.get(UsersModel, client.id_client)
#     #verifica que el user exista
#     if not user_db:
#         raise HTTPException(
#             status_code=status.HTTP_404_NOT_FOUND,
#             detail="User doesn't exist"
#         )

#     #consulta el cliente
#     client_db = db.get(ClientModel, client.id_client)
#     #verifica que el cliente exista
#     if client_db:
#         raise HTTPException(status_code=409, detail="El usuario ya está registrado como cliente")

#     client_db = ClientModel(id_client=client.id_client)
#     db.add(client_db)
#     db.commit()
#     db.refresh(client_db)

#     return ClientResponse(id_client=client_db.id_client, user=user_db)


# GET: consultar todos los clientes
@router.get("/", response_model=List[ClientResponse])
def get_list_of_all_clients(db: Session = Depends(get_db)):
    clients = db.exec(select(ClientModel)).all()

    return [
        ClientResponse(id_client=client.id_client,user=client.user) for client in clients
    ]
