"""Renderiza, com Matplotlib, os três diagramas de fluxo do relatório final.

Substitui os blocos ``mermaid`` do RELATORIO_FINAL.md por imagens PNG, já que o
ambiente de build não dispõe de um renderizador de Mermaid/Graphviz. As figuras
geradas servem tanto para a versão .docx quanto para a .pdf.

Uso:
    uv run --no-project --with matplotlib python docs/relatorio/diagramas/render_diagramas.py
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

OUT = Path(__file__).parent

# Paleta alinhada aos diagramas C4 (edge=azul, fog=amarelo, cloud=verde).
EDGE = ("#DAE8FC", "#6C8EBF")
FOG = ("#FFF2CC", "#D6B656")
CLOUD = ("#D5E8D4", "#82B366")
DB = ("#D5E8D4", "#82B366")
NEUTRAL = ("#F2F2F2", "#999999")
BLUE = ("#DAE8FC", "#6C8EBF")


def box(ax, cx, cy, w, h, text, fc_ec, *, fontsize=10):
    fc, ec = fc_ec
    patch = FancyBboxPatch(
        (cx - w / 2, cy - h / 2), w, h,
        boxstyle="round,pad=0.02,rounding_size=0.12",
        linewidth=1.6, edgecolor=ec, facecolor=fc, zorder=3,
    )
    ax.add_patch(patch)
    ax.text(cx, cy, text, ha="center", va="center", fontsize=fontsize,
            zorder=4, color="#1a1a1a")
    patch.center = (cx, cy)
    return patch


def arrow(ax, a, b, label="", *, dashed=False, rad=0.0, label_dy=0.18, fontsize=8):
    style = (0, (5, 4)) if dashed else "solid"
    ar = FancyArrowPatch(
        a.center, b.center, patchA=a, patchB=b,
        arrowstyle="-|>", mutation_scale=14, linewidth=1.4,
        linestyle=style, color="#555555",
        connectionstyle=f"arc3,rad={rad}", shrinkA=2, shrinkB=2, zorder=2,
    )
    ax.add_patch(ar)
    if label:
        mx = (a.center[0] + b.center[0]) / 2
        my = (a.center[1] + b.center[1]) / 2 + label_dy + rad * 1.2
        ax.text(mx, my, label, ha="center", va="center", fontsize=fontsize,
                color="#333333", zorder=5,
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.85))


def finish(fig, ax, xlim, ylim, name):
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.tight_layout(pad=0.2)
    path = OUT / name
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("ok:", path.relative_to(OUT.parents[2]))


def diagrama_fluxo_dados():
    fig, ax = plt.subplots(figsize=(8.6, 3.0))
    sim = box(ax, 1.4, 2.0, 2.0, 0.9, "simulator\n(edge)", EDGE)
    mqtt = box(ax, 4.6, 2.0, 2.0, 0.9, "Mosquitto\n(broker MQTT)", FOG)
    pre = box(ax, 7.8, 2.0, 2.0, 0.9, "preprocessor\n(fog)", FOG)
    inf = box(ax, 7.8, 0.4, 2.0, 0.8, "InfluxDB", DB)
    arrow(ax, sim, mqtt, "greenhouse/estufa-01/raw\n(QoS 1)", rad=0.0, label_dy=0.42)
    arrow(ax, mqtt, pre, "greenhouse/+/raw", rad=-0.28, label_dy=0.96)
    arrow(ax, pre, mqtt, "greenhouse/estufa-01/clean", dashed=True, rad=-0.28, label_dy=-0.28)
    arrow(ax, pre, inf, "grava", rad=0.0, label_dy=0.0)
    finish(fig, ax, (0.2, 9.0), (-0.2, 2.9), "fluxo_dados.png")


def diagrama_pipeline():
    fig, ax = plt.subplots(figsize=(11.5, 2.0))
    labels = [
        ("Dados brutos\n(ruído, lacunas,\noutliers)", NEUTRAL),
        ("1. Validação\n(faixa física)", BLUE),
        ("2. Outliers\n(Hampel)", BLUE),
        ("3. Imputação\n(interpolação\ntemporal)", BLUE),
        ("4. Filtragem\n(média móvel /\nKalman)", BLUE),
        ("Dados\ntratados", NEUTRAL),
    ]
    boxes = []
    x = 1.1
    for text, color in labels:
        boxes.append(box(ax, x, 1.0, 1.8, 1.3, text, color, fontsize=9))
        x += 2.0
    for a, b in zip(boxes, boxes[1:]):
        arrow(ax, a, b, "")
    finish(fig, ax, (0.0, x - 0.1), (0.2, 1.8), "pipeline.png")


def diagrama_arquitetura():
    fig, ax = plt.subplots(figsize=(9.6, 4.2))
    bands = [(0.0, 3.0, "EDGE", EDGE), (3.0, 6.6, "FOG", FOG), (6.6, 10.0, "CLOUD", CLOUD)]
    for x0, x1, name, (fc, ec) in bands:
        ax.add_patch(FancyBboxPatch(
            (x0 + 0.1, 0.2), (x1 - x0) - 0.2, 4.0,
            boxstyle="round,pad=0.02,rounding_size=0.05",
            linewidth=1.2, edgecolor=ec, facecolor=fc, alpha=0.25, zorder=0))
        ax.text((x0 + x1) / 2, 3.95, name, ha="center", va="center",
                fontsize=11, color=ec, fontweight="bold", zorder=1)
    sim = box(ax, 1.5, 2.1, 1.9, 0.9, "simulator", EDGE)
    mqtt = box(ax, 4.8, 3.0, 1.9, 0.8, "Mosquitto", FOG)
    pre = box(ax, 4.8, 1.2, 1.9, 0.8, "preprocessor", FOG)
    inf = box(ax, 8.3, 3.2, 2.0, 0.8, "InfluxDB", DB)
    api = box(ax, 8.3, 2.0, 2.0, 0.8, "FastAPI", CLOUD)
    graf = box(ax, 8.3, 0.8, 2.0, 0.8, "Grafana", CLOUD)
    arrow(ax, sim, mqtt, "")
    arrow(ax, mqtt, pre, "")
    arrow(ax, pre, inf, "")
    arrow(ax, pre, mqtt, "clean", dashed=True, rad=0.45, label_dy=0.0, fontsize=7)
    arrow(ax, inf, api, "")
    arrow(ax, inf, graf, "")
    finish(fig, ax, (0.0, 10.0), (0.0, 4.4), "arquitetura.png")


if __name__ == "__main__":
    diagrama_fluxo_dados()
    diagrama_pipeline()
    diagrama_arquitetura()
