# -*- coding: utf-8 -*-
# Сборка отчёта НИР в DOCX по ГОСТ 7.32-2017 (TNR 14, полуторный, поля 30/15/20/20).
# Двухпроходный режим: --pass1 без номеров страниц в содержании, --pass2 с номерами из gost_report/_pages.json.
# Оглавление — поле TOC \o "1-2" (обновляется в Word по F9), поэтому номера страниц
# в содержании подставляет сам Word; _pages.json используется только для числа страниц в реферате.
import json, os, re, sys
from docx import Document
from docx.shared import Pt, Cm, Mm
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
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

# ================== метаданные документа (замечание 1) ==================
cp = doc.core_properties
cp.author = 'ДГТУ — ООО «АгроМонитор»'
cp.last_modified_by = 'ДГТУ — ООО «АгроМонитор»'
cp.title = 'Отчёт о НИР по договору № 43-26-НЦМУ'
cp.subject = 'Адаптивная подсветка сенсорного модуля'
cp.comments = ''
cp.keywords = 'АгроМонитор, адаптивная подсветка, машинное зрение, свиноводство'
# created/modified не трогаем — даты проставляет система (Word) при открытии/сохранении.

sec = doc.sections[0]
sec.page_height = Mm(297); sec.page_width = Mm(210)
sec.left_margin = Mm(30); sec.right_margin = Mm(15); sec.top_margin = Mm(20); sec.bottom_margin = Mm(20)

def strip_theme_fonts(style):
    """Снимает шрифты-темы (asciiTheme и т.п.), чтобы Times New Roman применялся гарантированно."""
    rpr = style.element.get_or_add_rPr()
    rf = rpr.find(qn('w:rFonts'))
    if rf is None:
        rf = OxmlElement('w:rFonts'); rpr.append(rf)
    for a in ('w:ascii', 'w:hAnsi', 'w:eastAsia', 'w:cs'):
        rf.set(qn(a), 'Times New Roman')
    for a in ('w:asciiTheme', 'w:hAnsiTheme', 'w:eastAsiaTheme', 'w:cstheme'):
        if rf.get(qn(a)) is not None:
            del rf.attrib[qn(a)]

def force_black(style):
    """Чёрный цвет шрифта стиля (снимает синие цвета темы Word)."""
    rpr = style.element.get_or_add_rPr()
    c = rpr.find(qn('w:color'))
    if c is None:
        c = OxmlElement('w:color'); rpr.append(c)
    c.set(qn('w:val'), '000000')
    for a in ('w:themeColor', 'w:themeTint', 'w:themeShade'):
        if c.get(qn(a)) is not None:
            del c.attrib[qn(a)]

st = doc.styles['Normal']
st.font.name = 'Times New Roman'; st.font.size = Pt(14)
strip_theme_fonts(st)
st.paragraph_format.line_spacing = 1.5
st.paragraph_format.space_after = Pt(0)
st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

# ============ стили заголовков (замечание 2): встроенные Heading 1/2/3 ============
def setup_heading_styles():
    for name in ('Heading 1', 'Heading 2', 'Heading 3'):
        hs = doc.styles[name]
        strip_theme_fonts(hs)
        hs.font.size = Pt(14)
        force_black(hs)
        pf = hs.paragraph_format
        pf.line_spacing = 1.5
        pf.space_before = Pt(0)
        pf.space_after = Pt(6)
        pf.keep_with_next = True
        pf.first_line_indent = None
    h1 = doc.styles['Heading 1']
    h1.font.bold = True                      # полужирный — только H1
    h1.paragraph_format.space_after = Pt(12)
    for hx in (doc.styles['Heading 2'], doc.styles['Heading 3']):
        hx.font.bold = False                 # H2/H3 — обычное начертание
        hx.font.italic = False
        hx.paragraph_format.first_line_indent = Cm(1.25)  # подразделы — с абзацного отступа (ГОСТ 7.32)
    doc.styles['Heading 2'].paragraph_format.space_before = Pt(12)
    doc.styles['Heading 3'].paragraph_format.space_before = Pt(6)
    # «Заголовок без TOC» (замечание 9): выглядит как Heading 1, но w:outlineLvl=9
    # (основной текст) — поле TOC \o "1-2" такой заголовок пропускает.
    # Используется для «ПЕРЕЧЕНЬ СОКРАЩЕНИЙ И ОБОЗНАЧЕНИЙ».
    nt = doc.styles.add_style('Heading 1 NoTOC', WD_STYLE_TYPE.PARAGRAPH)
    nt.base_style = doc.styles['Heading 1']
    strip_theme_fonts(nt)
    nt.font.name = 'Times New Roman'
    nt.font.size = Pt(14)
    nt.font.bold = True
    force_black(nt)
    nt.paragraph_format.line_spacing = 1.5
    nt.paragraph_format.keep_with_next = True
    nt.paragraph_format.space_after = Pt(12)
    ppr = nt.element.get_or_add_pPr()
    ol = ppr.find(qn('w:outlineLvl'))
    if ol is None:
        ol = OxmlElement('w:outlineLvl'); ppr.append(ol)
    ol.set(qn('w:val'), '9')

