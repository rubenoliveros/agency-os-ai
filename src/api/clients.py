from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.models.orm import Client
from src.models.schemas import AgencyMetricsSummary, ClientCreate, ClientMetrics, ClientRead
from src.services.metrics import calculate_agency_summary, calculate_client_metrics

router = APIRouter(prefix="/api/v1", tags=["Clients & Metrics"])


@router.get("/clients", response_model=list[ClientRead])
def list_clients(db: Session = Depends(get_db)) -> list[Client]:
    return list(db.scalars(select(Client).order_by(Client.id)))


@router.post("/clients", response_model=ClientRead, status_code=status.HTTP_201_CREATED)
def create_client(payload: ClientCreate, db: Session = Depends(get_db)) -> Client:
    if payload.external_crm_id:
        existing = db.scalar(
            select(Client).where(Client.external_crm_id == payload.external_crm_id)
        )
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Client with external_crm_id '{payload.external_crm_id}' already exists.",
            )
    client = Client(**payload.model_dump())
    db.add(client)
    db.commit()
    db.refresh(client)
    return client


@router.get("/metrics/summary", response_model=AgencyMetricsSummary)
def get_agency_metrics_summary(
    reference_date: date | None = Query(
        default=None,
        description="Optional ISO date (YYYY-MM-DD) for point-in-time burn rate and risk evaluation.",
    ),
    db: Session = Depends(get_db),
) -> AgencyMetricsSummary:
    return calculate_agency_summary(db, reference_date=reference_date)


@router.get("/metrics/clients/{client_id}", response_model=ClientMetrics)
def get_client_metrics(
    client_id: int,
    reference_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> ClientMetrics:
    client = db.get(Client, client_id)
    if not client:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found.")
    return calculate_client_metrics(db, client, reference_date=reference_date)
