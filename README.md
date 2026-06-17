# EnergiQ: IoT Energy Monitoring + Optimization Platform

A complete, dependency-free MVP for collecting, visualizing, and optimizing
energy usage from connected devices.

## Features

- Live operations dashboard with energy, demand, cost, and carbon KPIs
- Responsive 6-hour, 24-hour, 3-day, and 7-day consumption chart
- Device registry and latest electrical/thermal measurements
- Simulated ON/OFF device control from the dashboard
- REST endpoint for real IoT telemetry ingestion
- Automatic high-load, temperature, and power-factor alerts
- Alert resolution workflow
- Rule-based energy optimization recommendations and savings estimates
- SQLite persistence and automatic demo-data simulation
- Docker support and unit tests

## Run locally

Python 3.10 or newer is required. No package installation is needed.

### Direct start

```powershell
python run.py
```

Open [http://localhost:8080](http://localhost:8080).

On first startup the app creates `data/energy.db`, adds six demo devices, and
generates 24 hours of historical data. New live readings arrive every five
seconds.

## Run with Docker

```bash
docker compose up --build
```

Then open [http://localhost:8080](http://localhost:8080).

## Run tests

```powershell
python -m unittest discover -s tests -v
```

## Send real IoT telemetry

Post JSON to `/api/devices/{device_id}/readings`:

```bash
curl -X POST http://localhost:8080/api/devices/1/readings \
  -H "Content-Type: application/json" \
  -d '{
    "power_kw": 18.7,
    "voltage": 231.4,
    "current_amp": 85.9,
    "power_factor": 0.94,
    "energy_kwh": 0.026,
    "temperature_c": 29.8
  }'
```

For a production deployment, put the app behind TLS, add authentication,
replace the simulator with an MQTT bridge, and configure organization-specific
tariffs and carbon factors.

## API

| Method | Endpoint                     | Purpose                     |
| ------ | ---------------------------- | --------------------------- |
| `GET`  | `/api/health`                | Health check                |
| `GET`  | `/api/summary?hours=24`      | Aggregated KPIs             |
| `GET`  | `/api/devices`               | Devices and latest readings |
| `POST` | `/api/devices`               | Register a device           |
| `POST` | `/api/devices/{id}/control`  | Simulate an ON/OFF command  |
| `GET`  | `/api/readings?hours=24`     | Historical readings         |
| `POST` | `/api/devices/{id}/readings` | Ingest telemetry            |
| `GET`  | `/api/alerts`                | List alerts                 |
| `POST` | `/api/alerts/{id}/resolve`   | Resolve an alert            |
| `GET`  | `/api/recommendations`       | Optimization actions        |

## Project structure

```text
app/
  database.py    SQLite schema and connection management
  optimizer.py   Recommendation engine
  service.py     Domain and data-access services
  simulator.py   Historical and live demo telemetry
  server.py      HTTP server, REST routes, and static hosting
data/
  energy.db
static/
  index.html     Dashboard markup
  styles.css     Responsive visual system
  app.js         API client, views, chart, and interactions
tests/
  test_platform.py
run.py
Dockerfile
docker-compose.yml
```
