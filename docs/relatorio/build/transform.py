"""Transforma RELATORIO_FINAL.md em um corpo Markdown pronto para o pandoc.

Saída: docs/relatorio/build/body.md — consumida tanto pela geração do .docx
quanto pela do .pdf. Mantém o conteúdo do relatório, mas:

  * remove o preâmbulo (título/metadados/sumário manual) — substituídos pela
    capa ABNT e pelo sumário automático do pandoc;
  * troca os diagramas C4 de .svg para .png (o ambiente não converte SVG);
  * substitui os blocos ``mermaid`` pelas figuras renderizadas em Matplotlib;
  * remove as regras horizontais e converte links internos/relativos em texto;
  * saneia glifos sem cobertura garantida na fonte serifada do PDF.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # docs/relatorio
SRC = ROOT / "RELATORIO_FINAL.md"
OUT = ROOT / "build" / "body.md"

text = SRC.read_text(encoding="utf-8")

# 1. Descarta o preâmbulo: capa/resumo/sumário vêm do front matter e do pandoc.
text = text[text.index("## 1. Visão geral"):]

# 2. Diagramas C4: usa as versões PNG já existentes.
text = text.replace(".svg)", ".png)")

# 3. Blocos mermaid -> figuras renderizadas (na ordem em que aparecem).
DIAGRAMS = iter(
    [
        ("diagramas/fluxo_dados.png", "Fluxo de dados e tópicos MQTT (raw/clean)."),
        ("diagramas/pipeline.png", "Etapas do pipeline de pré-processamento."),
        ("diagramas/arquitetura.png", "Arquitetura distribuída em camadas (edge, fog, cloud)."),
    ]
)
text = re.sub(
    r"```mermaid\n.*?\n```",
    lambda _m: "![{1}]({0})".format(*next(DIAGRAMS)),
    text,
    flags=re.DOTALL,
)

# 4. Remove regras horizontais (---) — desnecessárias entre seções numeradas.
text = re.sub(r"\n-{3,}\n", "\n", text)


# 5. Links internos/relativos viram texto puro; http(s) e imagens são mantidos.
def _delink(m: re.Match[str]) -> str:
    label, target = m.group(1), m.group(2)
    return m.group(0) if target.startswith(("http://", "https://")) else label


text = re.sub(r"(?<!\!)\[([^\]]+)\]\(([^)]+)\)", _delink, text)

# 6. Saneia glifos sem cobertura garantida em fontes serifadas (xelatex/PDF).
text = text.replace("✅ ", "").replace("✅", "")
for _i, _ch in enumerate("①②③④⑤", start=1):
    text = text.replace(_ch, str(_i))

# 7. Remove a numeração manual dos títulos (o pandoc renumera via --number-sections).
text = re.sub(r"(?m)^(#{2,4})\s+\d+(?:\.\d+)*\.?\s+", r"\1 ", text)

# 8. Quebra de página antes do texto (só no PDF/LaTeX; o .docx ignora o bloco).
text = "```{=latex}\n\\clearpage\n```\n\n" + text

OUT.write_text(text, encoding="utf-8")
print("ok:", OUT, f"({len(text)} chars)")
