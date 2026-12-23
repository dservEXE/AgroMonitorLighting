# -*- coding: utf-8 -*-
# Конвертация report_final.md в научно-технический отчёт DOCX (python-docx)
import os, re
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(BASE)
SRC = 'report_final.md'
OUT = 'Отчет_НТО_АгроМонитор_43-26-НЦМУ.docx'
lines = open(SRC, encoding='utf-8').read().split(chr(10))

doc = Document()
st = doc.styles['Normal']
st.font.name = 'Times New Roman'
st.font.size = Pt(12)
pf = st.paragraph_format
pf.space_after = Pt(6)
pf.line_spacing = 1.15

def add_runs(par, text):
    # жирный **x**, курсив *x*, код `x`
    parts = re.split(r'(\*\*.*?\*\*|`[^`]*`)', text)
    for p in parts:
        if not p:
            continue
        if p.startswith('**') and p.endswith('**'):
            r = par.add_run(p[2:-2]); r.bold = True
        elif p.startswith('`') and p.endswith('`'):
            r = par.add_run(p[1:-1]); r.font.name = 'Courier New'; r.font.size = Pt(11)
        else:
            par.add_run(p)

def add_image(path):
    cands = [os.path.normpath(os.path.join('report/appendix', path)), os.path.normpath(os.path.join('report', path)), path]
    path = next((c for c in cands if os.path.exists(c)), path)
    if os.path.exists(path):
        try:
            par = doc.add_paragraph(); par.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = par.add_run(); run.add_picture(path, width=Cm(15.5))
        except Exception as e:
            doc.add_paragraph('[изображение не вставлено: %s]' % os.path.basename(path))

i = 0
n = len(lines)
table_buf = []
in_code = False
code_buf = []
def flush_table():
    global table_buf
    if not table_buf:
        return
    rows = []
    for ln in table_buf:
        cells = [c.strip() for c in ln.strip().strip('|').split('|')]
        if all(re.fullmatch(r':?-{2,}:?', c) for c in cells):
            continue
        rows.append(cells)
    if not rows:
        table_buf = []; return
    nc = max(len(r) for r in rows)
    t = doc.add_table(rows=0, cols=nc)
    t.style = 'Table Grid'
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for ri, r in enumerate(rows):
        cells = t.add_row().cells
        for ci in range(nc):
            val = r[ci] if ci < len(r) else ''
            if ri == 0:
                cells[ci].paragraphs[0].add_run(val).bold = True
            else:
                cells[ci].paragraphs[0].add_run(val)
    doc.add_paragraph('')
    table_buf = []

while i < n:
    ln = lines[i]
    if ln.strip().startswith('```'):
        flush_table()
        in_code = not in_code
        if not in_code:
            for cl in code_buf:
                p = doc.add_paragraph(); r = p.add_run(cl); r.font.name = 'Courier New'; r.font.size = Pt(9)
                p.paragraph_format.space_after = Pt(0)
            code_buf = []
            doc.add_paragraph('')
        i += 1; continue
    if in_code:
        code_buf.append(ln); i += 1; continue
    if ln.strip().startswith('|') and '|' in ln.strip()[1:]:
        table_buf.append(ln); i += 1; continue
    flush_table()
    s = ln.rstrip()
    m = re.match(r'^(#{1,6})\s+(.*)$', s)
    if m:
        lvl = len(m.group(1))
        h = doc.add_heading(level=min(lvl, 3))
        add_runs(h, m.group(2))
        for rr in h.runs:
            rr.font.name = 'Times New Roman'; rr.font.color.rgb = RGBColor(0,0,0); rr.font.size = Pt(16 if lvl==1 else 14 if lvl==2 else 13)
        i += 1; continue
    im = re.match(r'^!\[([^\]]*)\]\(([^)]+)\)$', s)
    if im:
        add_image(im.group(2).strip())
        if im.group(1):
            cp = doc.add_paragraph(im.group(1)); cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for rr in cp.runs: rr.font.size = Pt(11); rr.italic = True
        i += 1; continue
    if s.strip() == '':
        i += 1; continue
    p = doc.add_paragraph()
    if re.match(r'^\s*(-|\d+\.)\s+', s):
        p.style = doc.styles['List Bullet'] if s.lstrip().startswith('-') else doc.styles['List Number']
        s = re.sub(r'^\s*(-|\d+\.)\s+', '', s)
    add_runs(p, s)
    i += 1
flush_table()

doc.save(OUT)
print('DOCX сохранён:', OUT)
