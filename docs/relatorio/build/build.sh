#!/usr/bin/env bash
# Gera RELATORIO_FINAL.pdf e RELATORIO_FINAL.docx (ABNT) a partir de RELATORIO_FINAL.md.
#
# Requisitos: pandoc, xelatex (MiKTeX/TeX Live) e uv (para os scripts Python).
# Uso: bash docs/relatorio/build/build.sh
set -euo pipefail
cd "$(dirname "$0")/.."   # -> docs/relatorio

# 1. Diagramas de fluxo (Matplotlib, substituem os blocos mermaid) e corpo transformado.
uv run --no-project --with matplotlib python diagramas/render_diagramas.py
uv run --no-project python build/transform.py

# 2. PDF — ABNT via xelatex (capa/folha de rosto/resumo/abstract em build/front.tex).
pandoc build/body.md -o RELATORIO_FINAL.pdf \
  --pdf-engine=xelatex \
  --shift-heading-level-by=-1 --number-sections \
  --toc --toc-depth=2 \
  -V documentclass=article \
  -V geometry="a4paper,left=3cm,right=2cm,top=3cm,bottom=2cm" \
  -V fontsize=12pt -V linestretch=1.5 \
  -V mainfont="Times New Roman" -V monofont="Consolas" \
  -V lang=pt-BR \
  -V title-meta="Sistema IoT para Monitoramento e Automação de Irrigação em Estufa Inteligente" \
  -V author-meta="Claudio Ferreira Carneiro" \
  -V colorlinks=true -V linkcolor=black -V toccolor=black -V urlcolor=blue \
  --include-in-header=build/header.tex \
  --include-before-body=build/front.tex \
  --citeproc --csl=build/abnt.csl --bibliography=build/references.bib \
  --syntax-highlighting=tango

# 3. DOCX — usa o escopo como referência de estilos; depois reordena o sumário (ABNT).
pandoc build/front_docx.md build/body.md -o RELATORIO_FINAL.docx \
  --reference-doc=../Tema_Escopo_Projeto_Integrador.docx \
  --shift-heading-level-by=-1 --number-sections \
  --toc --toc-depth=2 -M toc-title=SUMÁRIO \
  --citeproc --csl=build/abnt.csl --bibliography=build/references.bib \
  --syntax-highlighting=tango
uv run --no-project python build/fix_docx.py

echo "OK -> docs/relatorio/RELATORIO_FINAL.pdf e RELATORIO_FINAL.docx"