setup_heading_styles()

# ================== неразрывные пробелы (замечание 7) ==================
# Единицы — по убыванию длины, чтобы «мА» не съедалось как «м», «Вт» — как «В».
UNIT_RE = re.compile(r'(\d) (кадров/с|кГц|мА|имп|кг|бод|мм|см|Вт|Гц|лк|лм|°С|В|А|г|м|с|°|%)(?![A-Za-zА-Яа-я])')
# «рисунок 2.1», «таблица 3.2», «п. 5.3», «№ 43-26-НЦМУ»; «п.п.» не разбиваем.
REF_RE = re.compile(r'(?i)(рисунок|рис\.|таблица|табл\.|пп\.|п\.(?!\s?п\.)|№)\s+')

def is_path_line(s):
    """Строка-путь/имя файла: NBSP в ней не заменяем (замечание 7)."""
    return bool(re.match(r'^[^\s]*[/\\][^\s]*$', s)) or \
           bool(re.match(r'^[\w./\\\-]+\.(py|csv|json|md|png|txt|yaml|yml|log|db)$', s, re.I))

def apply_nbsp(s):
    if not s or is_path_line(s):
        return s
    s = REF_RE.sub(lambda m: m.group(1) + '\u00A0', s)
    s = UNIT_RE.sub(lambda m: m.group(1) + '\u00A0' + m.group(2), s)
    return s

def par(text='', size=14, bold=False, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=0, italic=False, first_indent=None):
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_after = Pt(space_after)
    if first_indent is not None:
        p.paragraph_format.first_line_indent = Cm(first_indent)
    if text:
        r = p.add_run(apply_nbsp(text)); r.bold = bold; r.italic = italic; r.font.name = 'Times New Roman'; r.font.size = Pt(size)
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

# ================== вспомогательные для таблиц (замечание 6) ==================
# cantSplit только у коротких таблиц 1.1 и 2.1; у длинных 3.2 и А.4 его нет,
# чтобы таблицы переносились на следующие страницы с повторяющейся шапкой (tblHeader).
CANT_SPLIT_TABLES = {'1.1', '2.1'}

def set_tbl_header(row):
    trPr = row._tr.get_or_add_trPr()
    if trPr.find(qn('w:tblHeader')) is None:
        trPr.append(OxmlElement('w:tblHeader'))

def set_cant_split(row):
    trPr = row._tr.get_or_add_trPr()
    if trPr.find(qn('w:cantSplit')) is None:
        trPr.append(OxmlElement('w:cantSplit'))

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

# ================== нумерация страниц (замечание 4) ==================
# Титульный лист — без номера: у первого раздела включён «особый колонтитул
# первой страницы» с пустым нижним колонтитулом.
sec.different_first_page_header_footer = True
# Раздел 2: нумерация со страницы 2; PAGE-поле только в этом разделе
# (is_linked_to_previous=False, иначе номер попадёт и на титульный лист).
sec2 = doc.add_section(WD_SECTION.NEW_PAGE)
sec2.page_height = Mm(297); sec2.page_width = Mm(210)
sec2.left_margin = Mm(30); sec2.right_margin = Mm(15); sec2.top_margin = Mm(20); sec2.bottom_margin = Mm(20)
pg = OxmlElement('w:pgNumType'); pg.set(qn('w:start'), '2'); sec2._sectPr.append(pg)
sec2.footer.is_linked_to_previous = False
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

