import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import database
from app.optimizer import build_recommendations


class PlatformTestCase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_patch = patch.object(
            database, "DB_PATH", Path(self.temp_dir.name) / "test.db"
        )
        self.db_patch.start()
        database.init_db()
        database.seed_devices()

        from app import service

        self.service = service
        self.service.connection = database.connection

    def tearDown(self):
        self.db_patch.stop()
        self.temp_dir.cleanup()

    def test_seed_and_create_device(self):
        self.assertEqual(len(self.service.list_devices()), 6)
        created = self.service.create_device(
            {
                "name": "Test Meter",
                "location": "Lab",
                "device_type": "Other",
                "rated_power": 10,
            }
        )
        self.assertEqual(created["name"], "Test Meter")
        self.assertEqual(len(self.service.list_devices()), 7)

    def test_reading_creates_high_load_alert(self):
        reading = self.service.add_reading(
            1,
            {
                "power_kw": 41,
                "voltage": 230,
                "current_amp": 190,
                "power_factor": 0.94,
                "energy_kwh": 10.25,
                "temperature_c": 31,
            },
        )
        self.assertEqual(reading["device_id"], 1)
        alerts = self.service.list_alerts()
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["severity"], "critical")

    def test_summary_aggregates_readings(self):
        self.service.add_reading(
            1,
            {
                "power_kw": 20,
                "voltage": 230,
                "current_amp": 92,
                "power_factor": 0.95,
                "energy_kwh": 5,
                "temperature_c": 28,
            },
        )
        summary = self.service.get_summary(24)
        self.assertEqual(summary["energy_kwh"], 5)
        self.assertEqual(summary["estimated_cost"], 0.9)
        self.assertEqual(summary["current_power_kw"], 20)

    def test_simulated_device_control(self):
        result = self.service.control_device(1, "off")
        self.assertEqual(result["device"]["status"], "off")
        result = self.service.control_device(1, "on")
        self.assertEqual(result["device"]["status"], "online")

    def test_optimizer_flags_high_utilization(self):
        devices = [{"id": 1, "name": "Motor", "rated_power": 10}]
        readings = [
            {
                "device_id": 1,
                "power_kw": 9,
                "power_factor": 0.95,
                "temperature_c": 30,
            }
        ]
        recommendations = build_recommendations(devices, readings)
        self.assertEqual(recommendations[0]["priority"], "high")
        self.assertIn("peak load", recommendations[0]["title"].lower())


if __name__ == "__main__":
    unittest.main()
