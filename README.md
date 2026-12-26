# GridGuard AI: Smart Grid Command & Control Ecosystem

A graph-based smart grid monitoring and automated dispatch system designed to reduce transmission losses to **<2% by 2030**.

## Key Features
- **Virtual Sensor Fleet (`asyncio`)**: Simulates distributed transformers with configurable anomaly injection (theft, overload, leakage).
- **Frugal Edge Filtering**: Drops redundant telemetry locally and only writes to PostgreSQL on significant deltas or threshold breaches (50–90% traffic reduction).
- **NetworkX Mass-Balance Engine**: Models transformers as nodes and transmission lines as edges to pinpoint the exact failing edge.
- **LLM Action-Item Extractor (Groq)**: Converts raw graph anomalies into plain-English field technician dispatch tickets stored in PostgreSQL.
- **Live Streamlit Dashboard**: Real-time network visualization with red anomaly highlighting and scrolling incident tickets.
- **Dockerized Stack**: Single-command deployment via `docker compose up --build`.

## Tech Stack
- **Backend**: Python, FastAPI, SQLAlchemy
- **Database**: PostgreSQL
- **Graph Engine**: NetworkX
- **AI Layer**: Groq API (Llama 3.3)
- **Frontend**: Streamlit, Plotly
- **DevOps**: Docker & Docker Compose

