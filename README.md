# Smart Greenhouse — IoT System (simulated)

Integrative project for the course **Sensor Data Processing
(1322009-2025.3-A)** — Department of Computer Science, UFJF.

A **fully simulated** IoT system for environmental monitoring and irrigation
automation in a smart greenhouse. It covers the entire sensor-data lifecycle —
**acquisition, communication, pre-processing, storage, integration and
visualization** — with no physical hardware: the data emerges from a faithful
instrumentation simulation in which each sensor degrades a *true* physical state
with noise, bias, drift, quantization, gaps and faults, in a **reproducible** way
(fixed seed).

`Python ≥ 3.12` · `uv` (monorepo) · `MQTT` · `InfluxDB 2.x` · `FastAPI` ·
`Grafana` · `Docker Compose` · MIT License

> 🇧🇷 Versão em português: [`docs/README.pt-BR.md`](docs/README.pt-BR.md)
> · Full technical report (ABNT): [`docs/relatorio/…__Claudio-Ferreira-Carneiro.pdf`](docs/relatorio/1322009-2025.3-A-PROCESSAMENTO%20DE%20DADOS%20DE%20SENSORES__Claudio-Ferreira-Carneiro.pdf)
> · Scope & theme: [`docs/Tema_Escopo_Projeto_Integrador.docx`](docs/Tema_Escopo_Projeto_Integrador.docx)

---

## Architecture

