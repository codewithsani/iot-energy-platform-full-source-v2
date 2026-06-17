import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "energy.db"


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS devices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                location TEXT NOT NULL,
                device_type TEXT NOT NULL,
                rated_power REAL NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'online',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id INTEGER NOT NULL,
                power_kw REAL NOT NULL,
                voltage REAL NOT NULL,
                current_amp REAL NOT NULL,
                power_factor REAL NOT NULL,
                energy_kwh REAL NOT NULL,
                temperature_c REAL NOT NULL,
                recorded_at TEXT NOT NULL,
                FOREIGN KEY(device_id) REFERENCES devices(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id INTEGER NOT NULL,
                severity TEXT NOT NULL,
                message TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'open',
                created_at TEXT NOT NULL,
                resolved_at TEXT,
                FOREIGN KEY(device_id) REFERENCES devices(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_readings_device_time
            ON readings(device_id, recorded_at);
            CREATE INDEX IF NOT EXISTS idx_alerts_status ON alerts(status);
            """
        )


def seed_devices():
    devices = [
        ("HVAC Unit A", "Main Building", "HVAC", 42.0),
        ("Production Line 1", "Factory Floor", "Industrial", 65.0),
        ("Server Room Cooling", "Data Center", "Cooling", 24.0),
        ("Office Lighting", "Main Building", "Lighting", 12.0),
        ("EV Charging Bank", "Parking Area", "EV Charger", 50.0),
        ("Water Pump", "Utilities Room", "Pump", 18.0),
    ]
    with connection() as conn:
        count = conn.execute("SELECT COUNT(*) FROM devices").fetchone()[0]
        if count:
            return
        conn.executemany(
            """
            INSERT INTO devices(name, location, device_type, rated_power, status, created_at)
            VALUES (?, ?, ?, ?, 'online', ?)
            """,
            [(*device, utc_now()) for device in devices],
        )

