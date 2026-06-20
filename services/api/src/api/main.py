"""API REST de consulta da estufa (camada de nuvem / cloud).

Expõe os dados tratados e as decisões de irrigação armazenados no InfluxDB,
demonstrando a etapa de integração orientada a serviços (seção 4.6). É também a
fonte de dados para visualizações que não usem o Grafana diretamente.

Execução::

    uv run --package api api
    # ou: uv run --package api uvicorn api.main:app --reload
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Query
from greenhouse_common.config import get_settings
from greenhouse_common.models import VARIABLE_KEYS
from influxdb_client import InfluxDBClient

settings = get_settings()

app = FastAPI(
    title="Estufa Inteligente — API",
    description=(
        "Consulta das séries temporais tratadas e das decisões de irrigação "
        "do sistema IoT de estufa inteligente."
    ),
    version="0.1.0",
)

_client: InfluxDBClient | None = None


def _query_api():
    global _client
    if _client is None:
        _client = InfluxDBClient(
            url=settings.influx.url,
            token=settings.influx.token,
            org=settings.influx.org,
        )
    return _client.query_api()


@app.get("/health", tags=["infra"])
def health() -> dict[str, Any]:
    """Verifica conectividade com o InfluxDB."""

    try:
        ready = InfluxDBClient(
            url=settings.influx.url,
            token=settings.influx.token,
            org=settings.influx.org,
        ).ping()
    except Exception as exc:  # noqa: BLE001
        return {"status": "degraded", "influxdb": False, "detail": str(exc)}
    return {"status": "ok", "influxdb": bool(ready)}


@app.get("/variables", tags=["metadados"])
def variables() -> dict[str, list[str]]:
    """Lista as variáveis monitoradas."""

    return {"variables": list(VARIABLE_KEYS)}


@app.get("/readings", tags=["dados"])
def readings(
    variable: str = Query("soil_moisture", description="Nome da variável"),
    stage: str = Query("clean", pattern="^(raw|clean)$"),
    minutes: int = Query(30, ge=1, le=1440),
    device: str = Query("estufa-01"),
) -> dict[str, Any]:
    """Retorna a série temporal de uma variável (bruta ou tratada)."""

    flux = f'''
from(bucket: "{settings.influx.bucket}")
  |> range(start: -{minutes}m)
  |> filter(fn: (r) => r._measurement == "leitura")
  |> filter(fn: (r) => r.device == "{device}")
  |> filter(fn: (r) => r.stage == "{stage}")
  |> filter(fn: (r) => r._field == "{variable}")
  |> keep(columns: ["_time", "_value"])
  |> sort(columns: ["_time"])
'''
    points = [
        {"time": rec.get_time().isoformat(), "value": rec.get_value()}
        for table in _query_api().query(flux)
        for rec in table.records
    ]
    return {
        "variable": variable,
        "stage": stage,
        "device": device,
        "count": len(points),
        "points": points,
    }


@app.get("/latest", tags=["dados"])
def latest(device: str = Query("estufa-01")) -> dict[str, Any]:
    """Última leitura tratada de cada variável para um dispositivo."""

    flux = f'''
from(bucket: "{settings.influx.bucket}")
  |> range(start: -1h)
  |> filter(fn: (r) => r._measurement == "leitura")
  |> filter(fn: (r) => r.device == "{device}")
  |> filter(fn: (r) => r.stage == "clean")
  |> last()
'''
    values: dict[str, Any] = {}
    last_time: str | None = None
    for table in _query_api().query(flux):
        for rec in table.records:
            values[rec.get_field()] = rec.get_value()
            last_time = rec.get_time().isoformat()
    return {"device": device, "time": last_time, "values": values}


@app.get("/irrigation", tags=["dados"])
def irrigation(
    minutes: int = Query(60, ge=1, le=1440),
    device: str = Query("estufa-01"),
) -> dict[str, Any]:
    """Histórico das decisões de irrigação."""

    flux = f'''
from(bucket: "{settings.influx.bucket}")
  |> range(start: -{minutes}m)
  |> filter(fn: (r) => r._measurement == "irrigacao")
  |> filter(fn: (r) => r.device == "{device}")
  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")
  |> sort(columns: ["_time"])
'''
    events = []
    for table in _query_api().query(flux):
        for rec in table.records:
            events.append(
                {
                    "time": rec.get_time().isoformat(),
                    "irrigar": bool(rec.values.get("irrigar")),
                    "motivo": rec.values.get("motivo"),
                }
            )
    return {"device": device, "count": len(events), "events": events}


def run() -> None:
    import uvicorn

    uvicorn.run(
        "api.main:app",
        host=settings.api.host,
        port=settings.api.port,
        reload=False,
    )


if __name__ == "__main__":
    run()
