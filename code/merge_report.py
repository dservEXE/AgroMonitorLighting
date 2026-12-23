# -*- coding: utf-8 -*-
# Объединение частей отчёта в report_final.md
import os, glob
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(BASE)
order = [
  'report/00_vvedenie.md',
  'report/01_analiz.md',
  'report/02_algoritm.md',
  'report/03_po.md',
  'report/04_experiment.md',
  'report/05_zaklyuchenie.md',
  'report/06_sources.md',
]
parts = []
missing = []
for f in order:
    if os.path.exists(f):
        parts.append(open(f, encoding='utf-8').read())
    else:
        missing.append(f)
        parts.append('# СЕКЦИЯ ' + f + ' НЕ НАЙДЕНА')
for a in sorted(glob.glob('report/appendix/*.md')):
    if a.endswith('_h.md'):
        continue
    parts.append(open(a, encoding='utf-8').read())
open('report_final.md', 'w', encoding='utf-8').write(chr(10).join(parts))
print('report_final.md собран; секций:', len(order)+len(glob.glob('report/appendix/*.md')), '; пропущено:', missing)
