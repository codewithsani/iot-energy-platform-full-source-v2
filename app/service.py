from datetime import datetime, timedelta, timezone

from .database import connection, utc_now
from .optimizer import build_recommendations


def rows_to_dicts(rows):
    return [dict(row) for row in rows]


def list_devices():
    with connection() as conn:
        rows = conn.execute(
            """
            SELECT d.*,
                   r.power_kw, r.voltage, r.current_amp, r.power_factor,
                   r.energy_kwh, r.temperature_c, r.recorded_at AS last_seen
            FROM devices d
            LEFT JOIN readings r ON r.id = (
                SELECT id FROM readings
                WHERE device_id = d.id ORDER BY recorded_at DESC LIMIT 1
            )
            ORDER BY d.id
            """
        ).fetchall()
    return rows_to_dicts(rows)


def create_device(payload):
    required = ("name", "location", "device_type", "rated_power")
    missing = [key for key in required if payload.get(key) in (None, "")]
    if missing:
        raise ValueError(f"Missing required fields: {', '.join(missing)}")
    rated_power = float(payload["rated_power"])
    if rated_power <= 0:
        raise ValueError("rated_power must be greater than zero")
    with connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO devices(name, location, device_type, rated_power, status, created_at)
            VALUES (?, ?, ?, ?, 'online', ?)
            """,
            (
                str(payload["name"]).strip(),
                str(payload["location"]).strip(),
                str(payload["device_type"]).strip(),
                rated_power,
                utc_now(),
            ),
        )
        row = conn.execute("SELECT * FROM devices WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return dict(row)


def control_device(device_id, action):
    action = str(action).lower().strip()
    if action not in ("on", "off"):
        raise ValueError("action must be 'on' or 'off'")
    status = "online" if action == "on" else "off"
    with connection() as conn:
        cursor = conn.execute(
            "UPDATE devices SET status = ? WHERE id = ?",
            (status, device_id),
        )
        if not cursor.rowcount:
            raise LookupError("Device not found")
        row = conn.execute("SELECT * FROM devices WHERE id = ?", (device_id,)).fetchone()
    return {
        "device": dict(row),
        "command": action,
        "message": f"Simulated device switched {action.upper()}",
    }


def add_reading(device_id, payload):
    fields = (
        "power_kw",
        "voltage",
        "current_amp",
        "power_factor",
        "energy_kwh",
        "temperature_c",
    )
    missing = [key for key in fields if payload.get(key) is None]
    if missing:
        raise ValueError(f"Missing reading fields: {', '.join(missing)}")
    values = {key: float(payload[key]) for key in fields}
    if values["power_kw"] < 0 or values["energy_kwh"] < 0:
        raise ValueError("Energy values cannot be negative")
    if not 0 <= values["power_factor"] <= 1:
        raise ValueError("power_factor must be between 0 and 1")

    timestamp = payload.get("recorded_at") or utc_now()
    with connection() as conn:
        device = conn.execute("SELECT * FROM devices WHERE id = ?", (device_id,)).fetchone()
        if not device:
            raise LookupError("Device not found")
        cursor = conn.execute(
            """
            INSERT INTO readings(
                device_id, power_kw, voltage, current_amp, power_factor,
                energy_kwh, temperature_c, recorded_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                device_id,
                values["power_kw"],
                values["voltage"],
                values["current_amp"],
                values["power_factor"],
                values["energy_kwh"],
                values["temperature_c"],
                timestamp,
            ),
        )
        conn.execute("UPDATE devices SET status = 'online' WHERE id = ?", (device_id,))
        _evaluate_alerts(conn, device, values)
        row = conn.execute("SELECT * FROM readings WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return dict(row)


def _evaluate_alerts(conn, device, values):
    rules = []
    utilization = values["power_kw"] / max(device["rated_power"], 0.1)
    if utilization > 0.95:
        rules.append(("critical", f"Power usage at {utilization:.0%} of rated capacity"))
    elif utilization > 0.82:
        rules.append(("warning", f"High power usage at {utilization:.0%} of rated capacity"))
    if values["temperature_c"] > 42:
        rules.append(("critical", f"High temperature: {values['temperature_c']:.1f} C"))
    if values["power_factor"] < 0.82:
        rules.append(("warning", f"Low power factor: {values['power_factor']:.2f}"))

    for severity, message in rules:
        duplicate = conn.execute(
            """
            SELECT id FROM alerts
            WHERE device_id = ? AND message LIKE ? AND status = 'open'
            """,
            (device["id"], f"{message.split(':')[0]}%"),
        ).fetchone()
        if not duplicate:
            conn.execute(
                """
                INSERT INTO alerts(device_id, severity, message, status, created_at)
                VALUES (?, ?, ?, 'open', ?)
                """,
                (device["id"], severity, message, utc_now()),
            )


def get_history(hours=24, device_id=None):
    hours = max(1, min(int(hours), 168))
    since = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat(timespec="seconds")
    query = """
        SELECT r.*, d.name AS device_name
        FROM readings r JOIN devices d ON d.id = r.device_id
        WHERE r.recorded_at >= ?
    """
    params = [since]
    if device_id:
        query += " AND r.device_id = ?"
        params.append(int(device_id))
    query += " ORDER BY r.recorded_at"
    with connection() as conn:
        rows = conn.execute(query, params).fetchall()
    return rows_to_dicts(rows)


def get_summary(hours=24):
    readings = get_history(hours)
    devices = list_devices()
    latest = [device for device in devices if device.get("power_kw") is not None]
    current_power = sum(device["power_kw"] for device in latest)
    total_energy = sum(item["energy_kwh"] for item in readings)
    average_pf = (
        sum(device["power_factor"] for device in latest) / len(latest) if latest else 0
    )
    estimated_cost = total_energy * 0.18
    carbon_kg = total_energy * 0.386
    with connection() as conn:
        open_alerts = conn.execute(
            "SELECT COUNT(*) FROM alerts WHERE status = 'open'"
        ).fetchone()[0]
    return {
        "current_power_kw": round(current_power, 2),
        "energy_kwh": round(total_energy, 2),
        "estimated_cost": round(estimated_cost, 2),
        "carbon_kg": round(carbon_kg, 2),
        "average_power_factor": round(average_pf, 3),
        "online_devices": sum(device["status"] == "online" for device in devices),
        "total_devices": len(devices),
        "open_alerts": open_alerts,
        "period_hours": int(hours),
    }


def list_alerts():
    with connection() as conn:
        rows = conn.execute(
            """
            SELECT a.*, d.name AS device_name
            FROM alerts a JOIN devices d ON d.id = a.device_id
            ORDER BY a.status = 'open' DESC, a.created_at DESC LIMIT 100
            """
        ).fetchall()
    return rows_to_dicts(rows)


def resolve_alert(alert_id):
    with connection() as conn:
        cursor = conn.execute(
            """
            UPDATE alerts SET status = 'resolved', resolved_at = ?
            WHERE id = ? AND status = 'open'
            """,
            (utc_now(), alert_id),
        )
        if not cursor.rowcount:
            raise LookupError("Open alert not found")
        row = conn.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone()
    return dict(row)


def get_recommendations():
    devices = list_devices()
    readings = get_history(24)
    return build_recommendations(devices, readings)
