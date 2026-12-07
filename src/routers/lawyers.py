
from fastapi import APIRouter, HTTPException, status, Depends
from sqlmodel import Session, select
from typing import List

from src.db.db import get_db
from src.models.lawyer import LawyersModel
from src.models.user import UsersModel, AccountTypeEnum
from src.shemas.relationship import LawyerCreate, LawyerResponse, LawyerUpdate, UserPublicResponse

router = APIRouter(prefix="/lawyers", tags=["Lawyers"])


# POST: asignar un usuario existente como abogado
# @router.post( "/",response_model=LawyerResponse,status_code=status.HTTP_201_CREATED)
# def create_lawyer(lawyer: LawyerCreate,db: Session = Depends(get_db)):
#     user_db = db.get(UsersModel, lawyer.id_lawyer)

#     if not user_db:
#         raise HTTPException(
#             status_code=404,
#             detail="El usuario no existe"
#         )

#     lawyer_db = db.get(LawyersModel, lawyer.id_lawyer)

#     if lawyer_db:
#         raise HTTPException(status_code=409,detail="El usuario ya está registrado como abogado")

#     lawyer_db = LawyersModel(id_lawyer=lawyer.id_lawyer)
#     db.add(lawyer_db)
#     db.commit()
#     db.refresh(lawyer_db)

#     return LawyerResponse(id_lawyer=lawyer_db.id_lawyer,user=user_db)


# GET: consultar todos los abogados
@router.get("/", response_model=List[LawyerResponse])
def get_list_of_all_lawyers(db: Session = Depends(get_db)):

    lawyers = db.exec(select(LawyersModel)).all()

    return [
        LawyerResponse(
            id_lawyer=lawyer.id_lawyer,
            schooling=lawyer.schooling,
            type_excersise=lawyer.type_excersise,
            company=lawyer.company,
            hourly_rate=lawyer.hourly_rate,
            user=UserPublicResponse.model_validate(lawyer.user)
        )
        for lawyer in lawyers
    ]

# PATCH: completar o actualizar el perfil de un abogado
@router.patch("/{id_lawyer}/profile", response_model=LawyerResponse, status_code=status.HTTP_200_OK)
def update_lawyer_profile(id_lawyer: int, lawyer_data: LawyerUpdate, db: Session = Depends(get_db)):

    # 1. Buscar el perfil del abogado
    lawyer_db = db.get(LawyersModel, id_lawyer)

    if not lawyer_db:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="El perfil del abogado no existe")

    # 2. Comprobar que la cuenta principal exista y sea de abogado
    user_db = db.get(UsersModel, id_lawyer)

    if not user_db or user_db.account_type != AccountTypeEnum.LAWYER:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="La cuenta de abogado no existe")

    # 3. Obtener solamente los campos enviados
    update_data = lawyer_data.model_dump(exclude_unset=True)

    # 4. Actualizar el perfil
    lawyer_db.sqlmodel_update(update_data)

    try:
        db.add(lawyer_db)
        db.commit()
        db.refresh(lawyer_db)

        # 5. Preparar la respuesta con los datos del usuario
        return {**lawyer_db.model_dump(), "user": UserPublicResponse.model_validate(user_db)}

    except Exception:

        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No fue posible actualizar el perfil del abogado"
        )

