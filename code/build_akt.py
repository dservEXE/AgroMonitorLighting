# -*- coding: utf-8 -*-
# Генерация отдельного DOCX акта сдачи-приёмки (шаблон с полями для заполнения)
from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
doc = Document()
st = doc.styles['Normal']; st.font.name = 'Times New Roman'; st.font.size = Pt(12)
def p(text, bold=False, center=False, size=12):
    par = doc.add_paragraph(); par.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.JUSTIFY
    r = par.add_run(text); r.bold = bold; r.font.size = Pt(size); r.font.name = 'Times New Roman'
p('АКТ', bold=True, center=True, size=16)
p('сдачи-приёмки работ', bold=True, center=True, size=14)
p('по договору № 43-26-НЦМУ от 14.12.2026', center=True, size=12)
doc.add_paragraph()
p('г. Ростов-на-Дону, [25.12.2026]')
doc.add_paragraph()
p('Исполнитель: ФГБОУ ВО «Донской государственный технический университет» (ДГТУ), в лице [должность, Ф.И.О.], действующего на основании [документ].')
p('Заказчик: ООО «АгроМонитор», в лице [должность, Ф.И.О.], действующего на основании [документ].')
doc.add_paragraph()
p('Стороны составили настоящий акт о том, что по договору № 43-26-НЦМУ от 14.12.2026 «Разработка программного обеспечения адаптивного управления освещением для повышения качества распознавания объектов в роботизированных системах мониторинга сельскохозяйственных животных» Исполнитель передал, а Заказчик принял следующие материалы (пп. 6.1–6.2 ТЗ):')
rows = [
  ('№', 'Материал', 'Обозначение/версия'),
  ('1', 'Программный модуль адаптивного управления подсветкой с исходным кодом', 'agrolight v0.1.0-20261223 (Python 3, code/agrolight/)'),
  ('2', 'Файлы конфигурации модуля', 'config.yaml (code/agrolight/)'),
  ('3', 'Инструкция по установке, подключению и настройке', 'report/appendix/instrukciya.md (раздел отчёта)'),
  ('4', 'Научно-технический отчёт с протоколом экспериментальной проверки', 'Отчет_НТО_АгроМонитор_43-26-НЦМУ.docx'),
  ('5', 'Исходные данные проверки: покадровая таблица, журналы, разметка, результаты обнаружений', 'experiments/demo/ (имитационный прогон, SEED=20261223)'),
  ('6', 'Настоящий акт', '—'),
]
t = doc.add_table(rows=0, cols=3); t.style = 'Table Grid'
for i, row in enumerate(rows):
    cells = t.add_row().cells
    for j, v in enumerate(row):
        r = cells[j].paragraphs[0].add_run(v); r.font.size = Pt(11); r.font.name = 'Times New Roman'
        if i == 0: r.bold = True
doc.add_paragraph()
p('Заключение о соответствии ТЗ: алгоритм выбора интенсивности подсветки по яркости, контрасту и доле пересвеченных участков разработан и реализован в виде программного модуля (пп. 3.1–3.3 ТЗ); функциональные требования раздела 4 ТЗ подтверждены стендовой проверкой в объёме имитационного прогона; натурная проверка пп. 3.3–3.4, 5.1–5.4 ТЗ на оборудовании системы «АгроМонитор» — [выполнена по протоколу от … / переносится на согласованную дату — указать].')
p('Замечания Заказчика: [нет / перечислить].')
doc.add_paragraph(); doc.add_paragraph()
t2 = doc.add_table(rows=0, cols=2)
c = t2.add_row().cells
c[0].paragraphs[0].add_run('Исполнитель:').bold = True
c[1].paragraphs[0].add_run('Заказчик:').bold = True
c = t2.add_row().cells
c[0].paragraphs[0].add_run('[должность] ________ /[Ф.И.О.]/')
c[1].paragraphs[0].add_run('[должность] ________ /[Ф.И.О.]/')
c = t2.add_row().cells
c[0].paragraphs[0].add_run('«___» ________ 2026 г.')
c[1].paragraphs[0].add_run('«___» ________ 2026 г.')
doc.save('Акт_сдачи_приемки_43-26-НЦМУ.docx')
print('акт сохранён')
