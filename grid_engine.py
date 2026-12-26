import os
import networkx as nx
from dotenv import load_dotenv

load_dotenv()

LOSS_THRESHOLD_PCT = float(os.getenv("LOSS_THRESHOLD_PCT", "2.0"))

# Physical topology of our smart grid: (upstream_node, downstream_node)
GRID_EDGES = [
    ("T1", "T2"),
    ("T1", "T3"),
    ("T2", "T4"),
    ("T2", "T5"),
    ("T3", "T6"),
]


def build_grid_graph(latest_readings: dict) -> nx.DiGraph:
    """Builds a NetworkX directed graph representing transformers (nodes) and lines (edges)."""
    G = nx.DiGraph()

    for node_id in ["T1", "T2", "T3", "T4", "T5", "T6"]:
        reading = latest_readings.get(node_id, {})
        G.add_node(
            node_id,
            voltage=reading.get("voltage", 230.0),
            current=reading.get("current", 15.0),
            power_in=reading.get("power_in", 3.45),
            power_out=reading.get("power_out", 3.42),
            temperature=reading.get("temperature", 40.0),
            is_anomaly=reading.get("is_anomaly", False),
            anomaly_type=reading.get("anomaly_type"),
        )

    for u, v in GRID_EDGES:
        u_data = G.nodes[u]
        v_data = G.nodes[v]

        power_sent = u_data["power_out"]
        power_received = v_data["power_in"]
        # Calculate mass-balance loss across this specific edge
        loss_kw = round(max(0.0, v_data["power_in"] - v_data["power_out"]), 3)
        loss_pct = (
            round((loss_kw / power_received) * 100.0, 2)
            if power_received > 0
            else 0.0
        )

        is_faulty = loss_pct > LOSS_THRESHOLD_PCT or v_data["is_anomaly"]

        G.add_edge(
            u,
            v,
            edge_id=f"{u}->{v}",
            power_sent=power_sent,
            power_received=power_received,
            loss_kw=loss_kw,
            loss_pct=loss_pct,
            is_faulty=is_faulty,
            anomaly_type=v_data.get("anomaly_type") or ("excess_loss" if is_faulty else None),
        )

    return G


def detect_anomalies(latest_readings: dict) -> list[dict]:
    """Checks mass balance across all edges and returns a list of faulty edge payloads."""
    G = build_grid_graph(latest_readings)
    anomalies = []

    for u, v, data in G.edges(data=True):
        if data["is_faulty"]:
            anomalies.append(
                {
                    "edge_id": data["edge_id"],
                    "from_node": u,
                    "to_node": v,
                    "loss_kw": data["loss_kw"],
                    "loss_pct": data["loss_pct"],
                    "anomaly_type": data["anomaly_type"],
                    "temperature": G.nodes[v]["temperature"],
                    "voltage": G.nodes[v]["voltage"],
                    "current": G.nodes[v]["current"],
                }
            )

    return anomalies


def serialize_graph(latest_readings: dict) -> dict:
    """Serializes the NetworkX graph into JSON for the FastAPI endpoint and Streamlit UI."""
    G = build_grid_graph(latest_readings)
    nodes = [{"id": n, **d} for n, d in G.nodes(data=True)]
    edges = [{"source": u, "target": v, **d} for u, v, d in G.edges(data=True)]
    return {"nodes": nodes, "edges": edges}
