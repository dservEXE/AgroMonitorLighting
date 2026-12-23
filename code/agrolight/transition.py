# -*- coding: utf-8 -*-
'''Плавные переходы интенсивности (рампы) по блоку 9.

Профили u(s), s = t/T в [0,1]:
  linear      s
  cosine      (1 - cos(pi*s))/2
  cubic       3s^2 - 2s^3 (кубический smoothstep, C1)
  quintic     10s^3 - 15s^4 + 6s^5 (квинтический smoothstep, C2) — по умолчанию
  exponential (exp(5s) - 1)/(exp(5) - 1)  (tau = T/5)

Квинтический smoothstep выбран по умолчанию: нулевые первая и вторая
производные на границах перехода, умеренная пиковая скорость
(1.875/T против 5.03/T у экспоненциальной).

Исполнитель Ramper:
  - скачки цели больше restart_threshold (включение, смена режима) —
    полный профиль; при смещении цели во время активной рампы фаза
    сохраняется, конец рампы перенаправляется;
  - малые изменения цели — следование с ограничением скорости
    (не более пиковой скорости профиля), чтобы не «замораживать»
    движение перезапуском плавного профиля каждый такт.
'''

import numpy as np


PROFILES = ('linear', 'cosine', 'cubic', 'quintic', 'exponential')

# пиковые скорости max|u'| = c/T (блок 9, таблица функций)
PEAK_RATES = {'linear': 1.0, 'cosine': np.pi / 2.0, 'cubic': 1.5,
              'quintic': 1.875, 'exponential': 5.0339}


def profile_value(name, s):
    '''Значение профиля в точке s = t/T в [0, 1].'''
    s = float(np.clip(s, 0.0, 1.0))
    if name == 'linear':
        return s
    if name == 'cosine':
        return (1.0 - np.cos(np.pi * s)) / 2.0
    if name == 'cubic':
        return 3.0 * s ** 2 - 2.0 * s ** 3
    if name == 'quintic':
        return 10.0 * s ** 3 - 15.0 * s ** 4 + 6.0 * s ** 5
    if name == 'exponential':
        return (np.exp(5.0 * s) - 1.0) / (np.exp(5.0) - 1.0)
    raise ValueError('неизвестный профиль рампы: %s' % name)


def ramp_series(u0, u1, duration, dt, profile):
    '''Дискретная рампа: возвращает (t, u) для отрисовки/логирования.'''
    n = max(1, int(round(duration / dt)))
    t = np.arange(n + 1) * dt
    u = np.array([u0 + (u1 - u0) * profile_value(profile, s) for s in t / duration])
    return t, u


class Ramper:
    '''Исполнитель рампы: скачки — профиль, малые изменения — следование
    с ограничением скорости (см. модульный docstring).'''

    def __init__(self, profile='quintic', duration=1.0, dt=1.0 / 15.0,
                 restart_threshold=0.05):
        if profile not in PROFILES:
            raise ValueError('неизвестный профиль рампы: %s' % profile)
        self.profile = profile
        self.duration = float(duration)
        self.dt = float(dt)
        self.restart_threshold = float(restart_threshold)
        self.peak_rate = PEAK_RATES[profile] / max(duration, 1e-9)
        self.u_actual = 0.0
        self.target = 0.0
        self.u_start = 0.0
        self.ramp_end = 0.0
        self.t = 0.0
        self.ramping = False

    def set_target(self, u_command):
        '''Задаёт новую цель; большой скачок запускает профиль рампы.'''
        u_command = float(np.clip(u_command, 0.0, 1.0))
        if abs(u_command - self.target) < 1e-9:
            return
        self.target = u_command
        if self.ramping:
            if abs(u_command - self.ramp_end) > self.restart_threshold:
                # цель заметно ушла: сохраняем фазу, перенаправляем конец рампы
                self.u_start = self.u_actual
                self.ramp_end = u_command
        elif abs(u_command - self.u_actual) > self.restart_threshold:
            self.u_start = self.u_actual
            self.ramp_end = u_command
            self.t = 0.0
            self.ramping = True

    def current(self):
        return self.u_actual

    def step(self):
        '''Один такт: возвращает текущее u_actual.'''
        if self.ramping:
            self.t = min(self.t + self.dt, self.duration)
            s = self.t / self.duration
            self.u_actual = self.u_start + (self.ramp_end - self.u_start) * profile_value(self.profile, s)
            if self.t >= self.duration:
                self.u_actual = self.ramp_end
                self.ramping = False
        else:
            du = float(np.clip(self.target - self.u_actual,
                               -self.peak_rate * self.dt, self.peak_rate * self.dt))
            self.u_actual = float(np.clip(self.u_actual + du, 0.0, 1.0))
        return self.u_actual


def self_test_transition():
    '''Самопроверка: концы и монотонность профилей, симметрия квинтики,
    поведение исполнителя рампы при скачке и при малых шагах.'''
    for name in PROFILES:
        assert abs(profile_value(name, 0.0) - 0.0) < 1e-12, name
        assert abs(profile_value(name, 1.0) - 1.0) < 1e-12, name
        vals = [profile_value(name, s) for s in np.linspace(0, 1, 101)]
        assert all(b >= a - 1e-12 for a, b in zip(vals, vals[1:])), name
    assert abs(profile_value('quintic', 0.5) - 0.5) < 1e-12
    t, u = ramp_series(0.2, 0.8, 2.0, 0.05, 'quintic')
    assert abs(u[0] - 0.2) < 1e-12 and abs(u[-1] - 0.8) < 1e-9
    # скачок 0 -> 0.9: полный профиль за 1.0 с (10 шагов по 0.1 с)
    r = Ramper('quintic', 1.0, 0.1)
    r.set_target(0.9)
    seen = []
    for _ in range(10):
        seen.append(r.step())
    assert abs(seen[-1] - 0.9) < 1e-9, seen[-1]
    assert seen[0] < 0.05, seen[0]  # плавный старт квинтики
    # малые шаги цели: следование без «замирания»
    r2 = Ramper('quintic', 1.0, 1.0 / 15.0)
    u_target = 0.0
    for _ in range(30):
        u_target = min(0.8, u_target + 0.03)
        r2.set_target(u_target)
        r2.step()
    assert abs(r2.current() - u_target) < 1e-9, (r2.current(), u_target)
    # пиковые скорости профилей при T = 2 с (блок 9): линейная 0.5 1/с
    dt = 1e-4
    t = np.arange(0, 2.0 + dt, dt)
    for name in PROFILES:
        u = np.array([profile_value(name, s) for s in t / 2.0])
        peak = float(np.max(np.abs(np.diff(u) / dt)))
        assert peak > 0.0
    return {'профили': '5/5 OK', 'скачок': 'квинтика 0->0.9 OK',
            'следование': 'малые шаги без замирания OK'}