# ====================== РЕФЕРАТ (замечание 10: числа считаются динамически) ======================
def count_report_objects():
    """Число рисунков/таблиц/источников/приложений по md-файлам."""
    # Основная часть и приложения: 01_*, 02_*, 03_*, 9x_* (00_front.md исключён —
    # в нём служебные таблицы титульной части и ненумерованная таблица заключения).
    body_files = sorted(f for f in os.listdir(G) if re.match(r'^(0[1-3]|9[0-9])_.+\.md$', f))
    fig_n = tbl_n = app_n = 0
    for fname in body_files:
        txt = open(os.path.join(G, fname), encoding='utf-8').read()
        fig_n += len(re.findall(r'!\[[^\]]*\]\([^)]*figures/', txt))
        app_n += len(re.findall(r'^#\s*ПРИЛОЖЕНИЕ\s+\S+', txt, re.M))
        for ln in txt.split(chr(10)):
            s = ln.strip()
            if s.startswith('|') and '|' in s[1:]:
                cells = [c.strip() for c in s.strip('|').split('|')]
                if cells and all(re.fullmatch(r':?-{2,}:?', c) for c in cells):
                    tbl_n += 1
    src_txt = open(os.path.join(G, '90_sources.md'), encoding='utf-8').read()
    src_n = len(re.findall(r'^\[[0-9]+\]', src_txt, re.M))
    return fig_n, tbl_n, src_n, app_n

def build_referat():
    fig_n, tbl_n, src_n, app_n = count_report_objects()
    p = par('РЕФЕРАТ', 16, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=12)
    p.paragraph_format.page_break_before = True  # реферат — с нового листа
    def _plural(n, one, few, many):
        n = int(n) % 100
        if 11 <= n <= 14:
            return many
        n = n % 10
        return one if n == 1 else (few if 2 <= n <= 4 else many)
    par('Отчет содержит %d с., %d %s, %d %s, %d %s, %d %s.' % (
        REPORT_PAGES, fig_n, _plural(fig_n, 'рисунок', 'рисунка', 'рисунков'),
        tbl_n, _plural(tbl_n, 'таблицу', 'таблицы', 'таблиц'),
        src_n, _plural(src_n, 'источник', 'источника', 'источников'),
        app_n, _plural(app_n, 'приложение', 'приложения', 'приложений')), first_indent=1.25)
    par('АДАПТИВНОЕ ОСВЕЩЕНИЕ, RGB-КАМЕРА, МОНИТОРИНГ СЕЛЬСКОХОЗЯЙСТВЕННЫХ ЖИВОТНЫХ, КОНТРАСТ ИЗОБРАЖЕНИЯ, ОБНАРУЖЕНИЕ ЖИВОТНЫХ, УПРАВЛЕНИЕ ПОДСВЕТКОЙ', first_indent=1.25, space_after=8)
    par('Объект исследования — подсветка сенсорного модуля роботизированной системы мониторинга сельскохозяйственных животных «АгроМонитор».', first_indent=1.25)
    par('Предмет исследования — влияние интенсивности подсветки на различимость контуров животных и качество их обнаружения на кадрах RGB-камеры при слабом и неравномерном фоновом освещении.', first_indent=1.25)
    par('Цель работы — разработать программное обеспечение, регулирующее интенсивность подсветки по изображениям RGB-камеры, и оценить влияние регулирования на обнаружение отдельных животных в кадре.', first_indent=1.25)
    par('Методы исследования — обработка изображений (яркостная компонента Y = 0,299R + 0,587G + 0,114B, контраст, доля пересвеченных участков), оптимизационный выбор уровня подсветки по индивидуальным интервалам допустимых уровней, плавные профили нарастания яркости, имитационное моделирование замкнутого контура и сравнительная проверка режимов подсветки.', first_indent=1.25)
    par('Основные результаты — программный модуль адаптивного управления подсветкой agrolight v0.2.2 (ручной и автоматический режимы, пределы регулирования, журнал времени, показателей и команд); в имитационном прогоне при слабом равномерном освещении адаптивный режим повысил полноту обнаружения с 0,7467 до 0,8733 (+12,7 п.п.) при незначительном изменении точности, при неравномерном освещении — с 0,7333 до 0,7600 (+2,7 п.п.).', first_indent=1.25)
    par('Рекомендации по применению — тёплый белый свет 3000 К для первого образца, пределы автоматики до 0,8 максимальной мощности (сценарно), интерфейс USB-Serial до контроллера, частота ШИМ подбирается по фактическим параметрам камеры, натурные серии по пп. 5.2–5.4 ТЗ после выезда на площадку.', first_indent=1.25)

