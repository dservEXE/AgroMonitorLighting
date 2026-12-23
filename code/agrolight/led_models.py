# -*- coding: utf-8 -*-
"""Примеры светодиодных источников для платы-«тарелки» сенсорного модуля.

Параметры — ТИПОВЫЕ СПРАВОЧНЫЕ значения распространённых моделей;
перед закупкой сверять с даташитами конкретных производителей.
Мощность при диммировании принята линейной по u (сценарно, блок 8).
"""

LED_MODELS = [
    {'name': 'Лента SMD 5050 белая, 3000К, 0,6 м (60 LED/м)',
     'max_lm': 900.0, 'max_w': 14.4, 'cct': 3000},
    {'name': 'Лента Samsung LM301B, 4000К, 0,5 м (120 LED/м)',
     'max_lm': 1500.0, 'max_w': 8.0, 'cct': 4000},
    {'name': 'Кольцо 24 белых LED, 3000К (класс NeoPixel)',
     'max_lm': 300.0, 'max_w': 5.0, 'cct': 3000},
    {'name': 'COB-диск 10 Вт, 2700К',
     'max_lm': 800.0, 'max_w': 10.0, 'cct': 2700},
    {'name': 'COB Bridgelux Thrive 13 Вт, 3000К, CRI 98',
     'max_lm': 1500.0, 'max_w': 13.0, 'cct': 3000},
    {'name': '4×Cree XM-L2, 3000К (кольцевая плата)',
     'max_lm': 4000.0, 'max_w': 40.0, 'cct': 3000},
]

DRIVER_FACTOR = 1.05          # потери драйвера, сценарно
POWERBANK_WH = 10.0 * 3.7 * 0.8  # 10000 мА·ч, 3,7 В, КПД преобразования 80%


def lamp_flux_lm(model, u):
    return model['max_lm'] * float(u)


def lamp_power_w(model, u):
    return model['max_w'] * float(u) * DRIVER_FACTOR


def powerbank_hours(model, u):
    p = lamp_power_w(model, u)
    return POWERBANK_WH / p if p > 0.001 else float('inf')
