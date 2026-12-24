# -*- coding: utf-8 -*-
# Сборка отчёта НИР в DOCX по ГОСТ 7.32-2017 (TNR 14, полуторный, поля 30/15/20/20).
# Двухпроходный режим: --pass1 без номеров страниц в содержании, --pass2 с номерами из gost_report/_pages.json
import json, os, re, sys
from docx import Document
from docx.shared import Pt, Cm, Mm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.section import WD_SECTION
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(BASE)
G = 'gost_report'
OUT = 'Отчет_НИР_43-26-НЦМУ_ГОСТ.docx'
PASS2 = '--pass2' in sys.argv
pages = json.load(open(os.path.join(G, '_pages.json'), encoding='utf-8')) if PASS2 else {}
REPORT_PAGES = pages.get('_total', 45)

doc = Document()
sec = doc.sections[0]
sec.page_height = Mm(297); sec.page_width = Mm(210)
sec.left_margin = Mm(30); sec.right_margin = Mm(15); sec.top_margin = Mm(20); sec.bottom_margin = Mm(20)

st = doc.styles['Normal']
st.font.name = 'Times New Roman'; st.font.size = Pt(14)
st.element.rPr.rFonts.set(qn('w:eastAsia'), 'Times New Roman')
st.paragraph_format.line_spacing = 1.5
st.paragraph_format.space_after = Pt(0)
st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

def par(text='', size=14, bold=False, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=0, italic=False, first_indent=None):
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_after = Pt(space_after)
    if first_indent is not None:
        p.paragraph_format.first_line_indent = Cm(first_indent)
    if text:
        r = p.add_run(text); r.bold = bold; r.italic = italic; r.font.name = 'Times New Roman'; r.font.size = Pt(size)
    return p

def add_page_number_footer(sec):
    p = sec.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    f1 = OxmlElement('w:fldChar'); f1.set(qn('w:fldCharType'), 'begin')
    it = OxmlElement('w:instrText'); it.set(qn('xml:space'), 'preserve'); it.text = 'PAGE'
    f2 = OxmlElement('w:fldChar'); f2.set(qn('w:fldCharType'), 'end')
    run._r.append(f1); run._r.append(it); run._r.append(f2)
    run.font.size = Pt(12); run.font.name = 'Times New Roman'

