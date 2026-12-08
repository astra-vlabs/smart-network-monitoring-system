# Smart Network Monitoring System (SwatchMonitor)

AI-assisted network monitoring for small networks. Python collectors discover devices on the local
network and gather telemetry (ICMP/ARP discovery, latency, host metrics, SNMP, Syslog, NetFlow v5). An
Isolation Forest model flags anomalous behaviour. A PHP dashboard (served by Apache/XAMPP) presents
devices, metrics, alerts, logs, reports and topology from a shared MySQL database.

## Key features

- **Device discovery and verification**: ICMP/ARP subnet scanning (`robust_discovery.py`,
  `network_discovery.py`, `smart_discovery.py`) adds candidate devices, and `device_verifier.py`
  confirms them.
- **Telemetry**: latency/packet loss (`latency_monitor.py`), local host CPU/RAM/bandwidth/uptime
  (`local_metrics.py`), SNMP v2c polling (`snmp_poller.py`), a Syslog receiver with event
  classification (`syslog_server.py`), and a NetFlow v5 collector (`netflow_collector.py`).
- **Alert engine** (`alert_engine.py`) that raises evidence-based alerts with severities and an
  acknowledge/resolve workflow in the dashboard.
- **AI anomaly detection**: an Isolation Forest is trained on combined SNMP, NetFlow and Syslog features
  (`ai/train_model.py`) and scored continuously (`ai/run_inference.py`).
- **Optional modules**, each runnable on its own: predictive analytics (`ai/predictor.py`), performance
  optimisation recommendations (`ai/optimizer.py`), auto-remediation (`automation/remediation.py`, with a
  dry-run mode), e-mail/webhook/SMS notifications (`notifications/notifier.py`), and report generation in
  JSON/CSV/HTML (`reporting/report_generator.py`).
- **Dashboard** (PHP, role-based admin/operator/viewer): Overview, Devices, Device detail, Alerts, Syslog,
  Reports and Topology pages.

## Technology stack

- **Backend**: Python 3.8+, mysql-connector-python, pysnmp, scikit-learn, pandas, numpy, joblib, schedule,
  psutil, requests, python-dotenv
- **Database**: MySQL 8 (XAMPP MariaDB/MySQL works)
- **Dashboard**: PHP 8 on Apache, Chart.js
- **Launcher**: Windows batch scripts (`run.cmd`, `stop.cmd`)

## Project structure

```
smart-network-monitoring-system/
├── backend/
│   ├── collectors/        discovery, verification, latency, local metrics, SNMP, Syslog, NetFlow, alert engine
│   ├── ai/                feature_builder, train_model, run_inference, predictor, optimizer, models/
│   ├── automation/        remediation engine
│   ├── notifications/     notifier (SMTP, webhook, Twilio SMS)
│   ├── reporting/         report generator
│   ├── db/                database.py helper, schema.sql, migrate_devices.sql
│   ├── config.example.env template for backend/.env
│   └── requirements.txt
├── dashboard/
│   ├── includes/          config.php (DB settings), auth.php, db.php, layout.php
│   └── public/            index, login, overview, devices, device, alerts, syslog, reports, topology + assets/
├── network_monitor.sql    phpMyAdmin export of the database (schema + data)
├── run.cmd / stop.cmd     Windows launcher (first-run setup, starts/stops all collectors, menu)
└── .setup_complete        marker written by run.cmd after first-run setup
```

## Installation

1. **MySQL**: start MySQL (for example from the XAMPP control panel) and create the schema:

   ```bash
   mysql -u root -p < backend/db/schema.sql
   ```

   The schema creates the `network_monitor` database and a default dashboard user `admin` / `admin123`.
   **Change this password after the first login.**

2. **Backend**:

   ```bash
   cd backend
   pip install -r requirements.txt
   cp config.example.env .env      # then edit the values
   ```

3. **Dashboard**: copy (or symlink) this project into Apache's document root (for example
   `C:\xampp\htdocs\`) and set the database credentials in `dashboard/includes/config.php`. The dashboard
   is then at `http://localhost/<folder-name>/dashboard/public/`.

## Configuration (`backend/.env`)

| Group | Variables |
|---|---|
| Database | `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` |
| SNMP | `SNMP_POLL_INTERVAL`, `SNMP_TIMEOUT`, `SNMP_RETRIES` |
| Syslog / NetFlow | `SYSLOG_HOST`, `SYSLOG_PORT` (5140 avoids needing admin rights), `NETFLOW_HOST`, `NETFLOW_PORT` (2055) |
| AI | `ANOMALY_THRESHOLD`, `MODEL_PATH`, `TRAINING_WINDOW_MINUTES`, `FORECAST_HOURS` |
| Notifications | `SMTP_*`, `ALERT_EMAIL_TO`, `ALERT_WEBHOOK_URL`, `ALERT_WEBHOOK_TYPE`, `TWILIO_*`, `ALERT_SMS_TO`, `NOTIFY_*_SEVERITY`, `NOTIFY_INTERVAL` |
| Remediation | `REMEDIATION_ENABLED`, `REMEDIATION_DRY_RUN`, `REMEDIATION_INTERVAL` |
| Optimisation | `OPT_CPU_*`, `OPT_RAM_*`, `OPT_ERROR_RATE_*`, `OPT_UTIL_*` |

`backend/.env` holds credentials and must not be committed.

## Running

### Windows launcher

```bat
run.cmd
```

On first run it installs dependencies, initialises the database, and writes `.setup_complete`. It then
runs a discovery pass, starts each collector in its own minimised window, opens the dashboard, and shows a
menu (open dashboard, run discovery, verify devices, train model, status, restart, stop, exit). `stop.cmd`
stops all services.

Launcher settings to check on a new machine:

- `DASHBOARD_URL` must match the folder name under the web root (it currently points to
  `/Smart%20Network%20Monitoring%20System/dashboard/public/`).
- The first-run schema import calls `C:\xamppz\mysql\bin\mysql.exe`. Change it to your MySQL path (for
  example `C:\xampp\mysql\bin\mysql.exe`).
- The AI inference service is only auto-started if `backend\ai\models\isolation_forest.pkl` exists, but
  `train_model.py` saves `model_<timestamp>.joblib`. Start `run_inference.py` manually, or adjust that
  check.

### Manual start

Run from `backend/collectors/`:

```bash
python robust_discovery.py --loop 60
python device_verifier.py --loop
python local_metrics.py --interval 60
python latency_monitor.py --interval 60
python alert_engine.py --loop 60
python snmp_poller.py
python syslog_server.py
python netflow_collector.py
```

Then the AI, from `backend/ai/`:

```bash
python train_model.py [hours] [contamination]     # defaults: 1 hour, 0.1 (prompts if omitted)
python run_inference.py                           # continuous; add --once for a single pass
```

Reports, from `backend/reporting/`:

```bash
python report_generator.py --type summary --days 7 --format html
```

## Network device configuration

- **SNMP**: enable SNMP v2c with a community string matching the backend configuration.
- **Syslog**: send to `<server-ip>:5140/udp` (or your `SYSLOG_PORT`).
- **NetFlow**: export v5 to `<server-ip>:2055/udp` (or your `NETFLOW_PORT`).
