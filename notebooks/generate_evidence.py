"""Gera as evidências do pré-processamento exigidas na seção 4.4 do projeto.

Produz, em ``docs/evidencias/``:

- ``dados_brutos.csv``      — amostra dos dados simulados (antes).
- ``dados_tratados.csv``    — mesma janela após o pipeline (depois).
- ``relatorio.md``          — análise descritiva do impacto (antes vs. depois).
- ``*.png``                 — gráficos comparativos por variável e o painel de
  redução de ruído / correção de outliers.

Tudo é reprodutível (semente fixa) e roda sem infraestrutura. Se já existir um
dataset gerado por ``scripts/generate_dataset.py`` (com sinal verdadeiro), ele é
reaproveitado; caso contrário, a simulação dos sensores é executada na hora:

    # opcional: gerar o dataset primeiro
    uv run python scripts/generate_dataset.py --truth
    # gerar as evidências (consome o dataset acima, se existir)
    uv run python notebooks/generate_evidence.py
"""

from __future__ import annotations

from pathlib import Path

import matplotlib
import pandas as pd

matplotlib.use("Agg")  # backend sem interface gráfica
import matplotlib.pyplot as plt  # noqa: E402
from greenhouse_common.models import VARIABLE_KEYS, VARIABLES, VARIABLES_BY_KEY  # noqa: E402
from greenhouse_common.pipeline import run_pipeline  # noqa: E402
from greenhouse_common.simulation import generate_dataframe  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "docs" / "evidencias"
RAW_DIR = ROOT / "data" / "raw"
DEVICE = "estufa-01"
N = 1440          # 24h a 1 amostra/min
SEED = 42


