import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import desc

from database import init_db, get_db, SessionLocal, TelemetryLog, IncidentTicket
from simulator import run_fleet, stats as sim_stats, NODES
from grid_engine import serialize_graph, detect_anomalies
from llm_agent import generate_dispatch_ticket

# In-memory cache of the latest reading per node for fast mass-balance checks
latest_readings: dict = {}
# Cooldown tracker so we don't spam duplicate tickets for the same edge
recent_ticket_edges: set = set()


async def handle_new_reading(reading: dict):
    """Callback triggered by the simulator whenever Frugal Edge allows a reading through."""
    node_id = reading["node_id"]
    latest_readings[node_id] = reading

    # Check mass balance across the NetworkX graph
    anomalies = detect_anomalies(latest_readings)
    if not anomalies:
        recent_ticket_edges.clear()
        return

    db = SessionLocal()
    try:
        for anomaly in anomalies:
            edge_id = anomaly["edge_id"]
            if edge_id in recent_ticket_edges:
                continue

            # Convert technical graph anomaly into a plain-English dispatch ticket
            ticket_data = generate_dispatch_ticket(anomaly)
            ticket = IncidentTicket(**ticket_data)
            db.add(ticket)
            db.commit()
            recent_ticket_edges.add(edge_id)

            # Clear the cooldown after 30 seconds so new incidents on this edge can be logged
            asyncio.create_task(_clear_edge_cooldown(edge_id, delay=30))
    except Exception as e:
        db.rollback()
        print(f"[Ticket Creation Error] {e}")
    finally:
        db.close()


async def _clear_edge_cooldown(edge_id: str, delay: int = 30):
    await asyncio.sleep(delay)
    recent_ticket_edges.discard(edge_id)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initializes PostgreSQL tables and starts the background virtual sensor fleet."""
    init_db()
    sim_task = asyncio.create_task(run_fleet(on_new_reading=handle_new_reading))
    yield
    sim_task.cancel()


app = FastAPI(
    title="GridGuard AI — Smart Grid Command & Control API",
    description="Graph-based transmission loss detection and automated LLM dispatch system.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/")
def health_check():
    return {"status": "online", "service": "GridGuard AI Backend"}


@app.get("/graph")
def get_grid_graph():
    """Returns the serialized NetworkX graph with live node telemetry and edge loss status."""
    return serialize_graph(latest_readings)


@app.get("/stats")
def get_edge_stats():
    """Returns Frugal Edge telemetry reduction metrics."""
    total = sim_stats["total_readings"]
    filtered = sim_stats["filtered_out"]
    reduction_pct = round((filtered / total) * 100.0, 2) if total > 0 else 0.0
    return {
        "total_readings": total,
        "sent_to_db": sim_stats["sent_to_db"],
        "filtered_out": filtered,
        "traffic_reduction_pct": reduction_pct,
        "active_nodes": len(NODES),
    }


@app.get("/telemetry/recent")
def get_recent_telemetry(limit: int = 20, db: Session = Depends(get_db)):
    """Returns the most recent filtered telemetry records stored in PostgreSQL."""
    logs = (
        db.query(TelemetryLog)
        .order_by(desc(TelemetryLog.timestamp))
        .limit(limit)
        .all()
    )
    return [
        {
            "id": l.id,
            "node_id": l.node_id,
            "voltage": l.voltage,
            "current": l.current,
            "power_in": l.power_in,
            "power_out": l.power_out,
            "temperature": l.temperature,
            "is_anomaly": l.is_anomaly,
            "anomaly_type": l.anomaly_type,
            "timestamp": l.timestamp.isoformat(),
        }
        for l in logs
    ]


@app.get("/tickets")
def get_incident_tickets(limit: int = 20, db: Session = Depends(get_db)):
    """Returns the latest LLM-generated field technician dispatch tickets."""
    tickets = (
        db.query(IncidentTicket)
        .order_by(desc(IncidentTicket.created_at))
        .limit(limit)
        .all()
    )
    return [
        {
            "id": t.id,
            "ticket_code": t.ticket_code,
            "edge_id": t.edge_id,
            "loss_kw": t.loss_kw,
            "loss_pct": t.loss_pct,
            "severity": t.severity,
            "assigned_team": t.assigned_team,
            "instructions": t.instructions,
            "status": t.status,
            "created_at": t.created_at.isoformat(),
        }
        for t in tickets
    ]


@app.patch("/tickets/{ticket_code}/resolve")
def resolve_ticket(ticket_code: str, db: Session = Depends(get_db)):
    """Marks an incident ticket as RESOLVED."""
    ticket = (
        db.query(IncidentTicket)
        .filter(IncidentTicket.ticket_code == ticket_code)
        .first()
    )
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    ticket.status = "RESOLVED"
    db.commit()
    return {"message": f"Ticket {ticket_code} marked as RESOLVED."}
