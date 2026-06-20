"""Pipeline de pré-processamento dos dados de sensores.

Implementa, de forma modular e testável, as quatro etapas exigidas pelo
projeto (seção 4.4 do enunciado):

1. **Validação** — descarta valores fora da faixa física plausível.
2. **Tratamento de dados faltantes** — imputação por interpolação temporal.
3. **Detecção de outliers** — filtro de Hampel (mediana móvel + MAD).
4. **Filtragem de ruído** — média móvel (padrão) e/ou filtro de Kalman 1D.

Cada função opera sobre ``pandas`` e é independente, o que permite reuso tanto
no serviço de pré-processamento (streaming) quanto no notebook de evidências
(lote). :func:`run_pipeline` orquestra as etapas e devolve um relatório
quantitativo do impacto do tratamento.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from greenhouse_common.models import VARIABLE_KEYS, VARIABLES_BY_KEY

_MAD_TO_SIGMA = 1.4826  # fator para estimar desvio-padrão a partir do MAD


# ──────────────────────────────────────────────────────────────────────────
# Etapa 1 — Validação
# ──────────────────────────────────────────────────────────────────────────
def validate_ranges(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Substitui por ``NaN`` valores fora da faixa física plausível.

    Retorna o ``DataFrame`` validado e a contagem de violações por variável.
    """

    out = df.copy()
    violations: dict[str, int] = {}
    for key in VARIABLE_KEYS:
        if key not in out.columns:
            continue
        var = VARIABLES_BY_KEY[key]
        invalid = (out[key] < var.valid_min) | (out[key] > var.valid_max)
        violations[key] = int(invalid.sum())
        out.loc[invalid, key] = np.nan
    return out, violations


# ──────────────────────────────────────────────────────────────────────────
# Etapa 3 — Detecção de outliers (filtro de Hampel)
# ──────────────────────────────────────────────────────────────────────────
def hampel_mask(
    series: pd.Series, window: int = 7, n_sigmas: float = 3.0
) -> pd.Series:
    """Marca outliers usando o filtro de Hampel (robusto a valores extremos).

    Um ponto é outlier quando se afasta da mediana local mais do que
    ``n_sigmas`` desvios estimados via MAD (Median Absolute Deviation).
    """

    med = series.rolling(window, center=True, min_periods=1).median()
    abs_dev = (series - med).abs()
    mad = abs_dev.rolling(window, center=True, min_periods=1).median()
    scale = _MAD_TO_SIGMA * mad

    # Onde o MAD local é 0 (vizinhança constante em torno de um spike isolado),
    # o filtro de Hampel fica cego. Usa-se então uma escala global robusta como
    # piso: MAD global e, em último caso, o desvio-padrão da série. Em dados
    # ruidosos reais o MAD local nunca é 0, então o fallback não gera falsos
    # positivos.
    global_mad = float((series - series.median()).abs().median())
    global_scale = _MAD_TO_SIGMA * global_mad
    if global_scale == 0:
        global_scale = float(series.std(skipna=True))
    if global_scale and global_scale > 0:
        scale = scale.where(scale > 0, global_scale)

    threshold = n_sigmas * scale
    return (abs_dev > threshold) & (threshold > 0)


