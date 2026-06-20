"""Modelo de sensores individuais (camada de percepção / edge).

Cada variável da estufa é medida por um **sensor independente**, modelado como
um dispositivo físico imperfeito. Em vez de produzir um valor "mock" estático,
cada sensor mede o valor ambiental verdadeiro e o degrada com características
reais de instrumentação:

- **ruído** de medição (gaussiano);
- **viés** (bias) de calibração constante;
- **deriva** (drift) lenta, modelada como passeio aleatório;
- **quantização** pela resolução do conversor A/D;
- **dropout**: falha intermitente em que o sensor não reporta (dado faltante);
- **spike**: leitura transitória grosseiramente errada (outlier);
- **stuck-at**: sensor "travado" repetindo o último valor por alguns instantes.

Assim, os dados brutos emergem do comportamento dos sensores ao longo do tempo,
e não de valores fixos — exatamente o que o pré-processamento precisa tratar.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class SensorSpec:
    """Características de instrumentação de um sensor."""

    variable: str
    noise_std: float           # desvio-padrão do ruído de medição
    drift_per_hour: float = 0.0  # desvio-padrão da variação de deriva por hora
    bias: float = 0.0          # viés de calibração (offset constante)
    resolution: float = 0.0    # passo de quantização (0 = sem quantização)
    dropout_prob: float = 0.02  # probabilidade de não reportar (lacuna)
    spike_prob: float = 0.01   # probabilidade de outlier transitório
    spike_magnitude: float = 10.0  # escala do spike (em unidades da variável)
    stuck_prob: float = 0.0    # probabilidade de "travar" (stuck-at)
    stuck_recover_prob: float = 0.4  # probabilidade de destravar a cada passo


class Sensor:
    """Um sensor simulado, com estado próprio de deriva e falha."""

    def __init__(self, spec: SensorSpec, rng: np.random.Generator) -> None:
        self.spec = spec
        self.rng = rng
        self._drift = 0.0
        self._stuck_value: float | None = None

    def _quantize(self, value: float) -> float:
        if self.spec.resolution > 0:
            return round(value / self.spec.resolution) * self.spec.resolution
        return value

    def measure(self, true_value: float, dt_hours: float = 1 / 60) -> float | None:
        """Mede o valor ambiental verdadeiro, aplicando as imperfeições.

        Retorna ``None`` quando o sensor falha em reportar (dado faltante).
        """

        spec = self.spec

        # Falha stuck-at: enquanto travado, repete o último valor medido.
        if self._stuck_value is not None:
            if self.rng.random() < spec.stuck_recover_prob:
                self._stuck_value = None
            else:
                return self._quantize(self._stuck_value)

        # Dropout: o sensor não envia leitura (lacuna).
        if self.rng.random() < spec.dropout_prob:
            return None

        # Deriva lenta (passeio aleatório acumulado).
        self._drift += self.rng.normal(0.0, spec.drift_per_hour * dt_hours)

        measured = true_value + spec.bias + self._drift
        measured += self.rng.normal(0.0, spec.noise_std)

        # Spike: outlier transitório, para cima ou para baixo.
        if self.rng.random() < spec.spike_prob:
            direction = self.rng.choice([-1.0, 1.0])
            measured += direction * self.rng.uniform(
                spec.spike_magnitude, 2.0 * spec.spike_magnitude
            )

        # Eventualmente o sensor trava neste valor.
        if self.rng.random() < spec.stuck_prob:
            self._stuck_value = measured

        return self._quantize(float(measured))


# Especificações realistas por variável. dropout/spike usam valores-base que
# podem ser sobrescritos via configuração do simulador.
def default_specs(
    *, dropout_prob: float = 0.04, spike_prob: float = 0.03
) -> dict[str, SensorSpec]:
    """Especificações padrão dos cinco sensores da estufa."""

    return {
        "air_temperature": SensorSpec(
            "air_temperature", noise_std=0.4, drift_per_hour=0.05, bias=0.2,
            resolution=0.1, dropout_prob=dropout_prob, spike_prob=spike_prob,
            spike_magnitude=10.0, stuck_prob=0.002,
        ),
        "air_humidity": SensorSpec(
            "air_humidity", noise_std=1.5, drift_per_hour=0.15, bias=-0.5,
            resolution=0.5, dropout_prob=dropout_prob, spike_prob=spike_prob,
            spike_magnitude=12.0, stuck_prob=0.002,
        ),
        "soil_moisture": SensorSpec(
            "soil_moisture", noise_std=0.8, drift_per_hour=0.08, bias=0.0,
            resolution=0.1, dropout_prob=dropout_prob, spike_prob=spike_prob,
            spike_magnitude=12.0, stuck_prob=0.0,
        ),
        "soil_temperature": SensorSpec(
            "soil_temperature", noise_std=0.3, drift_per_hour=0.03, bias=0.1,
            resolution=0.1, dropout_prob=dropout_prob, spike_prob=spike_prob,
            spike_magnitude=8.0, stuck_prob=0.002,
        ),
        "luminosity": SensorSpec(
            "luminosity", noise_std=1500.0, drift_per_hour=200.0, bias=0.0,
            resolution=100.0, dropout_prob=dropout_prob, spike_prob=spike_prob,
            spike_magnitude=6000.0, stuck_prob=0.001,
        ),
    }


class SensorArray:
    """Conjunto dos sensores da estufa, cada um com estado independente."""

    def __init__(
        self,
        rng: np.random.Generator,
        specs: dict[str, SensorSpec] | None = None,
    ) -> None:
        specs = specs or default_specs()
        # Cada sensor recebe seu próprio gerador derivado, para que as falhas
        # sejam independentes entre sensores, porém reprodutíveis.
        self.sensors = {
            key: Sensor(spec, np.random.default_rng(rng.integers(0, 2**32)))
            for key, spec in specs.items()
        }

    def measure(
        self, truth: dict[str, float], dt_hours: float
    ) -> dict[str, float | None]:
        """Mede todas as variáveis a partir do estado ambiental verdadeiro."""

        return {
            key: sensor.measure(truth[key], dt_hours)
            for key, sensor in self.sensors.items()
        }