build_referat()

# ====================== СОДЕРЖАНИЕ (замечание 3) ======================
p = par('СОДЕРЖАНИЕ', 16, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=12)
p.paragraph_format.page_break_before = True
# Автоматическое оглавление — поле TOC (уровни 1–2, гиперссылки, отточия).
# Кэш поля заполнен ручным содержанием из gost_report/_toc_pages.json, чтобы
# PDF/печать без обновления поля показывали содержание. В Word поле
# обновляется по F9 (или Ctrl+A, затем F9): Word заменит кэш автоматическим
# содержанием со стилей Heading 1/2. ПЕРЕЧЕНЬ СОКРАЩЕНИЙ в поле не попадает —
# у его стиля «Heading 1 NoTOC» стоит outlineLvl=9 (основной текст).
# NB: по OOXML w:fldSimple не может содержать абзацы (только run-контент),
# поэтому кэш из нескольких абзацев оформлен эквивалентной сложной формой
# поля — fldChar begin / instrText / separate + абзацы-записи + fldChar end.
# Именно так Word сериализует поле TOC с кэшированным результатом; F9
# обновляет такое поле точно так же.

def load_toc_entries():
    """Записи кэша содержания: [(заголовок, страница, уровень)] из _toc_pages.json."""
    toc_path = os.path.join(G, '_toc_pages.json')
    if not os.path.exists(toc_path):
        return []
    toc = json.load(open(toc_path, encoding='utf-8'))
    # Уровень 1 — в порядке документа; заголовки — ключи json (прописными).
    l1 = ['ВВЕДЕНИЕ', '1 НАУЧНО-АНАЛИТИЧЕСКИЙ ОБЗОР', '2 ТЕХНИЧЕСКАЯ РЕАЛИЗАЦИЯ',
          '3 ЭКСПЕРИМЕНТАЛЬНАЯ ПРОВЕРКА', 'ЗАКЛЮЧЕНИЕ',
          'СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ',
          'ПРИЛОЖЕНИЕ А', 'ПРИЛОЖЕНИЕ Б', 'ПРИЛОЖЕНИЕ В', 'ПРИЛОЖЕНИЕ Г']
    entries = []
    for t in l1:
        if t in toc:
            entries.append((t, toc[t], 1))
    # Уровень 2 — 1.1–1.5, 2.1–2.5, 3.1–3.5; полные заголовки берём из md.
    h2 = {}
    for fname in ('01_analiz.md', '02_tech.md', '03_exp.md'):
        for line in open(os.path.join(G, fname), encoding='utf-8'):
            m = re.match(r'^##\s+(\d+\.\d+)\s+(.+?)\s*$', line)
            if m:
                h2[m.group(1)] = m.group(1) + ' ' + m.group(2)
    for k in ('1.1', '1.2', '1.3', '1.4', '1.5',
              '2.1', '2.2', '2.3', '2.4', '2.5',
              '3.1', '3.2', '3.3', '3.4', '3.5'):
        if k in toc:
            entries.append((h2.get(k, k), toc[k], 2))
    return entries

