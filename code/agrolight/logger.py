# -*- coding: utf-8 -*-
'''Журнал работы модуля: CSV с разделителем ';' (требование ТЗ 4.2).

Колонки: timestamp_iso, mode, frame_id, u_command, u_actual,
y50_frame, contrast_frame, f_sat_frame, n_masks, n_good,
qi_min, qi_mean, status, note.
'''

import csv
import datetime
import os


COLUMNS = [
    'timestamp_iso', 'mode', 'frame_id', 'u_command', 'u_actual',
    'y50_frame', 'contrast_frame', 'f_sat_frame', 'n_masks', 'n_good',
    'qi_min', 'qi_mean', 'status', 'note',
]


class CsvLogger:
    '''Пишет строки журнала в CSV (UTF-8, разделитель ';').'''

    def __init__(self, path, separator=';', append=False):
        self.path = path
        self.separator = separator
        parent = os.path.dirname(os.path.abspath(path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        exists = os.path.exists(path)
        self.fh = open(path, 'a' if append else 'w', encoding='utf-8', newline='')
        self.writer = csv.writer(self.fh, delimiter=separator, quoting=csv.QUOTE_MINIMAL)
        if not (append and exists):
            self.writer.writerow(COLUMNS)
        self.rows = 0

    def write_row(self, values):
        '''values — словарь с ключами COLUMNS (недостающие — пустая строка).'''
        row = []
        for col in COLUMNS:
            val = values.get(col, '')
            if val is None:
                val = ''
            if isinstance(val, float):
                val = '%.4f' % val
            row.append(str(val))
        self.writer.writerow(row)
        self.fh.flush()
        self.rows += 1
        return row

    def close(self):
        self.fh.close()

class AppLog:
    '''Текстовый журнал приложения: 'datetime | уровень | сообщение'.

    Дополняет CSV-журнал управления: события соединения камеры и порта,
    ошибки тактов, смена режимов. Запись никогда не бросает исключений
    (журнал не должен останавливать приложение).'''

    def __init__(self, path='logs/app.log'):
        self.path = path
        parent = os.path.dirname(os.path.abspath(path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        self.fh = open(path, 'a', encoding='utf-8')

    def log(self, level, message):
        line = '%s | %-5s | %s' % (datetime.datetime.now().isoformat(timespec='milliseconds'),
                                   level, message)
        try:
            self.fh.write(line + '\n')
            self.fh.flush()
        except Exception:
            pass

    def close(self):
        try:
            self.fh.close()
        except Exception:
            pass