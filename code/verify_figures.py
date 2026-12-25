# -*- coding: utf-8 -*-
"""Проверка содержимого сгенерированных drawio-файлов рисунков 2.1-2.3."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIG = os.path.join(ROOT, 'gost_report', 'figures')

def check(f, terms, absent=()):
    txt = open(os.path.join(FIG, f), encoding='utf-8').read()
    bad = [t for t in terms if t not in txt]
    bad2 = [t for t in absent if t in txt]
    print(f, '-> OK, все подписи на месте' if not bad and not bad2
          else ('ОТСУТСТВУЮТ: %r  ЛИШНИЕ: %r' % (bad, bad2)))
    return not bad and not bad2

ok = True
ok &= check('Рис_2_1_Кадр_команды.drawio',
           ['115200 бод', 'Примеры кадров', 'Начало кадра (команда)', 'Конец кадра (CR LF)',
            'ASCII', '0000…1000', '0x55', '0x0D', '0x0A'])
ok &= check('Рис_2_2_Обмен_подсветкой.drawio',
           ['Raspberry Pi 4:', 'ESP32:', 'TRIG, В', 'коэффициент заполнения', 'OK u=500', 'U0500',
            'полином пятой степени', 'сторожевой таймер гасит свет', 't, мс', 'нет команд 2000 мс',
            '≤ 100 мс', 'установившийся ШИМ 50 %', 'гашение 3 с', 'подтверждение приёма команды',
            'TRIG выкл', 'включён с момента u &gt; 0', 'ШИМ → 0', '10–24 В', '0–3 В', 'последняя команда',
            'потеря связи', 'приём команды'])
ok &= check('Рис_2_3_Структура_узла.drawio',
           ['АКБ модуля', 'Предохранитель 2 А*', 'Mean Well DDR-30G-24', 'P-MOSFET:', 'EFFI-RING',
            '24 В DC, TRIG', 'agrolight: выбор u', 'USB-Serial 115200', 'рампа, полином',
            'watchdog 2 с', 'GPIO ШИМ', 'Ключ уровня', 'Подвесной сенсорный модуль',
            'номинал предохранителя уточняется', 'TRIG', 'DC-DC 24 В'],
           ['GND', 'общий провод', '2N2222', 'RC-фильтр'])
sys.exit(0 if ok else 1)
