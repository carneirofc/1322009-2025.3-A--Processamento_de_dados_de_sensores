"""Gera as figuras (alta resolução) usadas no relatório final.

Diferente de ``generate_evidence.py`` (que produz as evidências mínimas da
seção 4.4), este script gera o conjunto **completo** de figuras técnicas do
relatório, reexecutando o pipeline estágio a estágio para evidenciar o efeito
de cada técnica:

    raw → validação → outliers (Hampel) → imputação → filtragem

Todas as figuras são reprodutíveis (semente fixa) e salvas em
``docs/relatorio/figuras/``. Execução::

    uv run python notebooks/generate_report_figures.py
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # backend sem interface gráfica

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from greenhouse_common.decision import decide_irrigation  # noqa: E402
from greenhouse_common.models import VARIABLES, VARIABLES_BY_KEY  # noqa: E402
from greenhouse_common.pipeline import (  # noqa: E402
    detect_outliers,
    filter_noise,
    impute_missing,
    validate_ranges,
)
from greenhouse_common.simulation import generate_dataframe  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "docs" / "relatorio" / "figuras"
SEED = 42
N = 1440          # 24 h a 1 amostra/min
FREQ = 60.0

# Paleta consistente em todo o relatório.
C_TRUTH = "#2e7d32"     # verde — sinal verdadeiro
C_RAW = "#c0392b"       # vermelho — leitura bruta
C_CLEAN = "#1565c0"     # azul — dado tratado
C_OUTLIER = "#e67e22"   # laranja — outlier detectado
C_KALMAN = "#7b1fa2"    # roxo — filtro de Kalman
C_IMPUTED = "#00897b"   # teal — ponto imputado
C_THRESH = "#ef6c00"    # limiar de irrigação


def _setup_style() -> None:
    plt.rcParams.update(
        {
            "figure.dpi": 120,
            "savefig.dpi": 150,
            "savefig.bbox": "tight",
            "font.size": 10,
            "axes.titlesize": 12,
            "axes.titleweight": "bold",
            "axes.labelsize": 9,
            "axes.grid": True,
            "grid.alpha": 0.25,
            "grid.linestyle": "--",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "legend.fontsize": 8,
            "legend.framealpha": 0.9,
        }
    )


# ──────────────────────────────────────────────────────────────────────────
# Dados + estágios do pipeline
# ──────────────────────────────────────────────────────────────────────────
class Stages:
    """Reexecuta o pipeline passo a passo e guarda os intermediários + máscaras."""

    def __init__(self) -> None:
        raw, truth = generate_dataframe(
            n=N, freq_seconds=FREQ, seed=SEED, with_truth=True
        )
        self.raw = raw
        self.truth = truth
        self.validated, self.oor_counts = validate_ranges(raw)
        self.no_out, self.outlier_counts = detect_outliers(self.validated)
        self.imputed = impute_missing(self.no_out)
        self.clean = filter_noise(self.imputed, method="moving_average")
        self.clean_kalman = filter_noise(self.imputed, method="kalman")

        self.hours = np.asarray(
            (raw.index - raw.index[0]).total_seconds()
        ) / 3600.0

    # máscaras por variável
    def missing(self, k: str) -> np.ndarray:
        return self.raw[k].isna().to_numpy()

    def out_of_range(self, k: str) -> np.ndarray:
        return (self.validated[k].isna() & self.raw[k].notna()).to_numpy()

    def outliers(self, k: str) -> np.ndarray:
        return (self.no_out[k].isna() & self.validated[k].notna()).to_numpy()

    def imputed_points(self, k: str) -> np.ndarray:
        return self.missing(k) | self.out_of_range(k) | self.outliers(k)


def _rmse(a: pd.Series, b: pd.Series) -> float:
    common = a.dropna().index.intersection(b.dropna().index)
    diff = (a.loc[common] - b.loc[common]) ** 2
    return float(diff.mean() ** 0.5)


def _hours_ticks(ax) -> None:
    ax.set_xlim(0, 24)
    ax.set_xticks(range(0, 25, 3))
    ax.set_xlabel("tempo (horas)")


# ──────────────────────────────────────────────────────────────────────────
# 02 — Degradação do sinal por um sensor
# ──────────────────────────────────────────────────────────────────────────
def fig_degradacao(s: Stages) -> None:
    k = "air_temperature"
    var = VARIABLES_BY_KEY[k]
    fig, ax = plt.subplots(figsize=(12, 4.6))

    gaps = s.missing(k)
    for h in s.hours[gaps]:
        ax.axvline(h, color="#90a4ae", alpha=0.12, lw=1.2, zorder=0)

    ax.plot(s.hours, s.truth[k].to_numpy(), color=C_TRUTH, lw=2.2,
            label="valor real do ambiente", zorder=2)
    ax.plot(s.hours, s.raw[k].to_numpy(), ".", color=C_RAW, ms=4.5, alpha=0.55,
            label="leitura do sensor (bruta)", zorder=3)

    ax.set_title(f"Modelo de sensor — {var.label}: ruído, viés, deriva, "
                 "spikes e lacunas degradam o sinal real")
    ax.set_ylabel(f"{var.label} ({var.unit})")
    _hours_ticks(ax)
    ax.legend(loc="upper left")
    ax.text(0.985, 0.04,
            f"{int(gaps.sum())} lacunas (linhas cinza) · "
            f"{int(s.outliers(k).sum())} outliers detectáveis",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=7.5,
            color="#555", bbox=dict(boxstyle="round,pad=0.3", fc="#fafafa",
                                    ec="#e0e0e0"))
    fig.savefig(OUT_DIR / "02_degradacao_sensor.png")
    plt.close(fig)


# ──────────────────────────────────────────────────────────────────────────
# 03 — Visão geral dos dados brutos (5 variáveis)
# ──────────────────────────────────────────────────────────────────────────
def fig_brutos(s: Stages) -> None:
    fig, axes = plt.subplots(len(VARIABLES), 1, figsize=(12, 12), sharex=True)
    for ax, var in zip(axes, VARIABLES, strict=True):
        ax.plot(s.hours, s.truth[var.key].to_numpy(), color=C_TRUTH, lw=1.4,
                alpha=0.7, label="real")
        ax.plot(s.hours, s.raw[var.key].to_numpy(), ".", color=C_RAW, ms=2.6,
                alpha=0.4, label="bruto")
        ax.set_ylabel(f"{var.label}\n({var.unit})", fontsize=8)
        ax.legend(loc="upper right", ncol=2)
    axes[0].set_title("Dados brutos simulados (24 h, 1 amostra/min) — "
                      "5 sensores com imperfeições realistas")
    _hours_ticks(axes[-1])
    fig.savefig(OUT_DIR / "03_dados_brutos.png")
    plt.close(fig)


# ──────────────────────────────────────────────────────────────────────────
# 04 — Pipeline estágio a estágio (figura central)
# ──────────────────────────────────────────────────────────────────────────
def fig_pipeline_estagios(s: Stages) -> None:
    k = "air_temperature"
    var = VARIABLES_BY_KEY[k]
    h = s.hours
    fig, axes = plt.subplots(5, 1, figsize=(12, 14), sharex=True)

    # (1) bruto
    ax = axes[0]
    ax.plot(h, s.raw[k].to_numpy(), ".", color=C_RAW, ms=4, alpha=0.6)
    ax.set_title("① Dado bruto — ruído + outliers + lacunas")
    ax.set_ylabel(var.unit)

    # (2) validação (faixa física)
    ax = axes[1]
    oor = s.out_of_range(k)
    ax.plot(h, s.validated[k].to_numpy(), ".", color=C_RAW, ms=4, alpha=0.6)
    if oor.any():
        ax.plot(h[oor], s.raw[k].to_numpy()[oor], "x", color="black", ms=9,
                mew=2, label=f"fora de faixa removido ({int(oor.sum())})")
        ax.legend(loc="upper left")
    ax.set_title("② Validação — valores fora da faixa física viram NaN")
    ax.set_ylabel(var.unit)

    # (3) outliers (Hampel)
    ax = axes[2]
    out = s.outliers(k)
    ax.plot(h, s.validated[k].to_numpy(), ".", color="#bbb", ms=3.5, alpha=0.7)
    ax.scatter(h[out], s.validated[k].to_numpy()[out], s=80, facecolors="none",
               edgecolors=C_OUTLIER, linewidths=1.8,
               label=f"outliers Hampel ({int(out.sum())})", zorder=5)
    ax.set_title("③ Detecção de outliers — filtro de Hampel (mediana móvel + MAD)")
    ax.set_ylabel(var.unit)
    ax.legend(loc="upper left")

    # (4) imputação
    ax = axes[3]
    imp = s.imputed_points(k)
    ax.plot(h, s.imputed[k].to_numpy(), "-", color=C_CLEAN, lw=1.0, alpha=0.5)
    ax.scatter(h[imp], s.imputed[k].to_numpy()[imp], s=18, color=C_IMPUTED,
               zorder=5, label=f"pontos imputados ({int(imp.sum())})")
    ax.set_title("④ Imputação — interpolação temporal preenche lacunas e outliers")
    ax.set_ylabel(var.unit)
    ax.legend(loc="upper left")

    # (5) filtragem vs verdade
    ax = axes[4]
    ax.plot(h, s.raw[k].to_numpy(), ".", color=C_RAW, ms=3, alpha=0.25,
            label="bruto")
    ax.plot(h, s.truth[k].to_numpy(), color=C_TRUTH, lw=2.2, ls="--",
            label="real")
    ax.plot(h, s.clean[k].to_numpy(), color=C_CLEAN, lw=1.9, label="tratado")
    rmse_r = _rmse(s.raw[k], s.truth[k])
    rmse_c = _rmse(s.clean[k], s.truth[k])
    ax.set_title(f"⑤ Filtragem (média móvel) — RMSE vs. real: "
                 f"{rmse_r:.2f} → {rmse_c:.2f} ({(1-rmse_c/rmse_r)*100:.0f}% melhor)")
    ax.set_ylabel(var.unit)
    ax.legend(loc="upper left", ncol=3)

    fig.suptitle(f"Pipeline de pré-processamento estágio a estágio — {var.label}",
                 fontsize=14, fontweight="bold", y=0.995)
    _hours_ticks(axes[-1])
    fig.tight_layout()
    fig.savefig(OUT_DIR / "04_pipeline_estagios.png")
    plt.close(fig)


# ──────────────────────────────────────────────────────────────────────────
# 05 — Detecção de outliers em duas variáveis
# ──────────────────────────────────────────────────────────────────────────
def fig_outliers(s: Stages) -> None:
    keys = ["air_temperature", "soil_moisture"]
    fig, axes = plt.subplots(2, 1, figsize=(12, 8), sharex=True)
    for ax, k in zip(axes, keys, strict=True):
        var = VARIABLES_BY_KEY[k]
        out = s.outliers(k)
        ax.plot(s.hours, s.truth[k].to_numpy(), color=C_TRUTH, lw=1.6,
                alpha=0.7, label="real")
        ax.plot(s.hours, s.validated[k].to_numpy(), ".", color="#9e9e9e",
                ms=3.2, alpha=0.6, label="leitura válida")
        ax.scatter(s.hours[out], s.validated[k].to_numpy()[out], s=70,
                   facecolors="none", edgecolors=C_OUTLIER, linewidths=1.8,
                   label=f"outlier ({int(out.sum())})", zorder=5)
        ax.set_ylabel(f"{var.label}\n({var.unit})", fontsize=8)
        ax.legend(loc="upper right", ncol=3)
    axes[0].set_title("Detecção de outliers pelo filtro de Hampel")
    _hours_ticks(axes[-1])
    fig.savefig(OUT_DIR / "05_outliers_hampel.png")
    plt.close(fig)


# ──────────────────────────────────────────────────────────────────────────
# 06 — Imputação (zoom em uma janela com lacunas)
# ──────────────────────────────────────────────────────────────────────────
def fig_imputacao(s: Stages) -> None:
    k = "air_humidity"
    var = VARIABLES_BY_KEY[k]
    lo, hi = 8.0, 12.0  # janela de 4 h
    win = (s.hours >= lo) & (s.hours <= hi)
    h = s.hours[win]
    fig, ax = plt.subplots(figsize=(12, 4.8))

    ax.plot(h, s.truth[k].to_numpy()[win], color=C_TRUTH, lw=2, ls="--",
            label="real")
    ax.plot(h, s.no_out[k].to_numpy()[win], "o", color=C_RAW, ms=5, alpha=0.6,
            label="leitura válida (pós-outliers)")
    ax.plot(h, s.imputed[k].to_numpy()[win], "-", color=C_CLEAN, lw=1.4,
            alpha=0.8, label="série imputada")
    imp = s.imputed_points(k) & win
    ax.scatter(s.hours[imp], s.imputed[k].to_numpy()[imp], s=55, color=C_IMPUTED,
               zorder=5, marker="D", label=f"valor imputado ({int(imp.sum())})")

    ax.set_title(f"Imputação por interpolação temporal — {var.label} (zoom 8–12 h)")
    ax.set_ylabel(f"{var.label} ({var.unit})")
    ax.set_xlabel("tempo (horas)")
    ax.set_xlim(lo, hi)
    ax.legend(loc="upper right", ncol=2)
    fig.savefig(OUT_DIR / "06_imputacao_zoom.png")
    plt.close(fig)


# ──────────────────────────────────────────────────────────────────────────
# 07 — Média móvel vs. Kalman
# ──────────────────────────────────────────────────────────────────────────
def fig_filtros(s: Stages) -> None:
    k = "air_temperature"
    var = VARIABLES_BY_KEY[k]
    lo, hi = 6.0, 14.0
    win = (s.hours >= lo) & (s.hours <= hi)
    h = s.hours[win]
    fig, ax = plt.subplots(figsize=(12, 5))

    ax.plot(h, s.imputed[k].to_numpy()[win], ".", color="#bdbdbd", ms=4,
            alpha=0.7, label="sinal imputado (ruidoso)")
    ax.plot(h, s.truth[k].to_numpy()[win], color=C_TRUTH, lw=2.2, ls="--",
            label="real")
    ax.plot(h, s.clean[k].to_numpy()[win], color=C_CLEAN, lw=2,
            label="média móvel (janela=5)")
    ax.plot(h, s.clean_kalman[k].to_numpy()[win], color=C_KALMAN, lw=2,
            label="filtro de Kalman 1D")

    rmse_ma = _rmse(s.clean[k], s.truth[k])
    rmse_k = _rmse(s.clean_kalman[k], s.truth[k])
    ax.set_title("Filtragem de ruído — média móvel vs. filtro de Kalman")
    ax.set_ylabel(f"{var.label} ({var.unit})")
    ax.set_xlabel("tempo (horas)")
    ax.set_xlim(lo, hi)
    ax.legend(loc="upper left", ncol=2)
    ax.text(0.985, 0.05,
            f"RMSE vs. real (24 h)\nmédia móvel: {rmse_ma:.3f}\n"
            f"Kalman: {rmse_k:.3f}",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=8,
            bbox=dict(boxstyle="round,pad=0.4", fc="#fafafa", ec="#e0e0e0"))
    fig.savefig(OUT_DIR / "07_filtros_ma_vs_kalman.png")
    plt.close(fig)


# ──────────────────────────────────────────────────────────────────────────
# 08 — Antes vs. depois (todas as variáveis)
# ──────────────────────────────────────────────────────────────────────────
def fig_antes_depois(s: Stages) -> None:
    fig, axes = plt.subplots(len(VARIABLES), 1, figsize=(12, 12), sharex=True)
    for ax, var in zip(axes, VARIABLES, strict=True):
        ax.plot(s.hours, s.raw[var.key].to_numpy(), ".", color=C_RAW, ms=2.6,
                alpha=0.32, label="bruto")
        ax.plot(s.hours, s.clean[var.key].to_numpy(), "-", color=C_CLEAN,
                lw=1.6, label="tratado")
        ax.set_ylabel(f"{var.label}\n({var.unit})", fontsize=8)
        ax.legend(loc="upper right", ncol=2)
    axes[0].set_title("Impacto do pré-processamento — bruto vs. tratado (24 h)")
    _hours_ticks(axes[-1])
    fig.savefig(OUT_DIR / "08_antes_depois_geral.png")
    plt.close(fig)


# ──────────────────────────────────────────────────────────────────────────
# 09 — Métricas: redução de ruído + ganho de acurácia
# ──────────────────────────────────────────────────────────────────────────
def fig_metricas(s: Stages) -> dict:
    labels = [v.label for v in VARIABLES]
    keys = [v.key for v in VARIABLES]
    std_red, rmse_imp, metrics = [], [], {}
    for k in keys:
        sb = float(s.raw[k].std(skipna=True))
        sa = float(s.clean[k].std(skipna=True))
        rr = _rmse(s.raw[k], s.truth[k])
        rc = _rmse(s.clean[k], s.truth[k])
        std_red.append((1 - sa / sb) * 100 if sb else 0.0)
        rmse_imp.append((1 - rc / rr) * 100 if rr else 0.0)
        metrics[k] = {"std_before": sb, "std_after": sa,
                      "rmse_raw": rr, "rmse_clean": rc}

    fig, (axl, axr) = plt.subplots(1, 2, figsize=(13, 5))
    y = np.arange(len(labels))

    axl.barh(y, std_red, color=C_CLEAN, alpha=0.85)
    axl.set_yticks(y, labels, fontsize=8)
    axl.set_xlabel("redução do desvio-padrão (%)")
    axl.set_title("Redução de ruído")
    axl.invert_yaxis()
    for i, v in enumerate(std_red):
        axl.text(v + 0.3, i, f"{v:.1f}%", va="center", fontsize=8)

    axr.barh(y, rmse_imp, color=C_TRUTH, alpha=0.85)
    axr.set_yticks(y, labels, fontsize=8)
    axr.set_xlabel("redução do RMSE vs. sinal real (%)")
    axr.set_title("Ganho de acurácia (proximidade do valor real)")
    axr.invert_yaxis()
    for i, v in enumerate(rmse_imp):
        axr.text(v + 0.8, i, f"{v:.1f}%", va="center", fontsize=8)

    fig.suptitle("Impacto quantitativo do pré-processamento",
                 fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(OUT_DIR / "09_metricas.png")
    plt.close(fig)
    return metrics


# ──────────────────────────────────────────────────────────────────────────
# 10 — Decisão de irrigação sobre a umidade do solo tratada
# ──────────────────────────────────────────────────────────────────────────
def _irrigation_mask(s: Stages) -> np.ndarray:
    c = s.clean
    mask = []
    for i in range(len(c)):
        on, _ = decide_irrigation(
            soil_moisture=float(c["soil_moisture"].iloc[i]),
            air_temperature=float(c["air_temperature"].iloc[i]),
            air_humidity=float(c["air_humidity"].iloc[i]),
        )
        mask.append(on)
    return np.asarray(mask)


def fig_irrigacao(s: Stages) -> None:
    k = "soil_moisture"
    h = s.hours
    mask = _irrigation_mask(s)
    fig, ax = plt.subplots(figsize=(12, 5))

    ax.fill_between(h, 0, 100, where=mask, color="#66bb6a", alpha=0.18,
                    step="mid", label="irrigação acionada")
    ax.plot(h, s.raw[k].to_numpy(), ".", color=C_RAW, ms=3, alpha=0.3,
            label="bruto")
    ax.plot(h, s.clean[k].to_numpy(), color=C_CLEAN, lw=2, label="tratado")
    ax.axhline(30, ls="--", color=C_THRESH, lw=1.4, label="limiar liga (30%)")
    ax.axhline(60, ls=":", color="#9e9e9e", lw=1.2, label="limiar desliga (60%)")

    ax.set_ylim(0, 100)
    ax.set_title("Decisão automatizada de irrigação sobre a umidade do solo tratada")
    ax.set_ylabel("Umidade do solo (%)")
    _hours_ticks(ax)
    ax.legend(loc="upper right", ncol=2)
    fig.savefig(OUT_DIR / "10_irrigacao.png")
    plt.close(fig)


# ──────────────────────────────────────────────────────────────────────────
# 11 — Painel estilo dashboard (visualização — 4.7)
# ──────────────────────────────────────────────────────────────────────────
def fig_dashboard(s: Stages) -> None:
    h = s.hours
    last = s.clean.iloc[-1]
    kpis = [
        ("Temp. ar", f"{last['air_temperature']:.1f}", "°C", "#ef5350"),
        ("Umid. ar", f"{last['air_humidity']:.0f}", "%", "#42a5f5"),
        ("Umid. solo", f"{last['soil_moisture']:.0f}", "%", "#66bb6a"),
        ("Luz", f"{last['luminosity']/1000:.0f}", "klux", "#ffca28"),
    ]
    with plt.style.context("dark_background"):
        fig = plt.figure(figsize=(13, 8))
        gs = fig.add_gridspec(3, 4, height_ratios=[0.8, 1.3, 1.3], hspace=0.45,
                              wspace=0.3)

        # linha de KPIs
        for i, (name, val, unit, color) in enumerate(kpis):
            axk = fig.add_subplot(gs[0, i])
            axk.axis("off")
            axk.add_patch(Rectangle((0.02, 0.05), 0.96, 0.9, transform=axk.transAxes,
                                    facecolor="#1e1e1e", edgecolor=color, lw=2))
            axk.text(0.5, 0.62, val, transform=axk.transAxes, ha="center",
                     va="center", fontsize=26, fontweight="bold", color=color)
            axk.text(0.5, 0.30, f"{name} ({unit})", transform=axk.transAxes,
                     ha="center", va="center", fontsize=10, color="#bbb")

        # umidade do solo + irrigação
        ax1 = fig.add_subplot(gs[1, :])
        mask = _irrigation_mask(s)
        ax1.fill_between(h, 0, 100, where=mask, color="#66bb6a", alpha=0.2,
                         step="mid", label="irrigação")
        ax1.plot(h, s.clean["soil_moisture"].to_numpy(), color="#66bb6a", lw=2)
        ax1.axhline(30, ls="--", color="#ffa726", lw=1)
        ax1.set_ylim(0, 100)
        ax1.set_ylabel("Umidade solo (%)")
        ax1.set_title("Umidade do solo & irrigação (tratado)", fontsize=11)
        ax1.set_xlim(0, 24)
        ax1.set_xticks(range(0, 25, 3))
        ax1.grid(alpha=0.2)
        ax1.legend(loc="upper right", fontsize=8)

        # temperatura/umidade do ar (eixo duplo)
        ax2 = fig.add_subplot(gs[2, :2])
        ax2.plot(h, s.clean["air_temperature"].to_numpy(), color="#ef5350", lw=1.8)
        ax2.set_ylabel("Temp. ar (°C)", color="#ef5350")
        ax2.tick_params(axis="y", labelcolor="#ef5350")
        ax2b = ax2.twinx()
        ax2b.plot(h, s.clean["air_humidity"].to_numpy(), color="#42a5f5", lw=1.8)
        ax2b.set_ylabel("Umid. ar (%)", color="#42a5f5")
        ax2b.tick_params(axis="y", labelcolor="#42a5f5")
        ax2b.grid(False)
        ax2.set_title("Clima (tratado)", fontsize=11)
        ax2.set_xlim(0, 24)
        ax2.set_xticks(range(0, 25, 6))
        ax2.grid(alpha=0.2)

        # luminosidade
        ax3 = fig.add_subplot(gs[2, 2:])
        ax3.fill_between(h, 0, s.clean["luminosity"].to_numpy() / 1000,
                         color="#ffca28", alpha=0.4)
        ax3.plot(h, s.clean["luminosity"].to_numpy() / 1000, color="#ffca28", lw=1.5)
        ax3.set_ylabel("Luminosidade (klux)")
        ax3.set_title("Luz (tratado)", fontsize=11)
        ax3.set_xlim(0, 24)
        ax3.set_xticks(range(0, 25, 6))
        ax3.grid(alpha=0.2)

        fig.suptitle("Estufa Inteligente — painel de monitoramento (dados simulados, 24 h)",
                     fontsize=14, fontweight="bold")
        fig.savefig(OUT_DIR / "11_dashboard.png", facecolor=fig.get_facecolor())
        plt.close(fig)


def main() -> None:
    _setup_style()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    s = Stages()

    fig_degradacao(s)
    fig_brutos(s)
    fig_pipeline_estagios(s)
    fig_outliers(s)
    fig_imputacao(s)
    fig_filtros(s)
    fig_antes_depois(s)
    metrics = fig_metricas(s)
    fig_irrigacao(s)
    fig_dashboard(s)

    # resumo numérico para citar no relatório
    summary = {
        "n_rows": int(len(s.raw)),
        "missing_total": int(s.raw.isna().sum().sum()),
        "out_of_range_total": int(sum(s.oor_counts.values())),
        "outliers_total": int(sum(s.outlier_counts.values())),
        "irrigation_on_frac": float(_irrigation_mask(s).mean()),
        "metrics": metrics,
    }
    (OUT_DIR / "metrics.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    n_figs = len(list(OUT_DIR.glob("*.png")))
    print(f"{n_figs} figuras geradas em: {OUT_DIR}")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
