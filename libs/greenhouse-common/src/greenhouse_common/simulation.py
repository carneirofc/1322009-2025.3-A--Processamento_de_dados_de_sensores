"""Geração de séries temporais sintéticas das variáveis da estufa.

A geração é feita por **simulação**, em duas partes desacopladas:

- :class:`Environment` — modela o estado físico *verdadeiro* da estufa (ciclo
  diurno de temperatura e luz, secagem do solo entre irrigações). É o "mundo
  real" que os sensores observam.
- :class:`greenhouse_common.sensors.SensorArray` — mede esse estado com
  imperfeições reais de instrumentação (ruído, deriva, viés, falhas, lacunas).

Os dados brutos, portanto, *emergem* do comportamento dos sensores ao longo do
tempo — não são valores estáticos.

Há duas formas de uso:

- :func:`generate_dataframe` — gera um lote completo (offline), persistido em
  arquivo e usado pelas evidências e testes.
- :class:`GreenhouseSimulator` — gera leitura a leitura (streaming), usado pelo
  serviço simulador que publica em MQTT.

Toda aleatoriedade usa ``numpy.random.Generator`` com semente fixa, garantindo
reprodutibilidade.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd

from greenhouse_common.models import VARIABLE_KEYS, GreenhouseReading
from greenhouse_common.sensors import SensorArray, default_specs

# Parâmetros nominais do modelo físico simplificado.
_AIR_TEMP_MEAN = 24.0
_AIR_TEMP_AMP = 7.0          # amplitude diurna (°C)
_LUX_PEAK = 85000.0          # luminosidade máxima ao meio-dia (lux)
_SOIL_DECAY_PER_HOUR = 2.2   # queda de umidade do solo por hora (%)
_IRRIGATION_ON = 28.0        # limiar que dispara irrigação (%)
_IRRIGATION_TARGET = 65.0    # umidade alvo após irrigar (%)


def _phase(ts: datetime) -> float:
    """Fração do dia (0..1) a partir do horário."""

    seconds = ts.hour * 3600 + ts.minute * 60 + ts.second
    return seconds / 86400.0


def _daylight_factor(day_frac: float) -> float:
    """Curva de luz: 0 à noite, pico ao meio-dia (~12h)."""

    # seno positivo entre 6h e 18h.
    val = np.sin(np.pi * (day_frac - 0.25) / 0.5)
    return float(max(0.0, val))


def _ambient_at(day_frac: float) -> dict[str, float]:
    """Variáveis ambientais verdadeiras (sem solo), em função do horário."""

    # Temperatura: pico no meio da tarde (~15h), deslocada do pico de luz.
    temp = _AIR_TEMP_MEAN + _AIR_TEMP_AMP * np.sin(2 * np.pi * (day_frac - 0.30))
    light = _LUX_PEAK * _daylight_factor(day_frac)
    # Umidade do ar é inversamente relacionada à temperatura.
    humidity = float(np.clip(78.0 - 1.8 * (temp - _AIR_TEMP_MEAN), 25.0, 98.0))
    # Temperatura do solo: versão amortecida/atrasada da temperatura do ar.
    soil_temp = _AIR_TEMP_MEAN + 0.5 * _AIR_TEMP_AMP * np.sin(
        2 * np.pi * (day_frac - 0.38)
    )
    return {
        "air_temperature": float(temp),
        "air_humidity": humidity,
        "soil_temperature": float(soil_temp),
        "luminosity": light,
    }


class Environment:
    """Estado físico verdadeiro da estufa, evoluído no tempo.

    A umidade do solo decai continuamente (evapotranspiração, acentuada por
    calor/luz) e é reabastecida quando cruza o limiar de irrigação, formando um
    padrão dente-de-serra coerente com a decisão automatizada do sistema.
    """

    def __init__(self, *, initial_soil_moisture: float = 60.0) -> None:
        self._soil_moisture = initial_soil_moisture

    def advance(self, ts: datetime, dt_hours: float) -> dict[str, float]:
        """Avança a física e retorna os valores verdadeiros no instante ``ts``."""

        day_frac = _phase(ts)
        truth = _ambient_at(day_frac)

        decay = _SOIL_DECAY_PER_HOUR * (0.6 + 0.8 * _daylight_factor(day_frac))
        self._soil_moisture -= decay * dt_hours
        if self._soil_moisture <= _IRRIGATION_ON:
            self._soil_moisture = _IRRIGATION_TARGET
        truth["soil_moisture"] = float(np.clip(self._soil_moisture, 0.0, 100.0))
        return truth


class GreenhouseSimulator:
    """Compõe o ambiente físico e o conjunto de sensores para gerar leituras."""

    def __init__(
        self,
        *,
        seed: int = 42,
        interval_seconds: float = 2.0,
        missing_prob: float = 0.04,
        spike_prob: float = 0.03,
        start: datetime | None = None,
        time_scale: float = 600.0,
    ) -> None:
        self.interval_seconds = interval_seconds
        # `time_scale` acelera o relógio simulado: cada passo real avança
        # `time_scale` segundos no tempo da estufa, para que um ciclo diurno
        # completo apareça em poucos minutos de execução.
        self.time_scale = time_scale
        self._sim_time = start or datetime.now(tz=UTC)

        rng = np.random.default_rng(seed)
        self.environment = Environment()
        self.sensors = SensorArray(
            rng,
            specs=default_specs(dropout_prob=missing_prob, spike_prob=spike_prob),
        )

    @property
    def _dt_hours(self) -> float:
        return (self.interval_seconds * self.time_scale) / 3600.0

    def step(self) -> GreenhouseReading:
        """Produz a próxima leitura e avança o relógio simulado.

        O relógio *simulado* (``_sim_time``) avança em ritmo acelerado
        (``time_scale``) apenas para fazer a física (ciclo diurno, solo) evoluir
        depressa. A leitura, porém, é carimbada com o **tempo real de medição**
        (``now``), para que os dados apareçam "agora" em consultas e dashboards
        com janelas relativas (ex.: API ``range(-1h)``, Grafana ``now-30m``) —
        carimbar com o tempo simulado acelerado jogaria os pontos para o futuro.
        """

        truth = self.environment.advance(self._sim_time, self._dt_hours)
        values = self.sensors.measure(truth, self._dt_hours)
        reading = GreenhouseReading(timestamp=datetime.now(tz=UTC), **values)
        self._sim_time += timedelta(seconds=self.interval_seconds * self.time_scale)
        return reading

    def stream(self) -> Iterator[GreenhouseReading]:
        """Gera leituras indefinidamente."""

        while True:
            yield self.step()


def generate_dataframe(
    *,
    n: int = 720,
    freq_seconds: float = 60.0,
    seed: int = 42,
    missing_prob: float = 0.04,
    spike_prob: float = 0.03,
    start: datetime | None = None,
    with_truth: bool = False,
) -> pd.DataFrame | tuple[pd.DataFrame, pd.DataFrame]:
    """Gera um lote de leituras como ``DataFrame`` indexado pelo tempo.

    Internamente simula os sensores passo a passo (mesma lógica do streaming),
    de modo que o lote é coerente com o que o serviço produziria em tempo real.

    Parameters
    ----------
    n:
        Número de amostras.
    freq_seconds:
        Intervalo entre amostras, em segundos do tempo simulado.
    with_truth:
        Se ``True``, retorna também o sinal 'verdadeiro' (sem ruído/falhas),
        útil para quantificar o erro do pipeline.
    """

    start = start or datetime(2025, 1, 1, 0, 0, 0, tzinfo=UTC)
    sim = GreenhouseSimulator(
        seed=seed,
        interval_seconds=freq_seconds,
        missing_prob=missing_prob,
        spike_prob=spike_prob,
        start=start,
        time_scale=1.0,
    )

    raw_rows: list[dict] = []
    truth_rows: list[dict] = []
    for _ in range(n):
        ts = sim._sim_time
        truth = sim.environment.advance(ts, sim._dt_hours)
        truth_rows.append({"timestamp": ts, **truth})
        values = sim.sensors.measure(truth, sim._dt_hours)
        raw_rows.append({"timestamp": ts, **values})
        sim._sim_time += timedelta(seconds=freq_seconds)

    raw = pd.DataFrame(raw_rows).set_index("timestamp")[list(VARIABLE_KEYS)]
    if with_truth:
        truth_df = pd.DataFrame(truth_rows).set_index("timestamp")[list(VARIABLE_KEYS)]
        return raw, truth_df
    return raw
