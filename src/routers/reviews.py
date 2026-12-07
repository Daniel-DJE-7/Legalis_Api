from fastapi import APIRouter, HTTPException, status, Depends
from sqlmodel import Session, select
from typing import List

from src.db.db import get_db

from src.models.review import ReviewModel
from src.models.appointment import AppointmentModel, AppointmentStatus
from src.models.client import ClientModel

from src.shemas.relationship import ReviewCreate, ReviewResponse

router = APIRouter(prefix="/reviews", tags=["Reviews"])


# GET: consultar todas las reseñas
@router.get("/", response_model=List[ReviewResponse])
def get_list_of_all_reviews(db: Session = Depends(get_db)):

    reviews = db.exec(select(ReviewModel)).all()

    return reviews


# GET: consultar una reseña por ID
@router.get("/{review_id}", response_model=ReviewResponse)
def get_review_by_id(review_id: int, db: Session = Depends(get_db)):

    review_db = db.get(ReviewModel, review_id)

    if not review_db:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="La reseña no existe")

    return review_db


# POST: crear una reseña
@router.post("/",response_model=ReviewResponse,status_code=status.HTTP_201_CREATED)
def create_review(review_data: ReviewCreate, db: Session = Depends(get_db)):

    # 1. Consultar la bd para obtener la información del cliente
    client_db = db.get(ClientModel,review_data.id_client)

   # 2. Comprobar que el cliente exista
    if not client_db:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="El cliente no existe")

    # 3. Comprobar que la cita exista en la bd
    appointment_db = db.get(AppointmentModel, review_data.id_appointment)

    if not appointment_db:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="La cita no existe")

    # 4. Comprobar que la cita pertenezca al cliente
    if appointment_db.id_client != review_data.id_client:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, 
                            detail="Esta cita no pertenece al cliente")

    # 4. Comprobar que la cita esté concluida
    if appointment_db.appointment_status != AppointmentStatus.CONCLUDED:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Solo puedes calificar una cita concluida")

    # 5. Comprobar que la cita no tenga una reseña
    existing_review = db.exec(
        select(ReviewModel).where(ReviewModel.id_appointment == review_data.id_appointment)).first()

    if existing_review:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Esta cita ya tiene una reseña")

    # 6. Crear la reseña
    review_db = ReviewModel(id_appointment=review_data.id_appointment,
                            rate=review_data.rate,
                            raiting_description=review_data.raiting_description)

    try:
        db.add(review_db)
        db.commit()
        db.refresh(review_db)

        return review_db

    except Exception:

        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No fue posible guardar la reseña"
        )
        
