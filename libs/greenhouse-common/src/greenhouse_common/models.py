"""Modelos de dados e metadados das variáveis monitoradas.

As variáveis e suas faixas físicas plausíveis derivam diretamente do escopo do
projeto (Quadro 3 do documento de tema e escopo). Os limites são usados tanto
na simulação quanto na validação do pipeline de pré-processamento.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from pydantic import BaseModel, Field


@dataclass(frozen=True)
class Variable:
    """Metadados de uma variável monitorada na estufa."""

    key: str          # nome do campo (usado no JSON e nas colunas do DataFrame)
    label: str        # rótulo legível em português
    unit: str         # unidade de medida
    valid_min: float  # limite físico inferior aceitável
    valid_max: float  # limite físico superior aceitável


# Conjunto de variáveis previstas para monitoramento (Quadro 3 do documento).
VARIABLES: tuple[Variable, ...] = (
    Variable("air_temperature", "Temperatura do ar", "°C", -5.0, 60.0),
    Variable("air_humidity", "Umidade relativa do ar", "%", 0.0, 100.0),
    Variable("soil_moisture", "Umidade do solo", "%", 0.0, 100.0),
    Variable("soil_temperature", "Temperatura do solo", "°C", -5.0, 55.0),
    Variable("luminosity", "Luminosidade", "lux", 0.0, 120000.0),
)

VARIABLE_KEYS: tuple[str, ...] = tuple(v.key for v in VARIABLES)
VARIABLES_BY_KEY: dict[str, Variable] = {v.key: v for v in VARIABLES}


def _utcnow() -> datetime:
    return datetime.now(tz=UTC)


class GreenhouseReading(BaseModel):
    """Uma leitura instantânea de todos os sensores de um dispositivo.

    Os valores são ``Optional`` porque um sensor pode falhar e não reportar uma
    variável (lacuna/dado faltante) — condição intencionalmente simulada e
    tratada no pipeline de pré-processamento.
    """

    device_id: str = "estufa-01"
    timestamp: datetime = Field(default_factory=_utcnow)

    air_temperature: float | None = None
    air_humidity: float | None = None
    soil_moisture: float | None = None
    soil_temperature: float | None = None
    luminosity: float | None = None

    def to_mqtt_payload(self) -> bytes:
        """Serializa a leitura para publicação MQTT (JSON em bytes)."""

        return self.model_dump_json().encode("utf-8")

    @classmethod
    def from_mqtt_payload(cls, payload: bytes | str) -> GreenhouseReading:
        """Reconstrói uma leitura a partir do payload MQTT."""

        if isinstance(payload, bytes):
            payload = payload.decode("utf-8")
        return cls.model_validate_json(payload)


class IrrigationDecision(BaseModel):
    """Resultado da regra de decisão de irrigação."""

    device_id: str
    timestamp: datetime
    irrigate: bool
    reason: str
    soil_moisture: float | None = None
