"""Gera datasets simulando os sensores da estufa ao longo do tempo.

Este script roda a simulação dos sensores (cada um com ruído, deriva, viés,
falhas e lacunas próprios) por um período configurável e **persiste** os dados
brutos em CSV. Os dados não são valores estáticos: emergem do comportamento dos
sensores medindo o estado físico (variável no tempo) da estufa.

Exemplos::

    # 1 dia, 1 amostra/min (padrão) -> data/raw/estufa-01.csv
    uv run python scripts/generate_dataset.py

    # 3 dias, 1 amostra a cada 30s, com sinal verdadeiro para comparação
    uv run python scripts/generate_dataset.py --days 3 --freq 30 --truth

    # formato longo (uma linha por leitura de sensor) e múltiplos dispositivos
    uv run python scripts/generate_dataset.py --long --devices estufa-01 estufa-02
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from greenhouse_common.models import VARIABLE_KEYS, VARIABLES_BY_KEY
from greenhouse_common.simulation import generate_dataframe

DEFAULT_OUT = Path(__file__).resolve().parents[1] / "data" / "raw"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Simula sensores e gera datasets CSV.")
    p.add_argument("--days", type=float, default=1.0, help="duração simulada em dias")
    p.add_argument("--freq", type=float, default=60.0,
                   help="intervalo de amostragem em segundos")
    p.add_argument("--seed", type=int, default=42, help="semente base (reprodutível)")
    p.add_argument("--devices", nargs="+", default=["estufa-01"],
                   help="identificadores dos dispositivos a simular")
    p.add_argument("--missing-prob", type=float, default=0.04,
                   help="probabilidade de dado faltante por sensor")
    p.add_argument("--spike-prob", type=float, default=0.03,
                   help="probabilidade de outlier por sensor")
    p.add_argument("--truth", action="store_true",
                   help="também salvar o sinal verdadeiro (sem ruído/falhas)")
    p.add_argument("--long", action="store_true",
                   help="salvar em formato longo (device, sensor, timestamp, value)")
    p.add_argument("--out", type=Path, default=DEFAULT_OUT, help="diretório de saída")
    return p.parse_args()


def _to_long(df: pd.DataFrame, device: str) -> pd.DataFrame:
    """Converte o formato largo em (timestamp, device, sensor, unidade, valor)."""

    long = df.reset_index().melt(
        id_vars="timestamp", var_name="sensor", value_name="value"
    )
    long.insert(1, "device", device)
    long["unit"] = long["sensor"].map(lambda k: VARIABLES_BY_KEY[k].unit)
    return long.sort_values(["timestamp", "sensor"]).reset_index(drop=True)


def main() -> None:
    args = parse_args()
    n = max(1, int(round(args.days * 86400 / args.freq)))
    args.out.mkdir(parents=True, exist_ok=True)
    start = datetime(2025, 1, 1, 0, 0, 0, tzinfo=UTC)

    print(
        f"Simulando {len(args.devices)} dispositivo(s) | {args.days} dia(s) | "
        f"{n} amostras/dispositivo a cada {args.freq:.0f}s "
        f"(variáveis: {', '.join(VARIABLE_KEYS)})"
    )

    for i, device in enumerate(args.devices):
        result = generate_dataframe(
            n=n,
            freq_seconds=args.freq,
            seed=args.seed + i,  # cada dispositivo tem sensores independentes
            missing_prob=args.missing_prob,
            spike_prob=args.spike_prob,
            start=start,
            with_truth=args.truth,
        )
        raw, truth = result if args.truth else (result, None)

        if args.long:
            raw_out = args.out / f"{device}_long.csv"
            _to_long(raw, device).to_csv(raw_out, index=False)
        else:
            raw_out = args.out / f"{device}.csv"
            raw.to_csv(raw_out)

        missing = int(raw.isna().sum().sum())
        print(
            f"  [{device}] {len(raw)} leituras -> {raw_out} "
            f"({missing} lacunas; {raw.shape[1]} sensores)"
        )

        if truth is not None:
            truth_out = args.out / f"{device}_truth.csv"
            truth.to_csv(truth_out)
            print(f"  [{device}] sinal verdadeiro -> {truth_out}")

    print("Concluído.")


if __name__ == "__main__":
    main()
