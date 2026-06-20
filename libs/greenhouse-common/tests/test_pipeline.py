"""Testes do pipeline de pré-processamento e da regra de irrigação."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from greenhouse_common.decision import decide_irrigation
from greenhouse_common.models import VARIABLE_KEYS, GreenhouseReading
from greenhouse_common.pipeline import (
    detect_outliers,
    hampel_mask,
    impute_missing,
    kalman_filter_1d,
    moving_average,
    run_pipeline,
    validate_ranges,
)
from greenhouse_common.simulation import generate_dataframe


def _make_index(n: int) -> pd.DatetimeIndex:
    return pd.date_range("2025-01-01", periods=n, freq="1min", tz="UTC")


def test_validate_ranges_flags_impossible_values():
    idx = _make_index(3)
    df = pd.DataFrame(
        {
            "air_temperature": [25.0, 200.0, 24.0],   # 200°C impossível
            "air_humidity": [50.0, 55.0, -10.0],      # -10% impossível
            "soil_moisture": [40.0, 41.0, 42.0],
            "soil_temperature": [22.0, 22.0, 22.0],
            "luminosity": [1000.0, 1000.0, 1000.0],
        },
        index=idx,
    )
    out, violations = validate_ranges(df)
    assert violations["air_temperature"] == 1
    assert violations["air_humidity"] == 1
    assert np.isnan(out["air_temperature"].iloc[1])
    assert np.isnan(out["air_humidity"].iloc[2])


def test_hampel_detects_single_spike():
    s = pd.Series([10.0] * 10 + [80.0] + [10.0] * 10)
    mask = hampel_mask(s, window=5, n_sigmas=3.0)
    assert mask.iloc[10]
    assert mask.sum() == 1


def test_detect_outliers_sets_nan():
    idx = _make_index(21)
    base = np.full(21, 20.0)
    base[10] = 99.0
    df = pd.DataFrame({k: base.copy() for k in VARIABLE_KEYS}, index=idx)
    out, counts = detect_outliers(df)
    assert counts["air_temperature"] >= 1
    assert np.isnan(out["air_temperature"].iloc[10])


def test_impute_missing_fills_all_gaps():
    idx = _make_index(5)
    df = pd.DataFrame(
        {k: [1.0, np.nan, 3.0, np.nan, 5.0] for k in VARIABLE_KEYS}, index=idx
    )
    out = impute_missing(df)
    assert out.isna().sum().sum() == 0
    # interpolação temporal linear: ponto do meio ~ 3.0
    assert out["air_temperature"].iloc[1] == pytest.approx(2.0, abs=0.5)


def test_moving_average_reduces_variance():
    rng = np.random.default_rng(0)
    s = pd.Series(rng.normal(0, 1, 200))
    assert moving_average(s, window=11).std() < s.std()


def test_kalman_reduces_variance_and_keeps_length():
    rng = np.random.default_rng(0)
    s = pd.Series(50 + rng.normal(0, 3, 300))
    out = kalman_filter_1d(s)
    assert len(out) == len(s)
    assert out.std() < s.std()


def test_run_pipeline_removes_all_missing_and_reduces_noise():
    raw = generate_dataframe(n=500, seed=7)
    cleaned, report = run_pipeline(raw)
    # Nenhum dado faltante após o tratamento.
    assert sum(report.missing_after.values()) == 0
    assert cleaned.isna().sum().sum() == 0
    # O pipeline efetivamente corrigiu lacunas e/ou outliers.
    assert report.total_corrected > 0
    # Ruído reduzido: desvio-padrão da maioria das variáveis cai.
    reduced = sum(
        1 for k in report.std_after if report.std_after[k] <= report.std_before[k]
    )
    assert reduced >= 3


def test_run_pipeline_with_kalman():
    raw = generate_dataframe(n=300, seed=3)
    cleaned, _ = run_pipeline(raw, filter_method="kalman")
    assert cleaned.isna().sum().sum() == 0


@pytest.mark.parametrize(
    "soil,expected",
    [(20.0, True), (70.0, False)],
)
def test_decide_irrigation_basic(soil, expected):
    irrigate, _ = decide_irrigation(soil_moisture=soil)
    assert irrigate is expected


def test_decide_irrigation_hot_air_anticipates():
    irrigate, reason = decide_irrigation(
        soil_moisture=45.0, air_temperature=35.0
    )
    assert irrigate is True
    assert "quente" in reason


def test_decide_irrigation_missing_is_safe():
    irrigate, reason = decide_irrigation(soil_moisture=None)
    assert irrigate is False


def test_reading_mqtt_roundtrip():
    r = GreenhouseReading(device_id="x", air_temperature=25.0, soil_moisture=None)
    payload = r.to_mqtt_payload()
    back = GreenhouseReading.from_mqtt_payload(payload)
    assert back.air_temperature == 25.0
    assert back.soil_moisture is None