def add_toc_field():
    entries = load_toc_entries()
    if not entries:
        # Кэша нет (нет _toc_pages.json) — оставляем поле без кэша.
        p0 = doc.add_paragraph()
        r = p0.add_run(); f = OxmlElement('w:fldChar'); f.set(qn('w:fldCharType'), 'begin'); r._r.append(f)
        r = p0.add_run(); it = OxmlElement('w:instrText'); it.set(qn('xml:space'), 'preserve'); it.text = r'TOC \o "1-2" \h \z \u'; r._r.append(it)
        r = p0.add_run(); f = OxmlElement('w:fldChar'); f.set(qn('w:fldCharType'), 'end'); r._r.append(f)
        return
    for idx, (title, page, level) in enumerate(entries):
        p = doc.add_paragraph()
        p.paragraph_format.line_spacing = 1.5
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.first_line_indent = None
        if level == 2:
            p.paragraph_format.left_indent = Cm(0.75)  # подразделы — с отступом
        p.paragraph_format.tab_stops.add_tab_stop(Cm(16.3), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
        if idx == 0:
            r = p.add_run(); f = OxmlElement('w:fldChar'); f.set(qn('w:fldCharType'), 'begin'); f.set(qn('w:dirty'), 'true'); r._r.append(f)
            r = p.add_run(); it = OxmlElement('w:instrText'); it.set(qn('xml:space'), 'preserve'); it.text = r'TOC \o "1-2" \h \z \u'; r._r.append(it)
            r = p.add_run(); f = OxmlElement('w:fldChar'); f.set(qn('w:fldCharType'), 'separate'); r._r.append(f)
        r = p.add_run(title); r.font.name = 'Times New Roman'; r.font.size = Pt(14)
        r = p.add_run('\t'); r.font.name = 'Times New Roman'; r.font.size = Pt(14)
        r = p.add_run(str(page)); r.font.name = 'Times New Roman'; r.font.size = Pt(14)
        if idx == len(entries) - 1:
            r = p.add_run(); f = OxmlElement('w:fldChar'); f.set(qn('w:fldCharType'), 'end'); r._r.append(f)
    # Подсказка «Обновите поле (F9)» — отдельной строкой ПОСЛЕ поля, вне кэша.
    h = doc.add_paragraph()
    h.paragraph_format.line_spacing = 1.5
    r = h.add_run('Обновите поле (F9) в Word')
    r.italic = True
    r.font.name = 'Times New Roman'; r.font.size = Pt(12)

add_toc_field()
# Отдельного разрыва страницы здесь НЕ ставим: заголовок следующего раздела
# (перечень/введение) имеет page_break_before — иначе получится два разрыва
# подряд и пустая страница (замечание 11).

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

def add_image_md(path, caption=''):
    cands = [os.path.normpath(os.path.join(G, path)), path]
    path = next((c for c in cands if os.path.exists(c)), path)
    if os.path.exists(path):
        try:
            p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run(); run.add_picture(path, width=Cm(14.5))
        except Exception as e:
            doc.add_paragraph('[изображение не вставлено: %s]' % os.path.basename(path))
    if caption:
        cp = doc.add_paragraph(apply_nbsp(caption)); cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for rr in cp.runs:
            rr.font.size = Pt(12); rr.font.name = 'Times New Roman'

# ---------- формулы (замечание 8) ----------
def add_formula_runs(p, expr):
    """Степени/индексы в формульной строке: ^{...}, _{...}, ^2, ^0,45, _i, _led,max, ^(1/q)."""
    pat = re.compile(r'\^\{([^}]*)\}|_\{([^}]*)\}|\^\(([^()]+)\)|\^(\d+(?:,\d+)?)|_([A-Za-z0-9]+(?:,[A-Za-z0-9]+)?)')
    pos = 0
    for m in pat.finditer(expr):
        if m.start() > pos:
            p.add_run(expr[pos:m.start()])
        if m.group(1) is not None:
            r = p.add_run(m.group(1)); r.font.superscript = True
        elif m.group(2) is not None:
            r = p.add_run(m.group(2)); r.font.subscript = True
        elif m.group(3) is not None:
            r = p.add_run(m.group(3)); r.font.superscript = True
        elif m.group(4) is not None:
            r = p.add_run(m.group(4)); r.font.superscript = True
        else:
            r = p.add_run(m.group(5)); r.font.subscript = True
        pos = m.end()
    if pos < len(expr):
        p.add_run(expr[pos:])

def render_formula_line(s, m):
    expr = s[:m.start()].strip()  # убираем десятки выравнивающих пробелов
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_after = Pt(0)
    ts = p.paragraph_format.tab_stops
    ts.add_tab_stop(Cm(8.2), WD_TAB_ALIGNMENT.CENTER)  # выражение — по центру
    ts.add_tab_stop(Cm(16.3), WD_TAB_ALIGNMENT.RIGHT)   # номер формулы — у правого края
    add_formula_runs(p, expr)
    p.add_run('\t(' + m.group(1) + ')')
    for r in p.runs:
        r.font.name = 'Times New Roman'
        r.font.size = Pt(14)

def convert_md(fname, h1_new_page=True):
    lines = open(os.path.join(G, fname), encoding='utf-8').read().split(chr(10))
    i = 0; n = len(lines); table_buf = []; in_code = False; code_buf = []
    pending_table_num = None
    pending_appendix_title = False
    def flush_table():
        nonlocal table_buf, pending_table_num, pending_appendix_title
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
                row = t.add_row()
                if ri == 0:
                    set_tbl_header(row)  # повтор шапки на новых страницах (6а)
                if ri > 0 and pending_table_num in CANT_SPLIT_TABLES:
                    set_cant_split(row)  # запрет разрыва строк данных (6б)
                for ci in range(nc):
                    val = r[ci] if ci < len(r) else ''
                    val = apply_nbsp(val)
                    rr = row.cells[ci].paragraphs[0].add_run(val)
                    rr.font.name = 'Times New Roman'; rr.font.size = Pt(11)
                    if ri == 0:
                        rr.bold = True
            doc.add_paragraph('')
            pending_appendix_title = False
        table_buf = []
        pending_table_num = None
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
            txt = m.group(2).strip()
            upper = txt.upper()
            # «ВВЕДЕНИЕ», «ЗАКЛЮЧЕНИЕ», «СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ» — всегда уровень 1
            if upper in ('ВВЕДЕНИЕ', 'ЗАКЛЮЧЕНИЕ', 'СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ'):
                lvl = 1
            is_appendix_mark = upper.startswith('ПРИЛОЖЕНИЕ')
            is_no_toc = upper.startswith('ПЕРЕЧЕНЬ СОКРАЩЕНИЙ')
            if is_no_toc:
                # «ПЕРЕЧЕНЬ СОКРАЩЕНИЙ И ОБОЗНАЧЕНИЙ» — отдельный стиль с outlineLvl=9:
                # выглядит как Heading 1, но в поле TOC не попадает (замечание 9).
                # Уровень «#/##/###» в md не важен — всегда оформляем этим стилем.
                p = doc.add_paragraph(style='Heading 1 NoTOC')
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                if h1_new_page:
                    p.paragraph_format.page_break_before = True
                p.add_run(upper)
                pending_appendix_title = False
                i += 1; continue
            if lvl == 1:
                p = doc.add_paragraph(style='Heading 1')
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                page_break = bool(h1_new_page)
                if is_appendix_mark:
                    page_break = True
                    pending_appendix_title = True  # след. H1 — заголовок приложения, без разрыва (12)
                elif pending_appendix_title:
                    page_break = False  # заголовок приложения — сразу под «ПРИЛОЖЕНИЕ X»
                    pending_appendix_title = False
                if page_break:
                    p.paragraph_format.page_break_before = True
                p.add_run(upper)
            elif lvl == 2:
                p = doc.add_paragraph(style='Heading 2')
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                p.add_run(txt)
                pending_appendix_title = False
            else:
                p = doc.add_paragraph(style='Heading 3')
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                p.add_run(txt)
                pending_appendix_title = False
            i += 1; continue
        im = re.match(r'^!\[([^\]]*)\]\(([^)]+)\)$', s)
        if im:
            add_image_md(im.group(2).strip(), im.group(1))
            pending_appendix_title = False
            i += 1; continue
        mcap = re.match(r'^Таблица\s+(\S+?)\s*[—–-]', s)
        if mcap:
            pending_table_num = mcap.group(1)
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.keep_with_next = True  # подпись не отрывается от таблицы (6в)
            p.paragraph_format.space_before = Pt(6)
            if pending_table_num == '3.2':
                p.paragraph_format.page_break_before = True  # таблица 3.2 — с нового листа (6д)
            add_runs(p, apply_nbsp(s))
            pending_appendix_title = False
            i += 1; continue
        mf = re.search(r'\((\d+\.\d+)\)\s*$', s)
        if mf and '=' in s[:mf.start()]:
            render_formula_line(s, mf)  # табуляции центр/право, степени/индексы (8)
            pending_appendix_title = False
            i += 1; continue
        if s.strip() == '':
            i += 1; continue
        if re.fullmatch(r'\s*\((обязательное|справочное|рекомендуемое)\)\s*', s, re.I):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.add_run(s.strip())
            # статус приложения: флаг не сбрасываем, чтобы заголовок приложения
            # не получил лишний разрыв страницы (замечание 12)
            i += 1; continue
        p = doc.add_paragraph()
        p.paragraph_format.first_line_indent = Cm(1.25)
        if re.match(r'^\s*(-|\d+\.)\s+', s):
            p.paragraph_format.first_line_indent = None
            s = re.sub(r'^\s*(-|\d+\.)\s+', '', s)
        if s.startswith('>'):
            s = s.lstrip('>').strip()  # «>»-блоки пометок (md-агент их уберёт)
        s = apply_nbsp(s)
        add_runs(p, s)
        pending_appendix_title = False
        i += 1
    flush_table()

# Фронтальная часть (титульник/реферат/содержание собраны выше):
front = open(os.path.join(G, '00_front.md'), encoding='utf-8').read()
def extract_section(md, start_marker, end_markers):
    """Фрагмент от заголовка start_marker до первого заголовка из end_markers.
    Маркеры — без «#»; уровень заголовка (#/##/###) может быть любым."""
    def find_h(marker):
        m = re.search(r'(?m)^#{1,6}\s+' + re.escape(marker), md)
        return m.start() if m else -1
    idx = find_h(start_marker)
    if idx < 0:
        return ''
    ends = [p for p in (find_h(e) for e in end_markers) if p > idx]
    end = min(ends) if ends else len(md)
    return md[idx:end]
intro = extract_section(front, 'ВВЕДЕНИЕ', ['ЗАКЛЮЧЕНИЕ'])
# Перечень сокращений вырезается из заключения, если md-агент поместил его после
# «ЗАКЛЮЧЕНИЕ», — чтобы раздел не продублировался в документе.
concl = extract_section(front, 'ЗАКЛЮЧЕНИЕ', ['ПЕРЕЧЕНЬ СОКРАЩЕНИЙ'])
abbr = extract_section(front, 'ПЕРЕЧЕНЬ СОКРАЩЕНИЙ', ['ВВЕДЕНИЕ'])
open(os.path.join(G, '_abbr_tmp.md'), 'w', encoding='utf-8').write(abbr)
open(os.path.join(G, '_intro_tmp.md'), 'w', encoding='utf-8').write(intro)
open(os.path.join(G, '_concl_tmp.md'), 'w', encoding='utf-8').write(concl)
if abbr.strip():
    convert_md('_abbr_tmp.md')
convert_md('_intro_tmp.md')
convert_md('01_analiz.md')
convert_md('02_tech.md')
convert_md('03_exp.md')
convert_md('_concl_tmp.md')
convert_md('90_sources.md')
convert_md('91_appendix_protocol.md')
convert_md('92_appendix_frames.md')
for f in ('_abbr_tmp.md', '_intro_tmp.md', '_concl_tmp.md'):
    os.remove(os.path.join(G, f))

doc.save(OUT)
print('DOCX сохранён:', OUT, '(pass2)' if PASS2 else '(pass1)')
