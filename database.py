import os
from datetime import datetime
from dotenv import load_dotenv
from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Float,
    Boolean,
    DateTime,
    Text,
)
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://griduser:gridpass@db:5432/gridguard"
)

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class TelemetryLog(Base):
    """Stores filtered ('Frugal Edge') telemetry snapshots from transformer nodes."""
    __tablename__ = "telemetry_logs"

    id = Column(Integer, primary_key=True, index=True)
    node_id = Column(String(32), index=True, nullable=False)
    voltage = Column(Float, nullable=False)
    current = Column(Float, nullable=False)
    power_in = Column(Float, nullable=False)
    power_out = Column(Float, nullable=False)
    temperature = Column(Float, nullable=False)
    is_anomaly = Column(Boolean, default=False)
    anomaly_type = Column(String(64), nullable=True)  # e.g., theft, overload, leakage
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)


class IncidentTicket(Base):
    """Stores LLM-generated dispatch tickets for detected edge-level power losses."""
    __tablename__ = "incident_tickets"

    id = Column(Integer, primary_key=True, index=True)
    ticket_code = Column(String(32), unique=True, index=True, nullable=False)
    edge_id = Column(String(64), index=True, nullable=False)  # e.g., "T1->T2"
    loss_kw = Column(Float, nullable=False)
    loss_pct = Column(Float, nullable=False)
    severity = Column(String(16), nullable=False)  # LOW, MEDIUM, HIGH, CRITICAL
    assigned_team = Column(String(64), nullable=False)
    instructions = Column(Text, nullable=False)
    status = Column(String(24), default="OPEN")  # OPEN, IN_PROGRESS, RESOLVED
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


def init_db():
    """Creates database tables if they do not exist."""
    Base.metadata.create_all(bind=engine)


def get_db():
    """FastAPI dependency that yields a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
