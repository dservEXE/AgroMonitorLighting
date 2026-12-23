# -*- coding: utf-8 -*-
# Сборка сводного отчёта report.md и книги results.xlsx из секций blocks/ и таблиц tables/
import os, glob, csv, datetime
import openpyxl
from openpyxl.utils import get_column_letter

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(BASE)

order = ['block00_inputs.md', 'block01.md', 'block02.md', 'block03.md', 'block04.md', 'block05.md',
         'block06.md', 'block07.md', 'block08.md', 'block09.md', 'block10.md', 'block11.md', 'block12.md', 'block13_integration.md']

t = '# Адаптивная система освещения роботизированного комплекса АгроМонитор: научно-техническое исследование и математическое моделирование'
header = [t, '',
          'Дата сборки: ' + datetime.date.today().isoformat() + '. Исполнитель: междисциплинарная группа агентов (ведущий: lead; блок 1: lit-review; блоки 2-5: photometry; блоки 6-7: image-model; блоки 8/11: optimizer; блоки 9-11: dynamics; блок 12: protocol).', '',
          'SEED = 20261223. Окружение: Python 3.13 (venv), numpy 2.5.5, scipy 1.18.1, pandas 3.1.2, matplotlib 3.11.2, openpyxl 3.1.5.', '',
          'Ограничения: все числовые параметры оборудования — сценарные допущения (inputs/agromonitor_parameters.json, parameters_are_hypothetical=true). Результаты моделирования не являются натурными экспериментами. Расчётные люксы не являются нормами для животных. Полный перечень допущений: assumptions.json. Перечень требуемых измерений: measurements_needed.md.', '',
          'Сопутствующие файлы: таблицы в tables/ (CSV), графики в plots/ (PNG), код в code/, результаты по сценам — results_cases.csv.', '']

parts = header[:]
missing = []
for name in order:
    p = os.path.join(BASE, 'blocks', name)
    if os.path.exists(p):
        parts.append(open(p, encoding='utf-8').read())
    else:
        missing.append(name)
        parts.append('# ' + name + ' — НЕ НАЙДЕНА')
        parts.append('')
parts.append('## Приложение А. Таблицы')
for t in sorted(glob.glob(os.path.join(BASE, 'tables', '*.csv'))):
    parts.append('- tables/' + os.path.basename(t))
parts.append('## Приложение Б. Графики')
for p in sorted(glob.glob(os.path.join(BASE, 'plots', '*.png'))):
    parts.append('- plots/' + os.path.basename(p))
open(os.path.join(BASE, 'report.md'), 'w', encoding='utf-8').write(chr(10).join(parts))
print('report.md собран; пропущено секций:', missing)

wb = openpyxl.Workbook()
wb.remove(wb.active)
files = sorted(glob.glob(os.path.join(BASE, 'tables', '*.csv')))
if not files:
    wb.create_sheet(title='empty').cell(row=1, column=1, value='tables not generated yet')
ref = os.path.join(BASE, 'references', 'block01_sources.csv')
if os.path.exists(ref):
    files.append(ref)
for f in files:
    name = os.path.splitext(os.path.basename(f))[0][:31]
    ws = wb.create_sheet(title=name)
    with open(f, encoding='utf-8-sig', errors='replace') as fh:
        for r, row in enumerate(csv.reader(fh), start=1):
            for c, val in enumerate(row, start=1):
                ws.cell(row=r, column=c, value=val)
    for c in range(1, ws.max_column + 1):
        ws.column_dimensions[get_column_letter(c)].width = 14
out = os.path.join(BASE, 'results.xlsx')
wb.save(out)
print('results.xlsx сохранён, листов:', len(files))
