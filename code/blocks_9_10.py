#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Блоки 9-11 исследования «АгроМонитор» (адаптивная система освещения подвесного модуля):
  блок 9  - сравнение функций плавного включения u(t);
  блок 10 - имитационная модель замкнутого контура (5 контроллеров x 3 FPS x 4 задержки x 5 сценариев);
  блок 11 - контрольный пример №1 (точечный ламбертовский источник) и проверка примеров 2-3.

Запуск (из корня исследования): .venv/bin/python code/blocks_9_10.py
Все случайные величины: numpy.random.default_rng(20261223), SEED=20261223.
"""
import csv
import json
import math
import os
import sys

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

SEED = 20261223
RNG = np.random.default_rng(SEED)

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAB = os.path.join(BASE, 'tables')
PLT = os.path.join(BASE, 'plots')
os.makedirs(TAB, exist_ok=True)
os.makedirs(PLT, exist_ok=True)

plt.rcParams.update({'font.size': 9, 'axes.titlesize': 10, 'axes.grid': True,
                     'grid.alpha': 0.35, 'legend.fontsize': 8})

# ============================== БЛОК 9 ==============================
P_MAX = 100.0                      # Вт, максимум потребления светильника (сценарное допущение)
T_REF = 2.0                        # с, эталонная длительность перехода
M_LIST = (40.0, 100.0)             # лк, максимальный вклад светильника в E (сценарно)
DURATIONS = [0.5, 1.0, 2.0, 3.0, 5.0, 10.0]
FUNCS = ['linear', 'exponential', 'cosine', 'cubic_smoothstep', 'quintic_smoothstep']
RU = {'linear': 'линейная', 'exponential': 'экспоненциальная (tau=T/5)',
      'cosine': 'косинусная', 'cubic_smoothstep': 'кубический smoothstep',
      'quintic_smoothstep': 'квинтический smoothstep'}


def ramp(func, t, T):
    """Возвращает (u, u', u'', u''') по аналитическим формулам."""
    tau = T / 5.0
    t = np.asarray(t, dtype=float)
    if func == 'linear':
        s = t / T
        return s, np.full_like(t, 1.0/T), np.zeros_like(t), np.zeros_like(t)
    if func == 'exponential':
        den = math.exp(T/tau) - 1.0
        e = np.exp(t/tau)
        return (e-1.0)/den, e/(tau*den), e/(tau*tau*den), e/(tau**3*den)
    if func == 'cosine':
        w = math.pi / T
        return ((1.0-np.cos(w*t))/2.0, (w/2.0)*np.sin(w*t),
                (w*w/2.0)*np.cos(w*t), -(w**3/2.0)*np.sin(w*t))
    if func == 'cubic_smoothstep':
        s = t / T
        return 3*s*s - 2*s**3, 6*s*(1.0-s)/T, 6.0*(1.0-2*s)/T**2, np.full_like(t, -12.0/T**3)
    if func == 'quintic_smoothstep':
        s = t / T
        return (10*s**3 - 15*s**4 + 6*s**5, 30*s*s*(1.0-s)**2/T,
                60*s*(1.0-s)*(1.0-2*s)/T**2, 60*(1.0-6*s+6*s*s)/T**3)
    raise ValueError(func)


def max_deriv_analytic(func, T):
    """Аналитические максимумы |u'|, |u''|, |u'''| на [0, T]."""
    tau = T / 5.0
    e5 = math.exp(T/tau)                      # e^5 = 148.41
    if func == 'linear':
        return 1.0/T, 0.0, 0.0
    if func == 'exponential':
        return e5/(tau*(e5-1.0)), e5/(tau*tau*(e5-1.0)), e5/(tau**3*(e5-1.0))
    if func == 'cosine':
        return math.pi/(2.0*T), math.pi**2/(2.0*T**2), math.pi**3/(2.0*T**3)
    if func == 'cubic_smoothstep':
        return 1.5/T, 6.0/T**2, 12.0/T**3
    if func == 'quintic_smoothstep':
        return 1.875/T, (10.0*math.sqrt(3.0)/3.0)/T**2, 60.0/T**3
    raise ValueError(func)


def integral_analytic(func, T):
    """Интеграл от u(t) по [0, T] (аналитически)."""
    tau = T / 5.0
    if func == 'linear':
        return T/2.0
    if func == 'exponential':
        # корректное выражение: tau - T/(e^{T/tau}-1);
        # выражение задания T/(1-e^{-T/tau})-tau численно НЕ подтверждается (см. вывод программы)
        return tau - T/(math.exp(T/tau)-1.0)
    if func == 'cosine':
        return T/2.0
    if func == 'cubic_smoothstep':
        return T/2.0
    if func == 'quintic_smoothstep':
        return T/2.0
    raise ValueError(func)


def block9():
    out = {}
    rows = []
    for func in FUNCS:
        for T in DURATIONS:
            up, upp, u3 = max_deriv_analytic(func, T)
            Iu = integral_analytic(func, T)
            W = P_MAX * Iu
            rows.append({'function': func, 'function_ru': RU[func], 'T_s': '%.6g' % T,
                         'tau_s': ('%.6g' % (T/5.0)) if func == 'exponential' else '',
                         'u_prime_max_1_per_s': '%.6g' % up,
                         'u_double_prime_max_1_per_s2': '%.6g' % upp,
                         'u_triple_prime_max_1_per_s3': '%.6g' % u3,
                         'integral_u_s': '%.6g' % Iu, 'W_ramp_J': '%.6g' % W,
                         'max_dE_dt_m40_lx_per_s': '%.6g' % (up*40.0),
                         'max_dE_dt_m100_lx_per_s': '%.6g' % (up*100.0)})
    fname = os.path.join(TAB, 'block09_metrics.csv')
    with open(fname, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    # численная проверка (T = 2 с, сетка 200001 точек)
    tt = np.linspace(0.0, T_REF, 200001)
    check = {}
    for func in FUNCS:
        u, up, upp, u3 = ramp(func, tt, T_REF)
        check[func] = {'I_num_s': float(np.trapezoid(u, tt)),
                       'up_max_num': float(np.abs(up).max()),
                       'upp_max_num': float(np.abs(upp).max()),
                       'u3_max_num': float(np.abs(u3).max()),
                       'up_argmax_s': float(tt[np.argmax(np.abs(up))])}
    check['exponential']['task_formula_s'] = T_REF/(1.0-math.exp(-T_REF/(T_REF/5.0))) - T_REF/5.0
    out['numeric_check_T2'] = check

    # сравнение при одинаковой пиковой скорости u'_max = 1/T_REF = 0.5 1/с
    erows = []
    for func in FUNCS:
        c = max_deriv_analytic(func, 1.0)[0]          # коэффициент: u'_max = c/T
        T_eq = c * T_REF
        up_eq, upp_eq, _ = max_deriv_analytic(func, T_eq)
        I_eq = integral_analytic(func, T_eq)
        W_eq = P_MAX * I_eq
        W_lin = P_MAX * T_REF / 2.0
        erows.append({'function': func, 'function_ru': RU[func],
                      'peak_coeff_c': '%.6g' % c, 'T_eq_s': '%.6g' % T_eq,
                      'u_prime_max_at_T_eq_1_per_s': '%.6g' % up_eq,
                      'integral_u_at_T_eq_s': '%.6g' % I_eq,
                      'W_ramp_at_T_eq_J': '%.6g' % W_eq,
                      'u_double_prime_max_at_T_eq_1_per_s2': '%.6g' % upp_eq,
                      'T_eq_over_linear': '%.6g' % c,
                      'W_over_linear': '%.6g' % (W_eq/W_lin)})
    fname = os.path.join(TAB, 'block09_equal_peak.csv')
    with open(fname, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(erows[0].keys()))
        w.writeheader()
        w.writerows(erows)
    out['equal_peak'] = erows
    out['peaks_at_T2'] = {f: list(max_deriv_analytic(f, T_REF)) for f in FUNCS}
    block9_plots(tt)
    return out


def block9_plots(tt):
    # кривые u(t) при T = 2 с
    fig, ax = plt.subplots(figsize=(6.4, 4.0))
    for func in FUNCS:
        u, _, _, _ = ramp(func, tt, T_REF)
        ax.plot(tt, u, lw=1.4, label=RU[func])
    ax.set_xlabel('t, с')
    ax.set_ylabel('u(t), отн. ед.')
    ax.set_title('Функции плавного включения, T = 2 с')
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(PLT, 'block09_curves.png'), dpi=150)
    plt.close(fig)

    # производные
    fig, axs = plt.subplots(1, 2, figsize=(9.6, 3.9))
    for func in FUNCS:
        u, up, upp, _ = ramp(func, tt, T_REF)
        axs[0].plot(tt, up, lw=1.2, label=RU[func])
        axs[1].plot(tt, upp, lw=1.2, label=RU[func])
    axs[0].set_xlabel('t, с')
    axs[0].set_ylabel("u'(t), 1/с")
    axs[0].set_title("Скорость изменения u'(t)")
    axs[1].set_xlabel('t, с')
    axs[1].set_ylabel("u''(t), 1/с²")
    axs[1].set_title("Ускорение u''(t)")
    axs[1].legend()
    fig.tight_layout()
    fig.savefig(os.path.join(PLT, 'block09_derivatives.png'), dpi=150)
    plt.close(fig)

    # пиковая скорость от T (log-log)
    fig, ax = plt.subplots(figsize=(6.4, 4.0))
    for func in FUNCS:
        ys = [max_deriv_analytic(func, T)[0] for T in DURATIONS]
        ax.loglog(DURATIONS, ys, 'o-', ms=4, lw=1.2, label=RU[func])
    ax.set_xlabel('T, с')
    ax.set_ylabel("max|u'|, 1/с")
    ax.set_title("Пиковая скорость от длительности (наклон -1)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(PLT, 'block09_peak_rate_vs_T.png'), dpi=150)
    plt.close(fig)

    # энергия от T
    fig, ax = plt.subplots(figsize=(6.4, 4.0))
    for func in FUNCS:
        ws = [P_MAX*integral_analytic(func, T) for T in DURATIONS]
        ax.plot(DURATIONS, ws, 'o-', ms=4, lw=1.2, label=RU[func])
    ax.set_xlabel('T, с')
    ax.set_ylabel('W_ramp, Дж (P_max = 100 Вт)')
    ax.set_title('Энергия перехода от длительности')
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(PLT, 'block09_energy_vs_T.png'), dpi=150)
    plt.close(fig)

    # равная пиковая скорость
    fig, axs = plt.subplots(1, 2, figsize=(9.6, 3.9))
    for func in FUNCS:
        c = max_deriv_analytic(func, 1.0)[0]
        T_eq = c*T_REF
        s = np.linspace(0.0, 1.0, 1001)
        u = ramp(func, s*T_eq, T_eq)[0]
        axs[0].plot(s, u, lw=1.2, label='%s, T_eq = %.2f с' % (RU[func], T_eq))
    axs[0].set_xlabel('t/T_eq, отн. ед.')
    axs[0].set_ylabel('u, отн. ед.')
    axs[0].set_title("Кривые при равной пиковой скорости u'_max = 0.5 1/с")
    axs[0].legend(fontsize=7)
    names = [RU[f] for f in FUNCS]
    ws = [P_MAX*integral_analytic(f, max_deriv_analytic(f, 1.0)[0]*T_REF) for f in FUNCS]
    axs[1].bar(names, ws, color='C3', alpha=0.8)
    axs[1].axhline(P_MAX*T_REF/2.0, ls='--', color='k', lw=0.8, label='линейная, T = 2 с')
    axs[1].set_ylabel('W_ramp, Дж')
    axs[1].set_title('Энергия при равной пиковой скорости')
    axs[1].tick_params(axis='x', rotation=20)
    axs[1].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(os.path.join(PLT, 'block09_equal_peak.png'), dpi=150)
    plt.close(fig)

# ============================== БЛОК 10 ==============================
FPS_LIST = [15, 25, 30]
DELAYS_MS = [50, 100, 200, 500]
CTRLS = ['hysteresis', 'P', 'PI', 'fuzzy', 'optimization']
CTRL_RU = {'hysteresis': 'пороговый с гистерезисом', 'P': 'П-регулятор',
           'PI': 'ПИ с антивиндапом', 'fuzzy': 'нечёткий Мамдани',
           'optimization': 'оптимизационный (блок 8 + мёртвая зона)'}
SCENS = ['S1_step_target', 'S2_empty_frame', 'S3_image_loss', 'S4_movement', 'S5_bg_step']
SCEN_RU = {'S1_step_target': 'появление близкой свиньи (уставка +50%)',
           'S2_empty_frame': 'исчезновение животных (пустой кадр)',
           'S3_image_loss': 'потеря изображения на 3 с',
           'S4_movement': 'движение животных (фон ±30%)',
           'S5_bg_step': 'ступень фона ±20 лк'}

E_SET0 = 60.0          # лк, номинальная уставка (середина диапазона [40, 80])
A0 = 20.0              # лк, номинал фоновой освещённости
M_NOM = 100.0          # лк, максимальный вклад светильника при u = 1 (сценарно)
TAU_DRV = 0.015        # с, постоянная времени драйвера (сценарно)
RATE_LIM = 0.5         # 1/с, ограничение скорости команды (сценарно)
NOISE_PCT = 0.02       # СКО шума = 2% от E (сценарно)
QUANT = 1.0            # лк, шаг квантования измерения (сценарно)
BAND_LO, BAND_HI = 40.0, 80.0
SW_EPS = 0.02          # порог «переключения команды»: |Δu| > 0.02
K_P = 1.0              # базовый коэффициент П-части
K_I = 0.5              # 1/с, базовый коэффициент И-части


def f_nonlin(u, ftype):
    u = np.clip(u, 0.0, 1.0)
    if ftype == 'linear':
        return u
    if ftype == 'pow09':
        return u**0.9
    raise ValueError(ftype)


def T_sim_of(name):
    return {'S1_step_target': 45.0, 'S2_empty_frame': 35.0, 'S3_image_loss': 40.0,
            'S4_movement': 60.0, 'S5_bg_step': 60.0}[name]


def build_scenario(name, t):
    n = len(t)
    a = np.full(n, A0)
    m = np.full(n, M_NOM)
    E_set = np.full(n, E_SET0)
    empty = np.zeros(n, bool)
    outage = np.zeros(n, bool)
    if name == 'S1_step_target':
        E_set[t >= 20.0] = 90.0            # скачок требуемого света +50%
    elif name == 'S2_empty_frame':
        empty[t >= 15.0] = True
    elif name == 'S3_image_loss':
        outage[(t >= 20.0) & (t < 23.0)] = True
    elif name == 'S4_movement':
        # синусоидальные изменения ±30% от номинала с периодами 12 и 26 с (10-30 с, сценарно)
        a = A0*(1.0 + 0.15*np.sin(2.0*np.pi*t/12.0) + 0.15*np.sin(2.0*np.pi*t/26.0))
    elif name == 'S5_bg_step':
        a = a.copy()
        a[t >= 20.0] += 20.0
        a[t >= 40.0] -= 20.0
    return a, m, E_set, empty, outage


# --- нечёткий регулятор Мамдани: 5x5 правил, треугольные ФП ---
FUZZY_C = np.array([-1.0, -0.5, 0.0, 0.5, 1.0])   # центры термов: NB, NS, Z, PS, PB
# Таблица правил: строки - ошибка e, столбцы - производная de, значение - номер терма du
# e = (E_set - s)/60 лк (NB = сильно ниже уставки), de нормирована на 30 лк/с
FUZZY_RULES = {(0,0):0,(0,1):0,(0,2):0,(0,3):1,(0,4):2,
               (1,0):0,(1,1):0,(1,2):1,(1,3):2,(1,4):3,
               (2,0):0,(2,1):1,(2,2):2,(2,3):3,(2,4):4,
               (3,0):1,(3,1):2,(3,2):3,(3,3):4,(3,4):4,
               (4,0):2,(4,1):3,(4,2):4,(4,3):4,(4,4):4}
FUZZY_GRID = np.linspace(-1.0, 1.0, 201)
FUZZY_TERM = np.maximum(0.0, 1.0 - np.abs(FUZZY_GRID[None, :] - FUZZY_C[:, None])/0.5)


def tri_mu(x, centers):
    return np.maximum(0.0, 1.0 - np.abs(x - centers)/0.5)


def mamdani_centroid(e_f, de_f):
    """Мамдани: импликация min, агрегирование max, дефаззификация по центроиду."""
    me = tri_mu(e_f, FUZZY_C)
    md = tri_mu(de_f, FUZZY_C)
    agg = np.zeros_like(FUZZY_GRID)
    for i in range(5):
        for j in range(5):
            w = min(float(me[i]), float(md[j]))
            if w > 1e-12:
                agg = np.maximum(agg, np.minimum(w, FUZZY_TERM[FUZZY_RULES[(i, j)]]))
    tot = float(agg.sum())
    return 0.0 if tot <= 1e-12 else float((FUZZY_GRID*agg).sum()/tot)


def make_ctrl(name, dt, n_d, k_p=K_P, k_i=K_I, tau_f=0.0, ftype='linear'):
    return dict(name=name, dt=dt, n_d=n_d, k_p=k_p, k_i=k_i, tau_f=tau_f, ftype=ftype,
                integ=0.0, prev_e_f=0.0, u_prev=0.0, a_hat=A0, e_filt=None,
                alpha=1.0-math.exp(-dt/max(3.0*n_d*dt, 0.25)))


def ctrl_step(st, s_d, u_d, E_set, empty):
    """Шаг контроллера. s_d - задержанное измерение (None - данных нет),
    u_d - фактическая команда на момент этого измерения."""
    dt = st['dt']
    if empty:
        # пустой кадр: плавный сход к нулю с ограниченной скоростью + сброс интегратора
        st['integ'] = 0.0
        st['u_prev'] = max(st['u_prev'] - RATE_LIM*dt, 0.0)
        return float(st['u_prev'])
    if s_d is None:
        return float(st['u_prev'])          # удержание команды
    s = s_d
    if st['tau_f'] > 0.0:
        # EWMA-сглаживание измерения (используется в демонстрации стабилизации)
        al = 1.0 - math.exp(-dt/st['tau_f'])
        st['e_filt'] = s if st['e_filt'] is None else st['e_filt'] + al*(s - st['e_filt'])
        s = float(st['e_filt'])
    name = st['name']
    if name == 'hysteresis':
        if s < E_set - 5.0:
            st['u_prev'] += 0.025
        elif s > E_set + 5.0:
            st['u_prev'] -= 0.025
        st['u_prev'] = float(np.clip(st['u_prev'], 0.0, 1.0))
        return float(st['u_prev'])
    if name == 'P':
        e = (E_set - s)/M_NOM
        st['u_prev'] = float(np.clip(st['k_p']*e, 0.0, 1.0))
        return float(st['u_prev'])
    if name == 'PI':
        e = (E_set - s)/M_NOM
        st['integ'] += st['k_i']*e*dt
        u_raw = st['k_p']*e + st['integ']
        # антивиндап: conditional integration + clamping
        if u_raw > 1.0 and e > 0.0:
            st['integ'] -= st['k_i']*e*dt
        if u_raw < 0.0 and e < 0.0:
            st['integ'] -= st['k_i']*e*dt
        st['u_prev'] = float(np.clip(u_raw, 0.0, 1.0))
        return float(st['u_prev'])
    if name == 'fuzzy':
        e_f = float(np.clip((E_set - s)/60.0, -1.0, 1.0))
        de_f = float(np.clip((e_f - st['prev_e_f'])/dt/30.0, -1.0, 1.0))
        st['prev_e_f'] = e_f
        du = mamdani_centroid(e_f, de_f)*0.5*dt      # |du| <= 0.5*dt: в пределах rate limiter
        st['u_prev'] = float(np.clip(st['u_prev'] + du, 0.0, 1.0))
        return float(st['u_prev'])
    if name == 'optimization':
        # сглаженная оценка фона a_hat из задержанной пары (s, u)
        a_meas = s_d - M_NOM*f_nonlin(u_d, st['ftype'])
        st['a_hat'] += st['alpha']*(a_meas - st['a_hat'])
        u_star = float(np.clip((E_set - st['a_hat'])/M_NOM, 0.0, 1.0))
        if abs(s_d - E_set) < 2.0:
            return float(st['u_prev'])          # мёртвая зона ±2 лк
        st['u_prev'] = float(np.clip(st['u_prev'] + float(np.clip(
            u_star - st['u_prev'], -RATE_LIM*dt, RATE_LIM*dt)), 0.0, 1.0))
        return float(st['u_prev'])
    raise ValueError(name)


def simulate(ctrl_name, fps, delay_ms, scen, ftype='linear', k_p=K_P, k_i=K_I, tau_f=0.0):
    dt = 1.0/fps
    n_d = int(math.floor(delay_ms/1000.0/dt + 0.5))     # round-half-up до целых тактов
    T_sim = T_sim_of(scen)
    n = int(round(T_sim/dt))
    t = np.arange(n)*dt
    a, m, E_set, empty, outage = build_scenario(scen, t)
    st = make_ctrl(ctrl_name, dt, n_d, k_p=k_p, k_i=k_i, tau_f=tau_f, ftype=ftype)
    u_raw = np.zeros(n)
    u_lim = np.zeros(n)
    u = np.zeros(n)
    E = np.zeros(n)
    s = np.full(n, np.nan)
    a_drv = math.exp(-dt/TAU_DRV)
    t_ostart = None
    switches = 0
    for k in range(n):
        E[k] = a[k] + m[k]*f_nonlin(u[k-1] if k > 0 else 0.0, ftype)
        if outage[k]:
            if t_ostart is None:
                t_ostart = t[k]
        else:
            s[k] = np.round(E[k] + RNG.normal(0.0, NOISE_PCT*max(E[k], 1.0)))
            t_ostart = None
        if outage[k]:
            # потеря изображения: удержание u; watchdog после 2 с без измерений - затухание 0.2 1/с
            u_raw[k] = u_raw[k-1] if k > 0 else 0.0
            if t[k] - t_ostart > 2.0:
                u_raw[k] = max(u_raw[k] - 0.2*dt, 0.0)
        else:
            s_d = s[k-n_d] if k >= n_d and not np.isnan(s[k-n_d]) else None
            # измерение s[k-n_d] создано командой u[k-n_d-1] (один такт объекта)
            u_d = u[k-n_d-1] if k >= n_d+1 else 0.0
            u_raw[k] = ctrl_step(st, s_d, u_d, float(E_set[k]), bool(empty[k]))
            if k > 0 and abs(u_raw[k] - u_raw[k-1]) > SW_EPS:
                switches += 1
        # ограничение скорости команды (входит в модель драйвера)
        prev = u_lim[k-1] if k > 0 else 0.0
        u_lim[k] = float(np.clip(u_raw[k], prev - RATE_LIM*dt, prev + RATE_LIM*dt))
        u_lim[k] = float(np.clip(u_lim[k], 0.0, 1.0))
        # апериодическое звено драйвера
        u[k] = a_drv*(u[k-1] if k > 0 else 0.0) + (1.0-a_drv)*u_lim[k]
        st['u_prev'] = float(u_raw[k])
    return dict(t=t, a=a, m=m, E_set=E_set, u_raw=u_raw, u_lim=u_lim, u=u, E=E, s=s,
                switches=switches, n_d=n_d, dt=dt)


def smooth(x, dt, win=0.5):
    """Центрированное скользящее среднее без краевого смещения (края - репликация)."""
    nw = max(int(round(win/dt)), 1)
    kern = np.ones(nw)/nw
    xp = np.pad(x, (nw//2, nw - nw//2 - 1), mode='edge')
    return np.convolve(xp, kern, mode='valid')


def settle_time(t, xs, t0, t1, final, band):
    """Время входа в полосу ±band вокруг final в окне [t0, t1] (по сглаженному сигналу);
    t1 = None - до конца записи. NaN, если не установилось."""
    idx = int(np.searchsorted(t, t0))
    i1 = len(t) if t1 is None else int(np.searchsorted(t, t1))
    for k in range(idx, i1):
        if np.all(np.abs(xs[k:i1] - final) <= band):
            return t[k] - t0
    return np.nan


def scenario_metrics(res, scen):
    t, u, E = res['t'], res['u'], res['E']
    dt = res['dt']
    Es = smooth(E, dt)
    energy = float(P_MAX*np.trapezoid(u, t))
    switches = int(res['switches'])
    if scen == 'S1_step_target':
        mask = t < 20.0
        in_band = float(np.mean((E[mask] >= BAND_LO) & (E[mask] <= BAND_HI)))
        t_settle = settle_time(t, Es, 20.0, None, 90.0, 4.0)
        tail = Es[t >= 20.0]
        ov = max(0.0, float(tail.max() - 90.0))/30.0*100.0
    elif scen == 'S2_empty_frame':
        mask = t < 15.0
        in_band = float(np.mean((E[mask] >= BAND_LO) & (E[mask] <= BAND_HI)))
        t_settle = np.nan
        i0 = int(np.searchsorted(t, 15.0))
        for k in range(i0, len(t)):
            if u[k] < 0.05:
                t_settle = t[k] - 15.0
                break
        ov = np.nan
    elif scen == 'S3_image_loss':
        in_band = float(np.mean((E >= BAND_LO) & (E <= BAND_HI)))
        t_settle = settle_time(t, Es, 23.0, None, 60.0, 3.0)
        ov = np.nan
    elif scen == 'S4_movement':
        in_band = float(np.mean((E >= BAND_LO) & (E <= BAND_HI)))
        t_settle = np.nan
        ov = np.nan
    elif scen == 'S5_bg_step':
        in_band = float(np.mean((E >= BAND_LO) & (E <= BAND_HI)))
        # две ступени (t=20 и t=40): установление оценивается в каждом окне отдельно.
        # Полоса ±8 лк (40% ступени): строгая ±10% (2 лк) недостижима при шуме 1.2 лк,
        # квантовании 1 лк и m = 100 лк (остаточные выбросы 3-7 лк).
        t1_ = settle_time(t, Es, 20.0, 40.0, 60.0, 8.0)
        t2_ = settle_time(t, Es, 40.0, None, 60.0, 8.0)
        t_settle = float(np.maximum(t1_, t2_))
        ov1 = max(0.0, float(60.0 - Es[(t >= 20.0) & (t < 40.0)].min()))/20.0*100.0
        ov2 = max(0.0, float(Es[t >= 40.0].max() - 60.0))/20.0*100.0
        ov = max(ov1, ov2)
    else:
        raise ValueError(scen)
    return dict(t_settle_s=t_settle, overshoot_pct=ov, switches=switches,
                energy_J=energy, in_band_frac=in_band)


def block10():
    out = {}
    rows, ts_rows = [], []
    for ctrl in CTRLS:
        for fps in FPS_LIST:
            for dms in DELAYS_MS:
                per = {}
                for scen in SCENS:
                    res = simulate(ctrl, fps, dms, scen)
                    mm = scenario_metrics(res, scen)
                    per[scen] = mm
                    ts_rows.append({'controller': ctrl, 'controller_ru': CTRL_RU[ctrl], 'fps': fps,
                                    'delay_ms': dms, 'n_d_ticks': res['n_d'],
                                    'scenario': scen, 'scenario_ru': SCEN_RU[scen],
                                    't_settle_s': ('' if math.isnan(mm['t_settle_s']) else '%.6g' % mm['t_settle_s']),
                                    'overshoot_pct': ('' if math.isnan(mm['overshoot_pct']) else '%.6g' % mm['overshoot_pct']),
                                    'switches': mm['switches'],
                                    'energy_J': '%.6g' % mm['energy_J'],
                                    'in_band_frac': '%.6g' % mm['in_band_frac']})
                # метрика установления применима к 4 ступенчатым сценариям (S4 - слежение, без неё)
                step_scens = [s for s in ('S1_step_target', 'S2_empty_frame', 'S3_image_loss',
                                           'S5_bg_step')]
                tv = [per[s]['t_settle_s'] for s in step_scens if not math.isnan(per[s]['t_settle_s'])]
                ovs = [mm['overshoot_pct'] for mm in per.values() if not math.isnan(mm['overshoot_pct'])]
                n_nan_t = len(step_scens) - len(tv)
                mean_t = float(np.mean(tv)) if tv else 0.0
                # штраф за неустановившиеся сценарии: +12 с за каждый (масштаб окна сценария)
                t_pen = mean_t + n_nan_t*12.0
                rows.append({'controller': ctrl, 'controller_ru': CTRL_RU[ctrl], 'fps': fps,
                             'delay_ms': dms, 'n_d_ticks': res['n_d'],
                             'n_settled_scenarios': len(tv),
                             'mean_t_settle_s': ('' if not tv else '%.6g' % mean_t),
                             't_settle_penalty_s': '%.6g' % t_pen,
                             'max_overshoot_pct': '%.6g' % (max(ovs) if ovs else 0.0),
                             'total_switches': sum(mm['switches'] for mm in per.values()),
                             'mean_energy_J': '%.6g' % float(np.mean([mm['energy_J'] for mm in per.values()])),
                             'mean_in_band_frac': '%.6g' % float(np.mean([mm['in_band_frac'] for mm in per.values()]))})
    # композитная оценка (0..1, больше = лучше)
    maxE = max(float(r['mean_energy_J']) for r in rows)
    maxSw = max(int(r['total_switches']) for r in rows)
    for r in rows:
        inb = float(r['mean_in_band_frac'])
        e_n = float(r['mean_energy_J'])/maxE
        sw_n = r['total_switches']/maxSw
        t_n = min(float(r['t_settle_penalty_s'])/60.0, 1.0)
        ov_n = min(float(r['max_overshoot_pct'])/100.0, 1.0)
        r['score'] = 0.35*inb + 0.20*(1.0-e_n) + 0.15*(1.0-sw_n) + 0.15*(1.0-t_n) + 0.15*(1.0-ov_n)
        r['score'] = '%.6g' % r['score']
    rows_sorted = sorted(rows, key=lambda r: -float(r['score']))
    with open(os.path.join(TAB, 'block10_controller_comparison.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows_sorted)
    with open(os.path.join(TAB, 'block10_time_series_metrics.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(ts_rows[0].keys()))
        w.writeheader()
        w.writerows(ts_rows)
    out['top10'] = rows_sorted[:10]
    best = {}
    for ctrl in CTRLS:
        rs = [r for r in rows if r['controller'] == ctrl]
        b = max(rs, key=lambda r: float(r['score']))
        best[ctrl] = {k: b[k] for k in ('fps', 'delay_ms', 'n_d_ticks', 'n_settled_scenarios',
                                        'mean_t_settle_s', 'max_overshoot_pct', 'total_switches',
                                        'mean_energy_J', 'mean_in_band_frac', 'score')}
    out['best_per_controller'] = best
    # вариант нелинейности f(u) = u^0.9 (показательный)
    rA = simulate('P', 25, 100, 'S1_step_target', ftype='linear')
    rB = simulate('P', 25, 100, 'S1_step_target', ftype='pow09')
    mA = scenario_metrics(rA, 'S1_step_target')
    mB = scenario_metrics(rB, 'S1_step_target')
    out['pow09'] = {'linear': mA, 'pow09': mB}
    # запас по фазе контура с чистым запаздыванием (П-часть)
    pm = {}
    for kp in (1.0, 1.5, 2.0, 3.0):
        for fps in FPS_LIST:
            dt = 1.0/fps
            if kp <= 1.0:
                wc = 0.0
                dcrit = math.inf
                pm0 = 180.0
            else:
                wc = math.sqrt(kp*kp-1.0)/TAU_DRV
                dcrit = (math.pi - math.atan(wc*TAU_DRV))/wc - dt/2.0
                pm0 = 180.0 - math.degrees(math.atan(wc*TAU_DRV)) - math.degrees(wc*dt/2.0)
            pm['%.1f@%d' % (kp, fps)] = {'wc_rad_s': '%.6g' % wc,
                                         'D_crit_ms': ('inf' if math.isinf(dcrit) else '%.6g' % (dcrit*1000.0)),
                                         'PM_at_D0_deg': '%.6g' % pm0}
    out['phase_margin'] = pm
    # демонстрация раскачки (K_p = 3.0, D = 500 мс) против стабилизации
    r1 = simulate('P', 25, 500, 'S5_bg_step', k_p=3.0)
    r2 = simulate('PI', 25, 500, 'S5_bg_step', k_p=1.0, k_i=0.5, tau_f=0.3)
    tail = r1['t'] >= 20.0
    u1 = r1['u'][tail]
    peaks = int(np.sum((u1[1:-1] > u1[:-2]) & (u1[1:-1] > u1[2:])))
    out['osc'] = {
        'P_kp3': {'switches': r1['switches'],
                  'E_min_lx': float(r1['E'][tail].min()),
                  'E_max_lx': float(r1['E'][tail].max()),
                  'u_span': float(u1.max() - u1.min()),
                  'limit_cycle_period_s': ('%.6g' % (40.0/max(peaks, 1))),
                  'energy_J': float(P_MAX*np.trapezoid(r1['u'], r1['t']))},
        'PI_stable': {'switches': r2['switches'],
                      'E_min_lx': float(r2['E'][tail].min()),
                      'E_max_lx': float(r2['E'][tail].max()),
                      'u_span': float(r2['u'][tail].max() - r2['u'][tail].min()),
                      'energy_J': float(P_MAX*np.trapezoid(r2['u'], r2['t']))}}
    block10_plots(rows, r1, r2)
    return out


def block10_plots(rows, r1, r2):
    # витрина 2x2: S1 при 25 к/с и 100 мс (П, ПИ, нечёткий, оптимизационный)
    fig, axs = plt.subplots(2, 2, figsize=(11.0, 6.8))
    for ax, ctrl in zip(axs.ravel(), ['P', 'PI', 'fuzzy', 'optimization']):
        res = simulate(ctrl, 25, 100, 'S1_step_target')
        ax2 = ax.twinx()
        ax.plot(res['t'], res['u'], color='C0', lw=1.2, label='u(t)')
        ax2.plot(res['t'], res['E'], color='C1', lw=0.9, label='E(t), лк')
        ax2.plot(res['t'], res['E_set'], '--', color='C2', lw=0.9, label='уставка')
        ax2.axhspan(BAND_LO, BAND_HI, color='green', alpha=0.07)
        ax.set_xlabel('t, с')
        ax.set_ylabel('u, отн. ед.')
        ax2.set_ylabel('E, лк')
        ax.set_ylim(0.0, 1.05)
        ax.set_title(CTRL_RU[ctrl])
        h1, l1 = ax.get_legend_handles_labels()
        h2, l2 = ax2.get_legend_handles_labels()
        ax.legend(h1+h2, l1+l2, loc='center right', fontsize=7)
    fig.suptitle('Сценарий S1 (уставка +50% при t = 20 с), 25 к/с, задержка 100 мс')
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    fig.savefig(os.path.join(PLT, 'block10_showcase.png'), dpi=150)
    plt.close(fig)

    # раскачка против стабилизации
    fig, axs = plt.subplots(2, 1, figsize=(9.6, 6.6), sharex=True)
    for ax, (res, lab) in zip(axs, [(r1, 'П-регулятор, K_p = 3.0 (раскачка)'),
                                    (r2, 'ПИ K_p = 1.0, K_i = 0.5 1/с + EWMA 0.3 с + rate limiter')]):
        ax2 = ax.twinx()
        ax.plot(res['t'], res['u'], color='C0', lw=1.0, label='u(t)')
        ax2.plot(res['t'], res['E'], color='C1', lw=0.8, label='E(t), лк')
        ax2.axhspan(BAND_LO, BAND_HI, color='green', alpha=0.07)
        ax.set_ylabel('u, отн. ед.')
        ax2.set_ylabel('E, лк')
        ax.set_ylim(-0.05, 1.05)
        ax.set_title(lab)
        h1, l1 = ax.get_legend_handles_labels()
        h2, l2 = ax2.get_legend_handles_labels()
        ax.legend(h1+h2, l1+l2, loc='upper right', fontsize=7)
    axs[-1].set_xlabel('t, с')
    fig.suptitle('Ступень фона +20 лк при t = 20 с; 25 к/с, задержка 500 мс')
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    fig.savefig(os.path.join(PLT, 'block10_oscillation.png'), dpi=150)
    plt.close(fig)

    # зависимость от задержки (25 к/с)
    fig, axs = plt.subplots(1, 2, figsize=(9.6, 3.9))
    for ctrl in CTRLS:
        rs = sorted([r for r in rows if r['controller'] == ctrl and r['fps'] == 25],
                    key=lambda r: r['delay_ms'])
        xs = [r['delay_ms'] for r in rs]
        ys_t = [float(r['t_settle_penalty_s']) for r in rs]
        ys_o = [float(r['max_overshoot_pct']) for r in rs]
        axs[0].plot(xs, ys_t, 'o-', ms=4, label=CTRL_RU[ctrl])
        axs[1].plot(xs, ys_o, 'o-', ms=4, label=CTRL_RU[ctrl])
    axs[0].set_xlabel('Задержка D, мс')
    axs[0].set_ylabel('t_settle (со штрафом), с')
    axs[0].set_title('Время установления от задержки (25 к/с)')
    axs[1].set_xlabel('Задержка D, мс')
    axs[1].set_ylabel('Перерегулирование, %')
    axs[1].set_title('Перерегулирование от задержки (25 к/с)')
    axs[1].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(os.path.join(PLT, 'block10_delay_sweep.png'), dpi=150)
    plt.close(fig)

# ============================== БЛОК 11 ==============================
def block11():
    out = {}
    I0, h = 400.0, 2.0                    # кд; м
    HFOV, VFOV = 60.0, 40.0               # град
    W = 2.0*h*math.tan(math.radians(HFOV/2.0))
    L = 2.0*h*math.tan(math.radians(VFOV/2.0))
    S = W*L
    E_center = I0/h**2
    xs = [-W/2.0, 0.0, W/2.0]
    ys = [-L/2.0, 0.0, L/2.0]
    pts = []
    for y in ys:
        for x in xs:
            rho = math.hypot(x, y)
            th = math.degrees(math.atan2(rho, h))
            d = h/math.cos(math.radians(th))
            cth = math.cos(math.radians(th))
            E_lam = I0*cth**4/h**2        # ламбертовский: I(th)=I0*cos, E=I0*cos^4/h^2
            E_iso = I0*cth**3/h**2        # изотропный: I(th)=I0, E=I0*cos^3/h^2
            pts.append({'x_m': '%.6g' % x, 'y_m': '%.6g' % y, 'theta_deg': '%.6g' % th,
                        'd_m': '%.6g' % d, 'E_lambert_lx': '%.6g' % E_lam,
                        'E_isotropic_lx': '%.6g' % E_iso})
    out['frame'] = {'W_m': '%.6g' % W, 'L_m': '%.6g' % L, 'S_m2': '%.6g' % S,
                    'E_center_lx': '%.6g' % E_center}
    out['points'] = pts

    # heatmap с отметками контрольных точек
    gx = np.linspace(-W/2.0, W/2.0, 101)
    gy = np.linspace(-L/2.0, L/2.0, 101)
    XX, YY = np.meshgrid(gx, gy)
    rho = np.hypot(XX, YY)
    cth = h/np.sqrt(rho**2 + h**2)
    Elam = I0*cth**4/h**2
    Eiso = I0*cth**3/h**2
    fig, axs = plt.subplots(1, 2, figsize=(11.0, 4.4))
    for ax, Z, title in ((axs[0], Elam, 'Ламбертовский источник, E = I0·cos⁴θ/h²'),
                         (axs[1], Eiso, 'Изотропный источник, E = I0·cos³θ/h²')):
        im = ax.pcolormesh(XX, YY, Z, shading='auto', cmap='viridis')
        fig.colorbar(im, ax=ax, label='E, лк')
        for p in pts:
            ax.plot(float(p['x_m']), float(p['y_m']), 'o', ms=4, mfc='white', mec='black', mew=0.6)
        ax.set_xlabel('x, м')
        ax.set_ylabel('y, м')
        ax.set_title(title)
        ax.set_aspect('equal')
    fig.suptitle('Контрольный пример №1: I0 = 400 кд, h = 2 м, HFOV 60° × VFOV 40°')
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(os.path.join(PLT, 'block11_check1_map.png'), dpi=150)
    plt.close(fig)

    # контрольные примеры 2-3: проверка по results_cases.csv (блок 8, другой агент)
    cand = [os.path.join(BASE, 'tables', 'results_cases.csv'),
            os.path.join(BASE, 'results_cases.csv'),
            os.path.join(BASE, 'inputs', 'results_cases.csv')]
    found = next((p for p in cand if os.path.exists(p)), None)
    b8 = {'results_file': found, 'verified': None, 'own_calc': {}}
    scen12 = {1: [(20.0, 100.0), (10.0, 40.0)], 2: [(20.0, 100.0), (20.0, 40.0)]}
    for sc, animals in scen12.items():
        lo, hi = 0.0, 1.0
        for (aa, mm) in animals:
            lo = max(lo, (40.0-aa)/mm)
            hi = min(hi, (80.0-aa)/mm)
        if lo <= hi:
            status, u_star = 'ok_all', lo       # минимум энергии в допустимом диапазоне
        else:
            status = 'partial'
            cands = set()
            for (aa, mm) in animals:
                for b in ((40.0-aa)/mm, (80.0-aa)/mm):
                    if 0.0 <= b <= 1.0:
                        cands.add(round(b, 6))
            cands.add(0.0)
            best_u, best_cnt = 0.0, -1
            for uu in sorted(cands):
                cnt = sum(1 for (aa, mm) in animals if 40.0 <= aa + mm*uu <= 80.0)
                if cnt > best_cnt:
                    best_u, best_cnt = uu, cnt
            u_star = best_u
        b8['own_calc'][str(sc)] = {'lo': '%.6g' % lo, 'hi': '%.6g' % hi,
                                   'u_star': '%.6g' % u_star, 'status': status}
    if found:
        try:
            with open(found, newline='', encoding='utf-8') as f:
                rdr = list(csv.DictReader(f))
            v = {}
            for sc in ('1', '2'):
                r = next((r for r in rdr if str(r.get('scenario', '')) == sc), None)
                if r is not None:
                    keys = {k.lower(): k for k in r.keys()}
                    def get(key, r=r, keys=keys):
                        return r.get(keys.get(key, ''))
                    v[sc] = {'u_star': get('u_star') or get('u_opt') or get('u'),
                             'status': get('status')}
            b8['verified'] = v
        except Exception as ex:
            b8['verified'] = {'error': str(ex)}
    out['block8'] = b8
    return out


def main():
    print('python_version:', sys.version.split()[0])
    print('numpy:', np.__version__, 'matplotlib:', matplotlib.__version__)
    for mod in ('scipy', 'pandas'):
        try:
            m = __import__(mod)
            print(mod + ':', m.__version__)
        except ImportError:
            print(mod + ': not installed')
    print('--- BLOCK 9 ---')
    b9 = block9()
    print('BLOCK9_PEAKS_T2:', json.dumps(b9['peaks_at_T2']))
    print('BLOCK9_NUMCHECK:', json.dumps(b9['numeric_check_T2']))
    print('--- BLOCK 10 ---')
    b10 = block10()
    print('BLOCK10_TOP10:', json.dumps(b10['top10'], ensure_ascii=False))
    print('BLOCK10_BEST_PER_CONTROLLER:', json.dumps(b10['best_per_controller'], ensure_ascii=False))
    print('BLOCK10_POW09:', json.dumps(b10['pow09'], ensure_ascii=False, default=str))
    print('BLOCK10_PM:', json.dumps(b10['phase_margin']))
    print('BLOCK10_OSC:', json.dumps(b10['osc'], ensure_ascii=False))
    print('--- BLOCK 11 ---')
    b11 = block11()
    print('BLOCK11:', json.dumps(b11, ensure_ascii=False))
    print('DONE')


if __name__ == '__main__':
    main()


