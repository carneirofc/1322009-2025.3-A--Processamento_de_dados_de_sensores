"""Regra de decisão automatizada de irrigação.

A decisão é tomada sobre os dados já tratados (limpos), combinando a umidade do
solo — variável principal — com temperatura e umidade do ar, que modulam a
evapotranspiração. Mantém-se uma histerese simples (limiares de liga/desliga)
para evitar acionamentos oscilantes em torno do ponto de corte.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class IrrigationThresholds:
    soil_moisture_on: float = 30.0   # abaixo disso, irrigar
    soil_moisture_off: float = 60.0  # acima disso, não irrigar
    hot_air_temperature: float = 32.0
    low_air_humidity: float = 35.0


def decide_irrigation(
    *,
    soil_moisture: float | None,
    air_temperature: float | None = None,
    air_humidity: float | None = None,
    thresholds: IrrigationThresholds | None = None,
) -> tuple[bool, str]:
    """Decide se a irrigação deve ser acionada.

    Retorna ``(irrigar, motivo)``. Sem leitura de umidade do solo, opta-se pela
    decisão segura de não irrigar.
    """

    t = thresholds or IrrigationThresholds()

    if soil_moisture is None:
        return False, "umidade do solo indisponível — irrigação suspensa por segurança"

    if soil_moisture <= t.soil_moisture_on:
        return True, (
            f"umidade do solo {soil_moisture:.1f}% <= limiar {t.soil_moisture_on:.0f}%"
        )

    # Condições de calor/ar seco antecipam a irrigação em zona intermediária.
    if soil_moisture < t.soil_moisture_off:
        if air_temperature is not None and air_temperature >= t.hot_air_temperature:
            return True, (
                f"solo {soil_moisture:.1f}% com ar quente "
                f"({air_temperature:.1f}°C >= {t.hot_air_temperature:.0f}°C)"
            )
        if air_humidity is not None and air_humidity <= t.low_air_humidity:
            return True, (
                f"solo {soil_moisture:.1f}% com ar seco "
                f"({air_humidity:.1f}% <= {t.low_air_humidity:.0f}%)"
            )

    return False, f"umidade do solo {soil_moisture:.1f}% adequada"


def decide_from_reading(reading, thresholds: IrrigationThresholds | None = None):
    """Conveniência: cria uma ``IrrigationDecision`` a partir de uma leitura."""

    from greenhouse_common.models import IrrigationDecision

    irrigate, reason = decide_irrigation(
        soil_moisture=reading.soil_moisture,
        air_temperature=reading.air_temperature,
        air_humidity=reading.air_humidity,
        thresholds=thresholds,
    )
    return IrrigationDecision(
        device_id=reading.device_id,
        timestamp=reading.timestamp if isinstance(reading.timestamp, datetime) else datetime.now(),
        irrigate=irrigate,
        reason=reason,
        soil_moisture=reading.soil_moisture,
    )
