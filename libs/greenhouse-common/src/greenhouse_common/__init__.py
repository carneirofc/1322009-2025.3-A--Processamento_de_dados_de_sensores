"""Biblioteca compartilhada da estufa inteligente.

Reúne os componentes reutilizados por todos os serviços do monorepo:

- :mod:`greenhouse_common.config`     — configuração via variáveis de ambiente.
- :mod:`greenhouse_common.models`     — modelos de dados (leituras dos sensores).
- :mod:`greenhouse_common.simulation` — geração de séries temporais sintéticas.
- :mod:`greenhouse_common.pipeline`   — pré-processamento (validação, imputação,
  detecção de outliers e filtragem de ruído).
- :mod:`greenhouse_common.decision`   — regra de decisão de irrigação.
"""

from greenhouse_common.config import Settings, get_settings
from greenhouse_common.models import VARIABLES, GreenhouseReading, Variable
from greenhouse_common.pipeline import PipelineReport, run_pipeline

__all__ = [
    "Settings",
    "get_settings",
    "GreenhouseReading",
    "Variable",
    "VARIABLES",
    "run_pipeline",
    "PipelineReport",
]