# ============================== ТИТУЛЬНЫЙ ЛИСТ ==============================
def title_page():
    par('МИНИСТЕРСТВО НАУКИ И ВЫСШЕГО ОБРАЗОВАНИЯ', 12, align=WD_ALIGN_PARAGRAPH.CENTER)
    par('РОССИЙСКОЙ ФЕДЕРАЦИИ', 12, align=WD_ALIGN_PARAGRAPH.CENTER)
    par('ФЕДЕРАЛЬНОЕ ГОСУДАРСТВЕННОЕ БЮДЖЕТНОЕ ОБРАЗОВАТЕЛЬНОЕ', 12, align=WD_ALIGN_PARAGRAPH.CENTER)
    par('УЧРЕЖДЕНИЕ ВЫСШЕГО ОБРАЗОВАНИЯ', 12, align=WD_ALIGN_PARAGRAPH.CENTER)
    par('«ДОНСКОЙ ГОСУДАРСТВЕННЫЙ ТЕХНИЧЕСКИЙ УНИВЕРСИТЕТ»', 14, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    par('(ДГТУ)', 12, align=WD_ALIGN_PARAGRAPH.CENTER)
    par('', 12)
    par('УДК 004.932:636.4', 14, align=WD_ALIGN_PARAGRAPH.LEFT)
    par('Рег. № НИОКТР __________________', 14, align=WD_ALIGN_PARAGRAPH.LEFT)
    par('', 12)
    par('ОТЧЕТ', 20, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=6)
    par('О НАУЧНО-ИССЛЕДОВАТЕЛЬСКОЙ РАБОТЕ', 16, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=12)
    par('по договору № 43-26-НЦМУ от 14 декабря 2026 г.', 14, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=12)
    par('по теме', 14, align=WD_ALIGN_PARAGRAPH.CENTER)
    par('«Разработка программного обеспечения адаптивного управления освещением для повышения качества распознавания объектов в роботизированных системах мониторинга сельскохозяйственных животных»', 14, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=12)
    par('Заказчик — ООО «АгроМонитор»', 14, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=24)
    par('Руководитель НИР,', 14, align=WD_ALIGN_PARAGRAPH.LEFT)
    par('к.т.н.			_____________		И.И. Наумов', 14, align=WD_ALIGN_PARAGRAPH.LEFT, space_after=24)
    par('Ростов-на-Дону', 14, align=WD_ALIGN_PARAGRAPH.CENTER)
    par('2026', 14, align=WD_ALIGN_PARAGRAPH.CENTER)

title_page()
# раздел 2 (нумерация со страницы 2, титульник без номера)
sec2 = doc.add_section(WD_SECTION.NEW_PAGE)
sec2.page_height = Mm(297); sec2.page_width = Mm(210)
sec2.left_margin = Mm(30); sec2.right_margin = Mm(15); sec2.top_margin = Mm(20); sec2.bottom_margin = Mm(20)
pg = OxmlElement('w:pgNumType'); pg.set(qn('w:start'), '2'); sec2._sectPr.append(pg)
add_page_number_footer(sec2)

# ====================== СПИСОК ОСНОВНЫХ ИСПОЛНИТЕЛЕЙ ======================
par('СПИСОК ОСНОВНЫХ ИСПОЛНИТЕЛЕЙ', 16, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=12)
t = doc.add_table(rows=4, cols=3)
t.style = 'Table Grid'; t.alignment = WD_TABLE_ALIGNMENT.CENTER
rows = [
    ('Руководитель проекта, к.т.н.', 'И. И. Наумов\n_________________ подпись «___» ______ 20___ г.', 'разделы 1–3, общее руководство'),
    ('Основной исполнитель', 'О. А. Родимов\n_________________ подпись «___» ______ 20___ г.', 'разделы 1–3'),
    ('__________________ должность, степень', '_____________________ инициалы, фамилия\n_________________ подпись «___» ______ 20___ г.', '________________ разделы отчета'),
    ('__________________ должность, степень', '_____________________ инициалы, фамилия\n_________________ подпись «___» ______ 20___ г.', '________________ разделы отчета'),
]
for i, (a, b, c) in enumerate(rows):
    cells = t.rows[i].cells
    vals = (a, b, c)
    for j, txt in enumerate(vals):
        p = cells[j].paragraphs[0]
        for k, line in enumerate(txt.split(chr(10))):
            pp = p if k == 0 else cells[j].add_paragraph()
            r = pp.add_run(line); r.font.name = 'Times New Roman'; r.font.size = Pt(13)
doc.add_page_break()

# ====================== РЕФЕРАТ ======================
def build_referat():
    par('РЕФЕРАТ', 16, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=12)
    par('Отчет содержит %d с., 12 рисунков, 16 таблиц, 35 источников, 4 приложения.' % REPORT_PAGES, first_indent=1.25)
    par('АДАПТИВНОЕ ОСВЕЩЕНИЕ, RGB-КАМЕРА, МОНИТОРИНГ СЕЛЬСКОХОЗЯЙСТВЕННЫХ ЖИВОТНЫХ, КОНТРАСТ ИЗОБРАЖЕНИЯ, ОБНАРУЖЕНИЕ ЖИВОТНЫХ, УПРАВЛЕНИЕ ПОДСВЕТКОЙ', first_indent=1.25, space_after=8)
    par('Объект исследования — подсветка сенсорного модуля роботизированной системы мониторинга сельскохозяйственных животных «АгроМонитор».', first_indent=1.25)
    par('Предмет исследования — влияние интенсивности подсветки на различимость контуров животных и качество их обнаружения на кадрах RGB-камеры при слабом и неравномерном фоновом освещении.', first_indent=1.25)
    par('Цель работы — разработать программное обеспечение, регулирующее интенсивность подсветки по изображениям RGB-камеры, и оценить влияние регулирования на обнаружение отдельных животных в кадре.', first_indent=1.25)
    par('Методы исследования — обработка изображений (яркостная компонента Y = 0,299R + 0,587G + 0,114B, контраст, доля пересвеченных участков), оптимизационный выбор уровня подсветки по индивидуальным интервалам допустимых уровней, плавные профили нарастания яркости, имитационное моделирование замкнутого контура и сравнительная проверка режимов подсветки.', first_indent=1.25)
    par('Основные результаты — программный модуль адаптивного управления подсветкой agrolight v0.2.2 (ручной и автоматический режимы, пределы регулирования, журнал времени, показателей и команд); в имитационном прогоне при слабом равномерном освещении адаптивный режим повысил полноту обнаружения с 0,7467 до 0,8733 (+12,7 п.п.) при незначительном изменении точности, при неравномерном освещении — с 0,7333 до 0,7600 (+2,7 п.п.).', first_indent=1.25)
    par('Рекомендации по применению — тёплый белый свет 3000 К для первого образца, пределы автоматики до 0,8 максимальной мощности (сценарно), интерфейс USB-Serial до контроллера, частота ШИМ подбирается по фактическим параметрам камеры, натурные серии по пп. 5.2–5.4 ТЗ после выезда на площадку.', first_indent=1.25)

build_referat()
doc.add_page_break()

# ====================== СОДЕРЖАНИЕ ======================
par('СОДЕРЖАНИЕ', 16, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=12)
toc_items = [
    ('ВВЕДЕНИЕ', 'ВВЕДЕНИЕ'),
    ('1 Научно-аналитический обзор', '1 Научно-аналитический обзор'),
    ('2 Техническая реализация и разработка программного обеспечения адаптивного управления освещением', '2 Техническая реализация'),
    ('3 Экспериментальная проверка', '3 Экспериментальная проверка'),
    ('ЗАКЛЮЧЕНИЕ', 'ЗАКЛЮЧЕНИЕ'),
    ('СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ', 'СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ'),
    ('ПРИЛОЖЕНИЕ А Протокол экспериментальной проверки', 'ПРИЛОЖЕНИЕ А'),
    ('ПРИЛОЖЕНИЕ Б Покадровые данные', 'ПРИЛОЖЕНИЕ Б'),
    ('ПРИЛОЖЕНИЕ В Примеры размеченных кадров', 'ПРИЛОЖЕНИЕ В'),
    ('ПРИЛОЖЕНИЕ Г Исходный код модуля', 'ПРИЛОЖЕНИЕ Г'),
    ('ПРИЛОЖЕНИЕ Д Фотоматериалы комплекса', 'ПРИЛОЖЕНИЕ Д'),
]
for title, key in toc_items:
    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.tab_stops.add_tab_stop(Cm(15.5), 2)  # right-aligned tab
    r = p.add_run(title); r.font.name = 'Times New Roman'; r.font.size = Pt(14)
    r2 = p.add_run('\t'); r2.font.size = Pt(14)
    pageno = pages.get(key, '')
    r3 = p.add_run(str(pageno)); r3.font.name = 'Times New Roman'; r3.font.size = Pt(14)
doc.add_page_break()

# ====================== ОСНОВНАЯ ЧАСТЬ (из markdown) ======================
def add_runs(par_, text):
    parts = re.split(r'(\*\*.*?\*\*|`[^`]*`)', text)
    for p in parts:
        if not p:
            continue
        if p.startswith('**') and p.endswith('**'):
            r = par_.add_run(p[2:-2]); r.bold = True
        elif p.startswith('`') and p.endswith('`'):
            r = par_.add_run(p[1:-1]); r.font.name = 'Courier New'; r.font.size = Pt(11)
        else:
            par_.add_run(p)
    for r in par_.runs:
        r.font.name = 'Times New Roman' if r.font.name != 'Courier New' else 'Courier New'

def add_image_md(path):
    cands = [os.path.normpath(os.path.join(G, path)), path]
    path = next((c for c in cands if os.path.exists(c)), path)
    if os.path.exists(path):
        try:
            p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run(); run.add_picture(path, width=Cm(14.5))
        except Exception as e:
            doc.add_paragraph('[изображение не вставлено: %s]' % os.path.basename(path))

def convert_md(fname, h1_new_page=True):
    lines = open(os.path.join(G, fname), encoding='utf-8').read().split(chr(10))
    i = 0; n = len(lines); table_buf = []; in_code = False; code_buf = []
    def flush_table():
        nonlocal table_buf
        if not table_buf:
            return
        rows = []
        for ln in table_buf:
            cells = [c.strip() for c in ln.strip().strip('|').split('|')]
            if all(re.fullmatch(r':?-{2,}:?', c) for c in cells):
                continue
            rows.append(cells)
        if rows:
            nc = max(len(r) for r in rows)
            t = doc.add_table(rows=0, cols=nc)
            t.style = 'Table Grid'; t.alignment = WD_TABLE_ALIGNMENT.CENTER
            for ri, r in enumerate(rows):
                cells = t.add_row().cells
                for ci in range(nc):
                    val = r[ci] if ci < len(r) else ''
                    rr = cells[ci].paragraphs[0].add_run(val)
                    rr.font.name = 'Times New Roman'; rr.font.size = Pt(11)
                    if ri == 0:
                        rr.bold = True
            doc.add_paragraph('')
        table_buf = []
    while i < n:
        ln = lines[i]
        if ln.strip().startswith('```'):
            flush_table()
            in_code = not in_code
            if not in_code:
                for cl in code_buf:
                    p = doc.add_paragraph(); r = p.add_run(cl); r.font.name = 'Courier New'; r.font.size = Pt(9.5)
                    p.paragraph_format.space_after = Pt(0); p.paragraph_format.line_spacing = 1.0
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
            if lvl == 1:
                if h1_new_page:
                    doc.add_page_break()
                p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.space_after = Pt(12)
                r = p.add_run(m.group(2).upper()); r.bold = True; r.font.name = 'Times New Roman'; r.font.size = Pt(14)
            elif lvl == 2:
                p = doc.add_paragraph(); p.paragraph_format.space_before = Pt(12); p.paragraph_format.space_after = Pt(6)
                r = p.add_run(m.group(2)); r.bold = True; r.font.name = 'Times New Roman'; r.font.size = Pt(14)
            else:
                p = doc.add_paragraph(); p.paragraph_format.space_after = Pt(6)
                r = p.add_run(m.group(2)); r.bold = True; r.italic = True; r.font.name = 'Times New Roman'; r.font.size = Pt(14)
            i += 1; continue
        im = re.match(r'^!\[([^\]]*)\]\(([^)]+)\)$', s)
        if im:
            add_image_md(im.group(2).strip())
            if im.group(1):
                cp = doc.add_paragraph(im.group(1)); cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for rr in cp.runs:
                    rr.font.size = Pt(12); rr.font.name = 'Times New Roman'
            i += 1; continue
        if s.strip() == '':
            i += 1; continue
        p = doc.add_paragraph(); p.paragraph_format.first_line_indent = Cm(1.25)
        if re.match(r'^\s*(-|\d+\.)\s+', s):
            p.paragraph_format.first_line_indent = None
            s = re.sub(r'^\s*(-|\d+\.)\s+', '', s)
        add_runs(p, s)
        i += 1
    flush_table()

# фронт-часть (без титульника/реферата/содержания — они собраны выше):
front = open(os.path.join(G, '00_front.md'), encoding='utf-8').read()
def extract_section(md, start_marker, end_markers):
    idx = md.find(start_marker)
    if idx < 0:
        return ''
    end = min([md.find(e, idx + len(start_marker)) for e in end_markers if md.find(e, idx + len(start_marker)) >= 0] or [len(md)])
    return md[idx:end]
intro = extract_section(front, '# ВВЕДЕНИЕ', ['# ЗАКЛЮЧЕНИЕ'])
concl = extract_section(front, '# ЗАКЛЮЧЕНИЕ', [])
open(os.path.join(G, '_intro_tmp.md'), 'w', encoding='utf-8').write(intro)
open(os.path.join(G, '_concl_tmp.md'), 'w', encoding='utf-8').write(concl)
convert_md('_intro_tmp.md')
convert_md('01_analiz.md')
convert_md('02_tech.md')
convert_md('03_exp.md')
convert_md('_concl_tmp.md')
convert_md('90_sources.md')
convert_md('91_appendix_protocol.md')
convert_md('92_appendix_frames.md')
os.remove(os.path.join(G, '_intro_tmp.md'))
os.remove(os.path.join(G, '_concl_tmp.md'))

doc.save(OUT)
print('DOCX сохранён:', OUT, '(pass2)' if PASS2 else '(pass1)')