The system is a **monorepo** managed with [uv](https://docs.astral.sh/uv/),
organized along the **edge → fog → cloud** layers. Application services (Python)
run locally via `uv run`; the infrastructure (broker, database and dashboards)
comes up as containers via Docker Compose.

```mermaid
flowchart LR
    subgraph edge["Edge"]
        SIM["simulator<br/>(simulated sensors)"]
    end
    subgraph fog["Fog"]
        MQTT["Mosquitto<br/>(MQTT broker)"]
        PRE["preprocessor<br/>pipeline + republish clean"]
        ACT["actuator<br/>decide + actuate"]
    end
    subgraph cloud["Cloud"]
        INFLUX[("InfluxDB<br/>time series")]
        API["api<br/>(FastAPI)"]
        GRAF["Grafana<br/>(dashboards)"]
    end

    SIM -- "greenhouse/+/raw" --> MQTT
    MQTT -- "raw" --> PRE
    PRE -- "raw/clean reading" --> INFLUX
    PRE -- "greenhouse/+/clean" --> MQTT
    MQTT -- "clean" --> ACT
    ACT -- "irrigation" --> INFLUX
    INFLUX --> API
    INFLUX --> GRAF
```

| Layer | Component | Role | Requirement |
|---|---|---|---|
| Edge | `services/simulator` | Generates synthetic readings (noise, gaps, outliers) and publishes to MQTT | 4.2, 4.3 |
| Fog | `services/preprocessor` | Pre-processing pipeline, persistence to InfluxDB and republication of the cleaned data | 4.3–4.5 |
| Fog | `services/actuator` | Consumes the cleaned data (MQTT), decides and actuates irrigation | 4.4, 4.6 |
| Cloud | `services/api` | REST API (FastAPI) for querying series and irrigation | 4.6 |
| Cloud | InfluxDB / Grafana | Time-series storage and dashboards | 4.5, 4.7 |
| Lib | `libs/greenhouse-common` | Models, simulation, pipeline, decision and configuration (reuse) | 4.2, 4.4 |

### Data-flow contract

The seam between every component is **schema-validated JSON over MQTT** and a
**tagged InfluxDB schema** — there are no shared in-process objects across
services, so each can be deployed, scaled or rewritten independently.

- The `preprocessor` is the only writer of the `leitura` measurement; the
  `actuator` is the only writer of `irrigacao`. The API and Grafana are
  read-only consumers.
- The `clean` topic is the integration seam between *processing* and *control*:
  the actuator never sees raw data, so the control loop always reacts to
  filtered values (see [Edge-triggered control](#edge-triggered-control)).

## Repository layout

```
.
├── docker-compose.yaml              # infra: Mosquitto + InfluxDB + Grafana
├── pyproject.toml                   # uv workspace (root) + ruff/pytest
├── .python-version                  # Python 3.12
├── .env.example                     # configuration template (GH_ prefix)
├── infra/
│   ├── mosquitto/mosquitto.conf     # MQTT broker config
│   └── grafana/                     # datasource + dashboard provisioning
├── libs/greenhouse-common/          # shared library (core + tests)
│   └── src/greenhouse_common/
│       ├── models.py                # GreenhouseReading, Variable, VARIABLES
│       ├── config.py                # Settings (pydantic-settings)
│       ├── sensors.py               # imperfect sensor model
│       ├── simulation.py            # true physical state (Environment)
│       ├── pipeline.py              # pre-processing (4 stages)
│       └── decision.py              # irrigation decision rule
├── services/
│   ├── simulator/                   # edge — publishes readings to MQTT
│   ├── preprocessor/                # fog — cleans, persists and republishes (clean)
│   ├── actuator/                    # fog — decides and actuates irrigation (consumes clean)
│   └── api/                         # cloud — REST API (FastAPI)
├── scripts/generate_dataset.py      # simulates the sensors -> data/raw/*.csv
├── notebooks/
│   ├── generate_evidence.py         # pre-processing evidence (4.4)
│   └── generate_report_figures.py   # report figures
├── data/raw/                        # generated datasets (git-ignored)
└── docs/                            # final report + generated evidence
```

## Technology stack

| Tool | Role | Why |
|---|---|---|
| **Python 3.12** | language | mature scientific ecosystem |
| **uv** | package/monorepo management | fast, *workspaces*, reproducible (`uv.lock`) |
| **NumPy / Pandas / SciPy** | simulation and processing | time series and vectorization |
| **Pydantic / pydantic-settings** | models and configuration | validation + config via `.env` |
| **paho-mqtt** + **Mosquitto** | telemetry | lightweight pub/sub, industry standard |
| **InfluxDB 2.x** | storage | time-series database |
| **FastAPI** | REST API | automatic OpenAPI, async |
| **Matplotlib** | charts | report evidence |
| **Grafana** | dashboards | real-time visualization |
| **Docker Compose** | infrastructure | broker + TSDB + Grafana in one command |
| **pytest / ruff** | tests and lint | quality and regression |

---

## Prerequisites

- [uv](https://docs.astral.sh/uv/) (package/environment manager)
- Docker + Docker Compose (only for the infrastructure)

## Quick start

```bash
# 1. Install dependencies (creates the .venv and installs the whole workspace)
uv sync --all-packages
cp .env.example .env

# 2. Generate the simulated dataset and the evidence (Docker NOT required)
uv run python scripts/generate_dataset.py --days 1 --truth
uv run python notebooks/generate_evidence.py        # -> docs/evidencias/

# 3. Bring up the infrastructure (Mosquitto + InfluxDB + Grafana)
docker compose up -d

# 4. Run the services (each one in its own terminal)
uv run --package simulator simulator        # edge: publishes simulated readings
uv run --package preprocessor preprocessor  # fog: cleans, persists and republishes (clean)
uv run --package actuator actuator          # fog: decides and actuates irrigation (consumes clean)
uv run --package api api                     # cloud: http://localhost:8000/docs
```

Infrastructure endpoints:

| Service | Address | Default credentials |
|---|---|---|
| API (FastAPI) | <http://localhost:8000/docs> | — |
| Grafana | <http://localhost:3000> | `admin` / `admin` |
| InfluxDB | <http://localhost:8086> | `admin` / `estufa-admin-123` |
| MQTT (Mosquitto) | `localhost:1883` (WS: `9001`) | — |

Useful dataset-generator options: `--days`, `--freq` (s), `--seed`,
`--devices estufa-01 estufa-02`, `--long`, `--missing-prob`, `--spike-prob`.

---

## How it works (technical deep-dive)

This section is for readers who want the *why* behind the design. The
interesting part of the project is that the data is not mocked — it is produced
by a two-layer simulation that the pre-processing pipeline then has to recover.

### 1. The data is earned, not faked — sensor model

Each variable is read by an **independent simulated sensor**
([`sensors.py`](libs/greenhouse-common/src/greenhouse_common/sensors.py)) that
measures the *true* ambient value and degrades it with real instrumentation
artifacts, all reproducibly:

| Artifact | Model | What the pipeline must do |
|---|---|---|
| Measurement **noise** | additive Gaussian, `noise_std` per variable | smooth (stage 4) |
| Calibration **bias** | constant offset | tolerated (out of scope to remove) |
| **Drift** | random walk: `drift += N(0, drift_per_hour·dt)` | tolerated / slow |
| **Quantization** | rounding to the A/D `resolution` step | tolerated |
| **Dropout** | with prob. `dropout_prob` the sensor returns `None` | impute (stage 3) |
| **Spike** | with prob. `spike_prob`, a transient `±[m, 2m]` jump | reject (stage 2) |
| **Stuck-at** | freezes the last value, recovers stochastically | reject + impute |

Each sensor owns a **child RNG** derived from the master seed
(`np.random.default_rng(rng.integers(0, 2**32))`), so faults are *independent
across sensors* yet *globally reproducible* — re-running with the same seed
reproduces the exact same fault sequence.

### 2. The "true world" — physical environment

[`simulation.py`](libs/greenhouse-common/src/greenhouse_common/simulation.py)
models the ground truth the sensors observe:

- A **diurnal cycle**: air temperature peaks mid-afternoon (offset from the light
  peak), luminosity follows a clamped half-sine of daylight, air humidity is
  inversely coupled to temperature, and soil temperature is a damped/lagged copy
  of air temperature.
- A **sawtooth soil-moisture curve**: moisture decays continuously
  (evapotranspiration, accelerated by heat/light) and is refilled when it crosses
  the irrigation threshold — a pattern that is coherent with, and exercises, the
  automated decision logic.

The streaming simulator decouples two clocks: a **simulated clock** advanced by
`time_scale` (default 600×) so a full day plays out in minutes, while each reading
is stamped with the **real wall-clock time** of measurement. This keeps points
landing "now" for relative-window queries (API `range(-1h)`, Grafana `now-30m`)
instead of being thrown into the future.

### 3. The core — pre-processing pipeline

[`pipeline.py`](libs/greenhouse-common/src/greenhouse_common/pipeline.py) turns
raw simulated data into trustworthy information in **four modular, testable
stages**:

```mermaid
flowchart LR
    RAW["Raw data<br/>(noise, gaps, outliers)"] --> V["1. Validation<br/>physical range → NaN"]
    V --> O["2. Outliers<br/>Hampel filter → NaN"]
    O --> I["3. Imputation<br/>temporal interpolation"]
    I --> F["4. Filtering<br/>moving average / Kalman"]
    F --> CLEAN["Cleaned data"]
```

1. **Validation** — values outside each variable's physically plausible range
   become `NaN` (domain knowledge).
2. **Outlier detection** — **Hampel filter**: a point is an outlier when it
   deviates from the local rolling median by more than `n_sigmas` robust standard
   deviations estimated via the MAD (`σ̂ = 1.4826 · MAD`). A global robust scale is
   used as a floor so an isolated spike inside a locally-constant neighborhood
   (where the local MAD collapses to 0) is not missed.
3. **Imputation** — index-aware temporal interpolation (`method="time"`) for gaps
   and removed points, with edge fill (`ffill`/`bfill`).
4. **Noise filtering** — centered moving average (default) or a scalar **1-D
   Kalman filter** (constant-value model) that, with no tuning, estimates the
   measurement variance from the variance of first differences.

**Ordering is deliberate**: validate and reject outliers *before* imputing, so
interpolation is not contaminated by the very values it is meant to reconstruct;
filter *last*, smoothing residual noise over the already-complete series.
`run_pipeline` returns a `PipelineReport` quantifying violations, outliers and
the std-before/after for each variable. On a 24 h dataset the treatment corrects
~1086 points, eliminates all missing values, and reduces the error against the
true signal (RMSE) by up to **91%**.

### 4. Streaming vs. batch — one library, two modes

The same `greenhouse-common` core drives both the offline batch
(`generate_dataframe`, used by evidence and tests) and the live stream. The
`preprocessor` keeps a **per-device sliding window** (`deque(maxlen=60)`) and
re-runs the full pipeline on every new message, emitting the latest cleaned
sample. This guarantees the streaming service produces exactly what the batch
analysis would — the difference is only windowing, not logic.

### 5. Edge-triggered control

The `actuator` closes the loop **event-driven (push)**: it reacts to each cleaned
reading the preprocessor republishes, with low latency and no dependence on the
cloud (it never polls InfluxDB). The valve command is **edge-triggered** — it logs
an actuation only on a state *transition* — and the decision rule itself carries
**hysteresis** (distinct on/off thresholds) to prevent chattering around the
setpoint. Every decision is written to InfluxDB as an audit trail.

## Monitored variables

Defined in
[`models.py`](libs/greenhouse-common/src/greenhouse_common/models.py):

| Variable | Key | Unit | Physical range | Analogous sensor |
|---|---|---|---:|---|
| Air temperature | `air_temperature` | °C | −5 to 60 | DHT22 / SHT31 |
| Rel. air humidity | `air_humidity` | % | 0 to 100 | DHT22 / SHT31 |
| Soil moisture | `soil_moisture` | % | 0 to 100 | capacitive |
| Soil temperature | `soil_temperature` | °C | −5 to 55 | DS18B20 |
| Luminosity | `luminosity` | lux | 0 to 120,000 | BH1750 |

## Irrigation decision

Rule in [`decision.py`](libs/greenhouse-common/src/greenhouse_common/decision.py),
applied **on the cleaned data**, with hysteresis and evaporative-demand
anticipation:

- **Turns on** when `soil_moisture ≤ 30%`.
- **Does not turn on** when `soil_moisture ≥ 60%`.
- In the **intermediate band** (30–60%), it anticipates irrigation if the air is
  **hot** (`air_temperature ≥ 32°C`) or **dry** (`air_humidity ≤ 35%`).
- With no soil-moisture reading, it takes the **safe** decision not to irrigate.

---

## Communication (MQTT)

Telemetry over **MQTT** (QoS 1); payload is **JSON** validated by Pydantic on
both ends (round-trip tested).

| Topic | Content |
|---|---|
| `greenhouse/<device_id>/raw` | raw readings published by the simulator |
| `greenhouse/<device_id>/clean` | cleaned readings republished by the preprocessor |

The preprocessor subscribes to `greenhouse/+/raw` and the actuator to
`greenhouse/+/clean` (the `+` wildcard matches any device with a single
subscription).

## Storage (InfluxDB 2.x)

Time-series database; indexed **tags** for filtering, **fields** for values.
Bucket `estufa`, organization `ufjf`, **90-day** retention.

| Measurement | Tags | Fields |
|---|---|---|
| `leitura` | `device`, `stage` (`raw`\|`clean`) | the 5 monitored variables |
| `irrigacao` | `device` | `irrigar` (0/1), `motivo` (text) |

The `stage` tag stores raw **and** cleaned data side by side, enabling direct
comparison in Grafana with a single query split by tag.

## REST API

Served by FastAPI; interactive docs (OpenAPI/Swagger) at `/docs`.

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | InfluxDB connectivity |
| `GET` | `/variables` | lists the monitored variables |
| `GET` | `/readings?variable=&stage=raw\|clean&minutes=&device=` | time series (raw or cleaned) |
| `GET` | `/latest?device=` | latest cleaned reading per device |
| `GET` | `/irrigation?minutes=&device=` | irrigation decision history |

Query bounds are validated by FastAPI (`minutes` is `1..1440`, `stage` matches
`^(raw|clean)$`), so the Flux queries are built from constrained inputs.

## Configuration

Centralized in
[`config.py`](libs/greenhouse-common/src/greenhouse_common/config.py) via
`pydantic-settings`, with prefix `GH_` and `__` delimiter for nested groups. The
same `.env` configures both `docker-compose` and the Python services, so there is
a single source of truth.

```bash
GH_MQTT__HOST=localhost          # MQTT broker
GH_INFLUX__BUCKET=estufa         # InfluxDB bucket
GH_SIM__SEED=42                  # simulation seed (reproducibility)
GH_SIM__INTERVAL_SECONDS=2.0     # simulator streaming cadence
```

See [`.env.example`](.env.example) for the full list.

---

## Tests and quality

```bash
uv run pytest          # test suite (validation, Hampel, imputation, filters,
                       # full pipeline, decision and MQTT round-trip)
uv run ruff check .    # lint (rules E, F, I, UP, B)
```

## Reproducibility

All randomness uses `numpy.random.Generator` with a **fixed seed** (default 42),
so dataset, evidence and figures are deterministically regenerable. The
`greenhouse-common` library is reused by every service, guaranteeing identical
logic in *streaming* (MQTT) and in batch (analysis).

## License

MIT — see `pyproject.toml`. Author: Claudio Ferreira Carneiro.
