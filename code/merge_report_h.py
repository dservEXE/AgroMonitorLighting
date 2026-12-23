# -*- coding: utf-8 -*-
# Объединение ГУМАНИЗИРОВАННЫХ частей отчёта в report_final_humanized.md
import os, glob
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(BASE)
order = [
  'report/00_vvedenie_h.md',
  'report/01_analiz_h.md',
  'report/02_algoritm_h.md',
  'report/03_po_h.md',
  'report/04_experiment_h.md',
  'report/05_zaklyuchenie_h.md',
  'report/06_sources_h.md',
]
parts = []
missing = []
for f in order:
    if os.path.exists(f):
        parts.append(open(f, encoding='utf-8').read())
    else:
        missing.append(f)
        parts.append('# СЕКЦИЯ ' + f + ' НЕ НАЙДЕНА')
for a in sorted(glob.glob('report/appendix/*_h.md')):
    parts.append(open(a, encoding='utf-8').read())
open('report_final_humanized.md', 'w', encoding='utf-8').write(chr(10).join(parts))
print('report_final_humanized.md собран; пропущено:', missing)
