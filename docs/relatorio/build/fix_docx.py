"""Pós-processa o RELATORIO_FINAL.docx gerado pelo pandoc para deixá-lo em ordem ABNT.

  1. Formata as custom styles da capa/folha de rosto (centralização, recuo, espaçamento).
  2. Move o sumário (campo TOC, embrulhado em <w:sdt>) do topo do documento para a
     posição correta: depois do resumo/abstract e antes da primeira seção.
  3. Marca os campos para atualização automática ao abrir no Word (corrige a paginação
     do sumário, que muda ao reposicioná-lo).
"""

from __future__ import annotations

import re
import shutil
import sys
import zipfile
from pathlib import Path

# Aceita o caminho do .docx como argumento (default: RELATORIO_FINAL.docx).
SRC = (
    Path(sys.argv[1])
    if len(sys.argv) > 1
    else Path(__file__).resolve().parents[1] / "RELATORIO_FINAL.docx"
)

with zipfile.ZipFile(SRC) as z:
    items = {n: z.read(n) for n in z.namelist()}

doc = items["word/document.xml"].decode("utf-8")
sty = items["word/styles.xml"].decode("utf-8")
sett = items["word/settings.xml"].decode("utf-8")

# 1. Formatação das custom styles (espaçamento em twips; 567 twips = 1 cm).
STYLE_PPR = {
    "Capa": '<w:pPr><w:spacing w:before="80" w:after="80" w:line="240" w:lineRule="auto"/><w:jc w:val="center"/></w:pPr>',
    "CapaEspaco": '<w:pPr><w:spacing w:before="2600" w:after="80" w:line="240" w:lineRule="auto"/><w:jc w:val="center"/></w:pPr>',
    "CapaTitulo": '<w:pPr><w:spacing w:before="2600" w:after="120" w:line="240" w:lineRule="auto"/><w:jc w:val="center"/></w:pPr>',
    "CapaRodape": '<w:pPr><w:spacing w:before="2600" w:after="80" w:line="240" w:lineRule="auto"/><w:jc w:val="center"/></w:pPr>',
    "Natureza": '<w:pPr><w:spacing w:before="1400" w:after="80" w:line="240" w:lineRule="auto"/><w:ind w:left="4252"/><w:jc w:val="both"/></w:pPr>',
}
for sid, ppr in STYLE_PPR.items():
    pat = re.compile(r'(<w:style [^>]*w:styleId="' + sid + r'"[^>]*>.*?)(</w:style>)', re.DOTALL)
    sty, n = pat.subn(lambda m, ppr=ppr: m.group(1) + ppr + m.group(2), sty, count=1)
    assert n == 1, f"estilo {sid} não foi formatado"

# 2. Move o sumário (sdt) para antes da primeira seção (Heading1).
m = re.search(r"<w:sdt>.*?</w:sdt>", doc, re.DOTALL)
assert m, "sumário (sdt) não encontrado"
toc = m.group(0)
doc = doc[: m.start()] + doc[m.end():]

page_break = '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'
hm = re.search(r'<w:pStyle w:val="Heading1"\s*/>', doc)
assert hm, "primeira Heading1 não encontrada"
p_start = doc.rfind("<w:p", 0, hm.start())
assert p_start != -1, "início do parágrafo da 1a seção não encontrado"
doc = doc[:p_start] + toc + page_break + doc[p_start:]

# 3. Atualização automática de campos ao abrir (repagina o sumário).
if "<w:updateFields" not in sett:
    sett = re.sub(r"(<w:settings\b[^>]*>)", r'\1<w:updateFields w:val="true"/>', sett, count=1)

# 4. Propriedades do arquivo (título = nome do projeto; autor) — estavam vazias.
core = items["docProps/core.xml"].decode("utf-8")
TITULO = "Sistema IoT para Monitoramento e Automação de Irrigação em Estufa Inteligente"
AUTOR = "Claudio Ferreira Carneiro"
core = re.sub(r"<dc:title\s*/>|<dc:title>.*?</dc:title>", f"<dc:title>{TITULO}</dc:title>", core, count=1)
core = re.sub(r"<dc:creator\s*/>|<dc:creator>.*?</dc:creator>", f"<dc:creator>{AUTOR}</dc:creator>", core, count=1)

items["word/document.xml"] = doc.encode("utf-8")
items["word/styles.xml"] = sty.encode("utf-8")
items["word/settings.xml"] = sett.encode("utf-8")
items["docProps/core.xml"] = core.encode("utf-8")

tmp = SRC.with_suffix(".fixed.docx")
with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as out:
    for n, data in items.items():
        out.writestr(n, data)
shutil.move(str(tmp), str(SRC))
print("ok: docx reordenado e estilizado")
