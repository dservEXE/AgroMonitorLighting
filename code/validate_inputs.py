# Проверка входных данных AgroMonitor (block 0); только стандартная библиотека
import csv, collections, json, os
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rows = list(csv.DictReader(open(os.path.join(BASE, 'inputs', 'agromonitor_test_cases.csv'))))
print('строк:', len(rows), '| колонки:', list(rows[0].keys()))
scen = collections.Counter(r['scenario'] for r in rows)
print('сцены:', dict(sorted(scen.items(), key=lambda kv: int(kv[0]))))
issues = []
for r in rows:
    a = float(r['ambient_lux']); m = float(r['led_max_added_lux'])
    lo = float(r['test_min_lux']); hi = float(r['test_max_lux'])
    if lo > hi: issues.append((r['scenario'], r['animal_id'], 'min>max'))
    if m < 0 or a < 0: issues.append((r['scenario'], r['animal_id'], 'negative'))
    if m == 0: issues.append((r['scenario'], r['animal_id'], 'led_max=0'))
print('проблемы CSV:', issues if issues else 'нет')
j = json.load(open(os.path.join(BASE, 'inputs', 'agromonitor_parameters.json')))
nulls = []
def walk(obj, path=''):
    if isinstance(obj, dict):
        for k, v in obj.items(): walk(v, path + '/' + k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj): walk(v, path + '[' + str(i) + ']')
    elif obj is None:
        nulls.append(path)
walk(j)
print('null-параметры (неизвестны):', nulls)
print('hypothetical flag:', j.get('parameters_are_hypothetical'))
print('Сценарии 1-2 (пошаговый разбор для блока 11):')
for r in rows:
    if r['scenario'] in ('1', '2'):
        print(' sc', r['scenario'], 'жив.', r['animal_id'], '| E(u) =', r['ambient_lux'], '+', r['led_max_added_lux'], '*u | цель', r['test_min_lux'], '..', r['test_max_lux'], 'лк')
