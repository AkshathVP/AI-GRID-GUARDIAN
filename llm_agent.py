import os
import json
import uuid
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
client = Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY and "your_groq" not in GROQ_API_KEY else None

FIELD_TEAMS = {
    "T1->T2": "Unit-A (North Substation Crew)",
    "T1->T3": "Unit-B (East Feeder Crew)",
    "T2->T4": "Unit-C (West Distribution Crew)",
    "T2->T5": "Unit-D (Industrial Zone Crew)",
    "T3->T6": "Unit-E (South Residential Crew)",
}


def determine_severity(loss_pct: float, temperature: float) -> str:
    if loss_pct >= 15.0 or temperature >= 75.0:
        return "CRITICAL"
    if loss_pct >= 10.0 or temperature >= 65.0:
        return "HIGH"
    if loss_pct >= 5.0 or temperature >= 55.0:
        return "MEDIUM"
    return "LOW"


def generate_dispatch_ticket(anomaly: dict) -> dict:
    """
    Converts a raw NetworkX graph anomaly into an actionable field dispatch ticket
    using Groq (Llama 3.3). Falls back gracefully to a rule-based template if no API key is set.
    """
    edge_id = anomaly["edge_id"]
    loss_kw = anomaly["loss_kw"]
    loss_pct = anomaly["loss_pct"]
    anomaly_type = anomaly.get("anomaly_type") or "excess_loss"
    temperature = anomaly.get("temperature", 40.0)
    voltage = anomaly.get("voltage", 230.0)
    current = anomaly.get("current", 15.0)

    severity = determine_severity(loss_pct, temperature)
    assigned_team = FIELD_TEAMS.get(edge_id, "Rapid Response Unit-1")
    ticket_code = f"GG-{uuid.uuid4().hex[:6].upper()}"

    instructions = (
        f"Inspect transmission segment {edge_id} immediately for suspected {anomaly_type}. "
        f"Measured loss is {loss_kw} kW ({loss_pct}%), with node temperature at {temperature}°C "
        f"({voltage}V, {current}A). Verify meter seals, check for unauthorized tapping or thermal hotspots, "
        f"and log resolution status in the command portal."
    )

    if client:
        prompt = (
            "You are a Smart Grid Command & Control AI Assistant. "
            "Convert the following technical anomaly into a concise, actionable 2-sentence "
            "field technician dispatch instruction. Do not use markdown or bullet points.\n\n"
            f"Anomaly JSON:\n{json.dumps(anomaly, indent=2)}"
        )
        try:
            completion = client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.2,
                max_tokens=150,
            )
            llm_text = completion.choices[0].message.content.strip()
            if llm_text:
                instructions = llm_text
        except Exception as e:
            print(f"[LLM Fallback] Groq API call failed: {e}")

    return {
        "ticket_code": ticket_code,
        "edge_id": edge_id,
        "loss_kw": loss_kw,
        "loss_pct": loss_pct,
        "severity": severity,
        "assigned_team": assigned_team,
        "instructions": instructions,
        "status": "OPEN",
    }
