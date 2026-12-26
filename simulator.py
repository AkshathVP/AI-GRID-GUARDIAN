import asyncio
import os
import random
from datetime import datetime
from dotenv import load_dotenv
from database import SessionLocal, TelemetryLog

load_dotenv()

SIMULATION_INTERVAL = float(os.getenv("SIMULATION_INTERVAL", "1.0"))
EDGE_DELTA_THRESHOLD = float(os.getenv("EDGE_DELTA_THRESHOLD", "0.5"))

# Define virtual transformer nodes in our smart grid
NODES = ["T1", "T2", "T3", "T4", "T5", "T6"]

# Keep track of each node's last transmitted reading for Frugal Edge filtering
last_sent = {}

# Stats to demonstrate telemetry traffic reduction
stats = {"total_readings": 0, "sent_to_db": 0, "filtered_out": 0}


def generate_reading(node_id: str) -> dict:
    """Simulates a single transformer node reading with occasional anomaly injection."""
    voltage = round(random.uniform(228.0, 232.0), 2)
    current = round(random.uniform(14.0, 18.0), 2)
    power_in = round((voltage * current) / 1000.0, 3)  # kW
    # Normal line loss ~0.5% to 1.5%
    power_out = round(power_in * random.uniform(0.985, 0.995), 3)
    temperature = round(random.uniform(38.0, 46.0), 1)
    is_anomaly = False
    anomaly_type = None

    # Inject a random anomaly ~12% of the time on downstream nodes
    if node_id in ["T2", "T3", "T4", "T5", "T6"] and random.random() < 0.12:
        is_anomaly = True
        anomaly_type = random.choice(["theft", "overload", "leakage"])
        if anomaly_type == "theft":
            # Significant unexplained power drop
            power_out = round(power_in * random.uniform(0.75, 0.88), 3)
        elif anomaly_type == "overload":
            current = round(random.uniform(28.0, 38.0), 2)
            power_in = round((voltage * current) / 1000.0, 3)
            power_out = round(power_in * random.uniform(0.88, 0.94), 3)
            temperature = round(random.uniform(68.0, 85.0), 1)
        elif anomaly_type == "leakage":
            power_out = round(power_in * random.uniform(0.85, 0.93), 3)
            temperature = round(random.uniform(52.0, 62.0), 1)

    return {
        "node_id": node_id,
        "voltage": voltage,
        "current": current,
        "power_in": power_in,
        "power_out": power_out,
        "temperature": temperature,
        "is_anomaly": is_anomaly,
        "anomaly_type": anomaly_type,
        "timestamp": datetime.utcnow(),
    }


def should_transmit(reading: dict) -> bool:
    """Frugal Edge Filtering: only send to DB on anomaly or meaningful delta."""
    node_id = reading["node_id"]
    if reading["is_anomaly"]:
        return True
    if node_id not in last_sent:
        return True

    prev = last_sent[node_id]
    voltage_delta = abs(reading["voltage"] - prev["voltage"])
    current_delta = abs(reading["current"] - prev["current"])
    temp_delta = abs(reading["temperature"] - prev["temperature"])

    return (
        voltage_delta >= EDGE_DELTA_THRESHOLD
        or current_delta >= EDGE_DELTA_THRESHOLD
        or temp_delta >= 2.0
    )


async def simulate_node(node_id: str, on_new_reading=None):
    """Continuously simulates telemetry for a single transformer node."""
    while True:
        reading = generate_reading(node_id)
        stats["total_readings"] += 1

        if should_transmit(reading):
            last_sent[node_id] = reading
            stats["sent_to_db"] += 1

            db = SessionLocal()
            try:
                log = TelemetryLog(**reading)
                db.add(log)
                db.commit()
            except Exception as e:
                db.rollback()
                print(f"[Simulator Error] {node_id}: {e}")
            finally:
                db.close()

            if on_new_reading:
                await on_new_reading(reading)
        else:
            stats["filtered_out"] += 1

        await asyncio.sleep(SIMULATION_INTERVAL)


async def run_fleet(on_new_reading=None):
    """Starts the virtual sensor fleet for all grid nodes concurrently."""
    tasks = [simulate_node(node_id, on_new_reading) for node_id in NODES]
    await asyncio.gather(*tasks)


if __name__ == "__main__":
    print("Starting Virtual Sensor Fleet with Frugal Edge Filtering...")
    asyncio.run(run_fleet())