def _load_or_simulate() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Carrega o dataset gerado pelo script (se houver) ou simula na hora."""

    raw_csv = RAW_DIR / f"{DEVICE}.csv"
    truth_csv = RAW_DIR / f"{DEVICE}_truth.csv"
    if raw_csv.exists() and truth_csv.exists():
        print(f"Usando dataset gerado: {raw_csv}")
        raw = pd.read_csv(raw_csv, index_col="timestamp", parse_dates=["timestamp"])
        truth = pd.read_csv(truth_csv, index_col="timestamp", parse_dates=["timestamp"])
        return raw[list(VARIABLE_KEYS)], truth[list(VARIABLE_KEYS)]

    print("Nenhum dataset encontrado; simulando os sensores agora.")
    return generate_dataframe(n=N, freq_seconds=60, seed=SEED, with_truth=True)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    raw, truth = _load_or_simulate()
    cleaned, report = run_pipeline(raw)

    # ── Tabelas antes/depois ──
    raw.head(60).to_csv(OUT_DIR / "dados_brutos.csv")
    cleaned.head(60).to_csv(OUT_DIR / "dados_tratados.csv")

    _plot_overview(raw, cleaned, truth)
    _plot_per_variable(raw, cleaned)
    _write_report(raw, cleaned, truth, report)

    print(f"Evidências geradas em: {OUT_DIR}")
    print(
        f"Total de pontos corrigidos (lacunas + fora de faixa + outliers): "
        f"{report.total_corrected}"
    )


def _plot_overview(raw, cleaned, truth) -> None:
    """Painel com todas as variáveis: bruto vs. tratado."""

    fig, axes = plt.subplots(len(VARIABLES), 1, figsize=(11, 13), sharex=True)
    for ax, var in zip(axes, VARIABLES, strict=True):
        ax.plot(raw.index, raw[var.key], ".", ms=2.5, alpha=0.35,
                color="tab:red", label="bruto")
        ax.plot(cleaned.index, cleaned[var.key], "-", lw=1.4,
                color="tab:blue", label="tratado")
        ax.set_ylabel(f"{var.label}\n({var.unit})", fontsize=8)
        ax.grid(alpha=0.3)
        ax.legend(loc="upper right", fontsize=7)
    axes[0].set_title("Estufa inteligente — dados brutos vs. tratados (24h simuladas)")
    axes[-1].set_xlabel("tempo")
    fig.tight_layout()
    fig.savefig(OUT_DIR / "comparacao_geral.png", dpi=130)
    plt.close(fig)


def _plot_per_variable(raw, cleaned) -> None:
    """Foco na umidade do solo (variável de decisão da irrigação)."""

    key = "soil_moisture"
    var = VARIABLES_BY_KEY[key]
    fig, ax = plt.subplots(figsize=(11, 4.5))
    ax.plot(raw.index, raw[key], ".", ms=3, alpha=0.4, color="tab:red",
            label="bruto (ruído, outliers, lacunas)")
    ax.plot(cleaned.index, cleaned[key], "-", lw=1.8, color="tab:blue",
            label="tratado (média móvel)")
    ax.axhline(30, ls="--", color="orange", lw=1, label="limiar de irrigação (30%)")
    ax.set_title(f"{var.label} — impacto do pré-processamento")
    ax.set_ylabel(f"{var.label} ({var.unit})")
    ax.set_xlabel("tempo")
    ax.grid(alpha=0.3)
    ax.legend(loc="upper right", fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "umidade_solo.png", dpi=130)
    plt.close(fig)


def _write_report(raw, cleaned, truth, report) -> None:
    lines: list[str] = []
    lines.append("# Evidências do pré-processamento — Estufa Inteligente\n")
    lines.append(
        "Dados simulados de forma reprodutível "
        f"(semente={SEED}, n={report.n_rows} amostras, 1/min ≈ 24 h).\n"
    )
    lines.append(
        "O pipeline aplica, nesta ordem: **validação** de faixa física, "
        "**detecção de outliers** (filtro de Hampel), **imputação** por "
        "interpolação temporal e **filtragem de ruído** (média móvel).\n"
    )
    lines.append("```mermaid")
    lines.append("flowchart LR")
    lines.append('    RAW["Dados brutos"] --> V["1. Validação"]')
    lines.append('    V --> O["2. Outliers (Hampel)"]')
    lines.append('    O --> I["3. Imputação"]')
    lines.append('    I --> F["4. Filtragem"]')
    lines.append('    F --> CLEAN["Dados tratados"]')
    lines.append("```\n")

    lines.append("## 1. Impacto quantitativo por variável\n")
    lines.append(
        "| Variável | Faltantes (antes) | Fora de faixa | Outliers | "
        "Faltantes (depois) | Desvio-padrão antes | Desvio-padrão depois | Redução |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for var in VARIABLES:
        k = var.key
        sb = report.std_before[k]
        sa = report.std_after[k]
        red = (1 - sa / sb) * 100 if sb else 0.0
        lines.append(
            f"| {var.label} | {report.missing_before[k]} | "
            f"{report.out_of_range[k]} | {report.outliers[k]} | "
            f"{report.missing_after[k]} | {sb:.2f} | {sa:.2f} | {red:.1f}% |"
        )
    lines.append("")
    lines.append(
        f"**Total de pontos corrigidos:** {report.total_corrected} "
        "(lacunas + valores fora de faixa + outliers).\n"
    )

    # Erro contra o sinal verdadeiro (RMSE), evidenciando ganho de qualidade.
    lines.append("## 2. Aproximação ao sinal verdadeiro (RMSE vs. ground truth)\n")
    lines.append("| Variável | RMSE bruto | RMSE tratado | Melhora |")
    lines.append("|---|---:|---:|---:|")
    for var in VARIABLES:
        k = var.key
        rmse_raw = _rmse(raw[k], truth[k])
        rmse_clean = _rmse(cleaned[k], truth[k])
        improve = (1 - rmse_clean / rmse_raw) * 100 if rmse_raw else 0.0
        lines.append(
            f"| {var.label} | {rmse_raw:.2f} | {rmse_clean:.2f} | {improve:.1f}% |"
        )
    lines.append("")
    lines.append("## 3. Arquivos gerados\n")
    lines.append("- `dados_brutos.csv` / `dados_tratados.csv` — amostra antes/depois.")
    lines.append("- `comparacao_geral.png` — todas as variáveis (bruto vs. tratado).")
    lines.append("- `umidade_solo.png` — variável de decisão da irrigação.\n")

    (OUT_DIR / "relatorio.md").write_text("\n".join(lines), encoding="utf-8")


def _rmse(a, b) -> float:
    common = a.dropna().index.intersection(b.dropna().index)
    diff = (a.loc[common] - b.loc[common]) ** 2
    return float(diff.mean() ** 0.5)


if __name__ == "__main__":
    main()
