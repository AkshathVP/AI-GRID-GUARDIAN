import os
import time
import requests
import streamlit as st
import plotly.graph_objects as go

API_URL = os.getenv("API_URL", "http://backend:8000")

st.set_page_config(
    page_title="GridGuard AI — Smart Grid Command",
    page_icon="⚡",
    layout="wide",
)

st.title("⚡ GridGuard AI: Smart Grid Command & Control")
st.caption("Real-time NetworkX mass-balance loss detection, Frugal Edge telemetry, and automated LLM dispatch.")

# Fixed hierarchical coordinates for the 6 transformer nodes
NODE_POSITIONS = {
    "T1": (0.5, 1.0),
    "T2": (0.25, 0.55),
    "T3": (0.75, 0.55),
    "T4": (0.1, 0.1),
    "T5": (0.4, 0.1),
    "T6": (0.75, 0.1),
}


def fetch_json(endpoint: str):
    try:
        resp = requests.get(f"{API_URL}{endpoint}", timeout=3)
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        return None
    return None


def build_plotly_graph(graph_data: dict) -> go.Figure:
    fig = go.Figure()

    # Draw transmission line edges
    for edge in graph_data.get("edges", []):
        u = edge["source"]
        v = edge["target"]
        x0, y0 = NODE_POSITIONS.get(u, (0, 0))
        x1, y1 = NODE_POSITIONS.get(v, (0, 0))
        is_faulty = edge.get("is_faulty", False)
        color = "#ef4444" if is_faulty else "#22c55e"
        width = 4 if is_faulty else 2

        fig.add_trace(
            go.Scatter(
                x=[x0, x1, None],
                y=[y0, y1, None],
                mode="lines",
                line=dict(color=color, width=width),
                hoverinfo="text",
                text=(
                    f"Edge {edge['edge_id']}<br>"
                    f"Loss: {edge['loss_kw']} kW ({edge['loss_pct']}%)<br>"
                    f"Status: {'FAULTY' if is_faulty else 'NORMAL'}"
                ),
                showlegend=False,
            )
        )

        # Edge loss label at midpoint
        mid_x, mid_y = (x0 + x1) / 2, (y0 + y1) / 2
        fig.add_trace(
            go.Scatter(
                x=[mid_x],
                y=[mid_y],
                mode="text",
                text=[f"{edge['loss_pct']}%"],
                textfont=dict(color=color, size=11),
                hoverinfo="skip",
                showlegend=False,
            )
        )

    # Draw transformer nodes
    node_x, node_y, node_color, node_text, node_labels = [], [], [], [], []
    for node in graph_data.get("nodes", []):
        nid = node["id"]
        x, y = NODE_POSITIONS.get(nid, (0, 0))
        node_x.append(x)
        node_y.append(y)
        is_anom = node.get("is_anomaly", False)
        node_color.append("#ef4444" if is_anom else "#3b82f6")
        node_labels.append(nid)
        node_text.append(
            f"<b>Node {nid}</b><br>"
            f"Voltage: {node['voltage']} V<br>"
            f"Current: {node['current']} A<br>"
            f"Power In: {node['power_in']} kW<br>"
            f"Power Out: {node['power_out']} kW<br>"
            f"Temp: {node['temperature']} °C<br>"
            f"Anomaly: {node.get('anomaly_type') or 'None'}"
        )

    fig.add_trace(
        go.Scatter(
            x=node_x,
            y=node_y,
            mode="markers+text",
            text=node_labels,
            textposition="middle center",
            textfont=dict(color="white", size=13),
            hoverinfo="text",
            hovertext=node_text,
            marker=dict(size=46, color=node_color, line=dict(color="#111827", width=2)),
            showlegend=False,
        )
    )

    fig.update_layout(
        height=460,
        margin=dict(l=10, r=10, t=10, b=10),
        xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    return fig


stats = fetch_json("/stats") or {}
graph_data = fetch_json("/graph") or {"nodes": [], "edges": []}
tickets = fetch_json("/tickets?limit=15") or []

# Top KPI row
col1, col2, col3, col4 = st.columns(4)
col1.metric("Active Nodes", stats.get("active_nodes", 0))
col2.metric("Total Readings", stats.get("total_readings", 0))
col3.metric("Sent to DB (Filtered)", stats.get("sent_to_db", 0))
col4.metric("Traffic Reduction", f"{stats.get('traffic_reduction_pct', 0.0)}%")

st.divider()

# Main 2-column layout: Live Network Graph + Scrolling Dispatch Tickets
left_col, right_col = st.columns([1.2, 1.0])

with left_col:
    st.subheader("Live Grid Topology (NetworkX)")
    if graph_data.get("nodes"):
        st.plotly_chart(build_plotly_graph(graph_data), use_container_width=True)
    else:
        st.info("Waiting for backend telemetry...")

with right_col:
    st.subheader("Automated LLM Dispatch Tickets")
    if not tickets:
        st.success("No active anomalies. All transmission lines operating within <2% loss.")
    else:
        for t in tickets:
            badge = "🔴" if t["severity"] in ("CRITICAL", "HIGH") else "🟠"
            status_tag = "✅ RESOLVED" if t["status"] == "RESOLVED" else "⏳ OPEN"
            with st.expander(
                f"{badge} [{t['ticket_code']}] {t['edge_id']} — {t['loss_pct']}% loss ({status_tag})",
                expanded=(t["status"] == "OPEN"),
            ):
                st.markdown(f"**Assigned Crew:** {t['assigned_team']}")
                st.markdown(f"**Severity:** `{t['severity']}` | **Loss:** `{t['loss_kw']} kW`")
                st.write(t["instructions"])
                if t["status"] != "RESOLVED":
                    if st.button("Mark Resolved", key=f"res_{t['ticket_code']}"):
                        requests.patch(f"{API_URL}/tickets/{t['ticket_code']}/resolve", timeout=3)
                        st.rerun()

# Auto-refresh every 2 seconds for live monitoring
time.sleep(2)
st.rerun()
