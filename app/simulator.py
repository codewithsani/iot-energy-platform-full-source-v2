import math
import random
import threading
import time
from datetime import datetime, timedelta, timezone

from .database import connection
from .service import add_reading


class EnergySimulator:
    def __init__(self, interval=5):
        self.interval = interval
        self._running = False
        self._thread = None
        self._energy_totals = {}

    def seed_history(self, hours=24, minutes=15):
        with connection() as conn:
            devices = [dict(row) for row in conn.execute("SELECT * FROM devices").fetchall()]
            existing = conn.execute("SELECT COUNT(*) FROM readings").fetchone()[0]
        if existing:
            return
        points = int(hours * 60 / minutes)
        start = datetime.now(timezone.utc) - timedelta(hours=hours)
        for index in range(points):
            timestamp = start + timedelta(minutes=index * minutes)
            for device in devices:
                reading = self._generate(device, timestamp, minutes * 60)
                add_reading(device["id"], reading)

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False

    def _loop(self):
        while self._running:
            with connection() as conn:
                devices = [
                    dict(row)
                    for row in conn.execute(
                        "SELECT * FROM devices WHERE status = 'online'"
                    ).fetchall()
                ]
            now = datetime.now(timezone.utc)
            for device in devices:
                try:
                    add_reading(device["id"], self._generate(device, now))
                except (ValueError, LookupError):
                    pass
            time.sleep(self.interval)

    def _generate(self, device, timestamp, duration_seconds=None):
        hour = timestamp.hour + timestamp.minute / 60
        business_load = 0.35 + 0.48 * max(0, math.sin((hour - 6) / 14 * math.pi))
        type_factor = {
            "HVAC": 1.1,
            "Industrial": 1.18,
            "Cooling": 0.75,
            "Lighting": 0.62 if 7 <= hour <= 20 else 0.15,
            "EV Charger": 0.85 if 8 <= hour <= 18 else 0.22,
            "Pump": 0.55,
        }.get(device["device_type"], 0.65)
        load = min(1.08, max(0.08, business_load * type_factor + random.uniform(-0.08, 0.08)))
        power = device["rated_power"] * load
        voltage = random.uniform(226, 238)
        pf = max(0.76, min(0.99, 0.96 - load * 0.07 + random.uniform(-0.025, 0.02)))
        current = power * 1000 / (voltage * pf)
        temperature = 23 + load * 18 + random.uniform(-1.5, 1.5)
        energy = power * ((duration_seconds or self.interval) / 3600)
        return {
            "power_kw": round(power, 3),
            "voltage": round(voltage, 2),
            "current_amp": round(current, 2),
            "power_factor": round(pf, 3),
            "energy_kwh": round(energy, 4),
            "temperature_c": round(temperature, 2),
            "recorded_at": timestamp.isoformat(timespec="seconds"),
        }
