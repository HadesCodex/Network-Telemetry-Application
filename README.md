# NetDevOps PRO — Spine-Leaf Fabric Automation & Telemetry Dashboard

A lightweight NetDevOps platform for deploying, monitoring, troubleshooting, and testing a virtual **5-node Spine-Leaf Clos fabric** using **Containerlab**, **FRRouting (`10.5.4`)**, **Flask**, and **SQLite**.

## Architecture

- **Virtual Fabric (`network/topology.clab.yml`)**: 2 Spines (`spine-1`, `spine-2`) and 3 Leaves (`leaf-1`, `leaf-2`, `leaf-3`) running `quay.io/frrouting/frr:10.5.4` across 6 point-to-point links.
- **Underlay Control Plane**: OSPFv2 (`ospfd` + `zebra`) in Area `0.0.0.0` with 2-way ECMP across both spines (`10.0.11.0/24`–`10.0.13.0/24` and `10.0.21.0/24`–`10.0.23.0/24`).
- **Telemetry & Diagnostics Backend (`backend/`)**:
  - `app.py`: Flask REST API (`7` endpoints) and web UI routes (`4` pages).
  - `monitor.py`: Queries FRRouting `vtysh ... json` over `docker exec` for OSPF neighbor states, interface link health, topology link status, passive interfaces, and hello-timer mismatches.
  - `cli_handler.py`: Modular `RouterCLI` dispatcher for interactive `vtysh`, `ping`, and `traceroute` execution.
  - `logger.py`: Persists ping probes, fault injections, and healing events in `fabric_events.db` (SQLite).
  - `inject_issues.py`: Chaos-testing CLI supporting 5 break/heal fault pairs (`ospf`, `intf`, `timers`, `passive`, `linux_intf`).
- **Web Dashboard (`frontend/`)**:
  - `/` — KPI summary cards, live Spine-Leaf SVG topology map, and per-router OSPF adjacency cards with optional 5-second auto-refresh.
  - `/troubleshoot` — Automated fault diagnostics with severity badges (`critical` / `warning`) and copyable CLI remediation blocks.
  - `/operations` — Cross-fabric ping probe runner and SQLite event audit history.
  - `/node/<node_name>` — Per-node interface table, OSPF neighbors, and interactive `vtysh` web console with quick-command presets.

## Prerequisites

- Linux / Ubuntu (or WSL2)
- [Docker Engine](https://docs.docker.com/engine/install/)
- [Containerlab](https://containerlab.dev/install/) (`v0.77.0+`)
- Python 3.10+

## Quick Start

1. **Create a Python virtual environment and install dependencies:**
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Deploy the 5-node fabric, configure OSPFv2, and start the Flask server:**
   ```bash
   chmod +x start_lab.sh
   ./start_lab.sh
   ```

3. **Open the dashboard in your browser:**
   ```text
   http://localhost:5000
   ```
   *(Wait ~40 seconds after deployment for FRRouting OSPF broadcast DR/BDR election to converge to 12/12 Full adjacencies.)*

## Fault Injection Examples

Run from the project root while the lab is active:

```bash
# Inject faults
PYTHONPATH=backend ./venv/bin/python backend/inject_issues.py break_timers spine-1 eth1
PYTHONPATH=backend ./venv/bin/python backend/inject_issues.py break_passive leaf-2 eth1
PYTHONPATH=backend ./venv/bin/python backend/inject_issues.py break_linux_intf leaf-3 eth2

# Heal faults
PYTHONPATH=backend ./venv/bin/python backend/inject_issues.py heal_timers spine-1 eth1
PYTHONPATH=backend ./venv/bin/python backend/inject_issues.py heal_passive leaf-2 eth1
PYTHONPATH=backend ./venv/bin/python backend/inject_issues.py heal_linux_intf leaf-3 eth2
```

## Project Structure

```text
NetDevOps - github version/
├── backend/
│   ├── app.py
│   ├── cli_handler.py
│   ├── inject_issues.py
│   ├── logger.py
│   └── monitor.py
├── frontend/
│   ├── static/
│   │   └── style.css
│   └── templates/
│       ├── index.html
│       ├── node_stats.html
│       ├── operations.html
│       └── troubleshoot.html
├── network/
│   ├── daemons
│   └── topology.clab.yml
├── .gitignore
├── requirements.txt
├── README.md
└── start_lab.sh
```