def detect_outliers(
    df: pd.DataFrame, window: int = 7, n_sigmas: float = 3.0
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Substitui outliers por ``NaN`` para posterior imputação."""

    out = df.copy()
    counts: dict[str, int] = {}
    for key in VARIABLE_KEYS:
        if key not in out.columns:
            continue
        mask = hampel_mask(out[key], window=window, n_sigmas=n_sigmas)
        counts[key] = int(mask.sum())
        out.loc[mask, key] = np.nan
    return out, counts


# ──────────────────────────────────────────────────────────────────────────
# Etapa 2 — Tratamento de dados faltantes (imputação)
# ──────────────────────────────────────────────────────────────────────────
def impute_missing(df: pd.DataFrame) -> pd.DataFrame:
    """Imputa valores ausentes por interpolação no tempo.

    Usa interpolação baseada no índice temporal (lacunas curtas) e completa as
    bordas com preenchimento para frente/para trás.
    """

    out = df.copy()
    is_time = isinstance(out.index, pd.DatetimeIndex)
    method = "time" if is_time else "linear"
    for key in VARIABLE_KEYS:
        if key not in out.columns:
            continue
        out[key] = out[key].interpolate(method=method, limit_direction="both")
        out[key] = out[key].ffill().bfill()
    return out


# ──────────────────────────────────────────────────────────────────────────
# Etapa 4 — Filtragem de ruído
# ──────────────────────────────────────────────────────────────────────────
def moving_average(series: pd.Series, window: int = 5) -> pd.Series:
    """Média móvel centrada — suaviza o ruído de medição."""

    return series.rolling(window, center=True, min_periods=1).mean()


def kalman_filter_1d(
    series: pd.Series,
    process_var: float = 1e-3,
    measurement_var: float | None = None,
) -> pd.Series:
    """Filtro de Kalman escalar (modelo de valor aproximadamente constante).

    Útil como alternativa à média móvel: pondera dinamicamente medição e
    estimativa conforme a incerteza acumulada. Quando ``measurement_var`` não é
    informado, estima-o a partir da variância das primeiras diferenças.
    """

    values = series.to_numpy(dtype=float)
    if measurement_var is None:
        diffs = np.diff(values[~np.isnan(values)])
        measurement_var = float(np.var(diffs) / 2.0) if diffs.size else 1.0
        measurement_var = max(measurement_var, 1e-6)

    estimate = np.full_like(values, np.nan)
    x = np.nan          # estado estimado
    p = 1.0             # variância da estimativa
    for i, z in enumerate(values):
        if np.isnan(z):
            estimate[i] = x
            p = p + process_var
            continue
        if np.isnan(x):
            x, p = z, measurement_var
        else:
            p = p + process_var                 # predição
            k = p / (p + measurement_var)       # ganho de Kalman
            x = x + k * (z - x)                 # atualização
            p = (1 - k) * p
        estimate[i] = x
    return pd.Series(estimate, index=series.index, name=series.name)


def filter_noise(
    df: pd.DataFrame, method: str = "moving_average", window: int = 5
) -> pd.DataFrame:
    """Aplica a técnica de filtragem escolhida a todas as variáveis."""

    out = df.copy()
    for key in VARIABLE_KEYS:
        if key not in out.columns:
            continue
        if method == "moving_average":
            out[key] = moving_average(out[key], window=window)
        elif method == "kalman":
            out[key] = kalman_filter_1d(out[key])
        else:
            raise ValueError(f"Método de filtragem desconhecido: {method!r}")
    return out


# ──────────────────────────────────────────────────────────────────────────
# Orquestração
# ──────────────────────────────────────────────────────────────────────────
@dataclass
class PipelineReport:
    """Relatório quantitativo do impacto do pré-processamento."""

    n_rows: int
    missing_before: dict[str, int] = field(default_factory=dict)
    out_of_range: dict[str, int] = field(default_factory=dict)
    outliers: dict[str, int] = field(default_factory=dict)
    missing_after: dict[str, int] = field(default_factory=dict)
    std_before: dict[str, float] = field(default_factory=dict)
    std_after: dict[str, float] = field(default_factory=dict)

    @property
    def total_corrected(self) -> int:
        total = 0
        for d in (self.missing_before, self.out_of_range, self.outliers):
            total += sum(d.values())
        return total

    def to_dict(self) -> dict:
        return {
            "n_rows": self.n_rows,
            "missing_before": self.missing_before,
            "out_of_range": self.out_of_range,
            "outliers": self.outliers,
            "missing_after": self.missing_after,
            "std_before": self.std_before,
            "std_after": self.std_after,
            "total_corrected": self.total_corrected,
        }


def run_pipeline(
    df: pd.DataFrame,
    *,
    filter_method: str = "moving_average",
    hampel_window: int = 7,
    hampel_sigmas: float = 3.0,
    filter_window: int = 5,
) -> tuple[pd.DataFrame, PipelineReport]:
    """Executa o pipeline completo e devolve ``(dados_tratados, relatório)``.

    Ordem: validação → detecção de outliers → imputação → filtragem de ruído.
    A imputação ocorre após a detecção de outliers para que os valores
    inconsistentes (já marcados como ``NaN``) sejam reconstruídos junto com as
    lacunas originais.
    """

    cols = [c for c in VARIABLE_KEYS if c in df.columns]
    report = PipelineReport(n_rows=len(df))
    report.missing_before = {c: int(df[c].isna().sum()) for c in cols}
    report.std_before = {c: float(df[c].std(skipna=True)) for c in cols}

    validated, report.out_of_range = validate_ranges(df)
    no_outliers, report.outliers = detect_outliers(
        validated, window=hampel_window, n_sigmas=hampel_sigmas
    )
    imputed = impute_missing(no_outliers)
    report.missing_after = {c: int(imputed[c].isna().sum()) for c in cols}

    filtered = filter_noise(imputed, method=filter_method, window=filter_window)
    report.std_after = {c: float(filtered[c].std(skipna=True)) for c in cols}

    return filtered, report
