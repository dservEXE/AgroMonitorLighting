# -*- coding: utf-8 -*-
"""
АгроМонитор - блоки 6 и 7 (воспроизводимые расчёты).
Блок 6: полная модель формирования RGB-кадра с единицами измерений,
численный пример (E=50 лк, тёплый белый 3000 K, rho=0.18, F=2.0, t=5 мс,
ISO100, QE=0.5, пиксель 3.45 мкм, 12-бит АЦП), калибровка DN -> E,
взаимодействие автоэкспозиции (AE) и регулятора светильника.
Блок 7: нормированный индекс качества маски животного Qi, суббаллы,
три варианта агрегации, пример на трёх синтетических масках.
ВСЕ параметры камеры - СЦЕНАРНЫЕ ДОПУЩЕНИЯ (входной JSON: null).
SEED = 20261223. numpy 2.5.5, scipy 1.18.1, pandas 3.1.2, matplotlib 3.11.2.
"""
import csv
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import scipy

SEED = 20261223
rng = np.random.default_rng(SEED)

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAB = os.path.join(BASE, "tables")
PLT = os.path.join(BASE, "plots")
os.makedirs(TAB, exist_ok=True)
os.makedirs(PLT, exist_ok=True)

print("numpy", np.__version__, "| scipy", scipy.__version__,
      "| pandas", pd.__version__, "| matplotlib", matplotlib.__version__)

# ------------------ физические константы ------------------
H_PLANCK = 6.62607015e-34   # Дж*с
C_LIGHT = 2.99792458e8      # м/с
K_BOLTZ = 1.380649e-23      # Дж/К
K_M = 683.0                 # лм/Вт, максимум фотопической световой эффективности

# ------------------ спектры ------------------
WL = np.arange(380.0, 781.0, 1.0)   # нм
LAM = WL * 1e-9                     # м


def photopic(lam_nm):
    # гауссова аппроксимация CIE 1924 V(lambda) (Wyszecki-Stiles)
    v = 1.019 * np.exp(-285.4e-6 * (lam_nm - 559.0) ** 2)
    return np.where((lam_nm >= 400.0) & (lam_nm <= 700.0), v, 0.0)


V_LAMBDA = photopic(WL)


def planck(lam_m, T):
    # спектральная яркость АЧТ, Вт/(м2*ср*м)
    return (2.0 * H_PLANCK * C_LIGHT ** 2 / lam_m ** 5) / \
        (np.exp(H_PLANCK * C_LIGHT / (lam_m * K_BOLTZ * T)) - 1.0)


T_CCT = 3000.0       # K, тёплый белый (сценарное допущение; JSON: 2200-6500 K)
B_BB = planck(LAM, T_CCT)          # Вт/(м2*ср*м)
E_V_TARGET = 50.0                  # лк (сценарное допущение)
INTEG_VB = np.trapezoid(V_LAMBDA * B_BB, LAM)          # Вт/(м2*ср)
S_SCALE = E_V_TARGET / (K_M * INTEG_VB)                # ср^-1
E_SPEC = S_SCALE * B_BB * 1e-9                         # Вт/(м2*нм)
E_V_CHECK = K_M * np.trapezoid(V_LAMBDA * E_SPEC, WL)  # лк (проверка)
VIS_MASK = ((WL >= 400.0) & (WL <= 700.0)).astype(float)
E_TOTAL_VIS = np.trapezoid(E_SPEC * VIS_MASK, WL)      # Вт/м2 (400-700 нм)
K_EFF = E_V_TARGET / E_TOTAL_VIS                       # лм/Вт

# ---------- спектральная чувствительность каналов (сценарное допущение) ----------
CFA = {"R": (610.0, 45.0), "G": (540.0, 42.0), "B": (460.0, 40.0)}
Q_PEAK = 0.5   # пиковый квантовый выход, электронов на фотон (сценарное)
IRCUT = (WL <= 700.0).astype(float)   # ИК-фильтр 700 нм (сценарное допущение)
Q_BAND = {c: Q_PEAK * np.exp(-(WL - mu) ** 2 / (2.0 * sg ** 2)) * IRCUT
          for c, (mu, sg) in CFA.items()}

# ---------- параметры примера (все - сценарные допущения) ----------
RHO = 0.18       # серая карта, Ламберт
F_NUM = 2.0      # диафрагменное число
TAU = 0.90       # пропускание объектива
T_EXP = 5.0e-3   # с
PITCH = 3.45e-6  # м
A_PIX = PITCH ** 2          # м2
FWC = 10000.0               # e-, полная ёмкость пикселя (сценарное)
DN_MAX = 2.0 ** 12 - 1.0    # 4095
OFFSET = 64.0               # ДН, уровень чёрного (сценарное)
GAIN_DB = 0.0               # ISO 100 (сценарное)


def omega_pupil(F):
    a = np.arctan(1.0 / (2.0 * F))
    return 2.0 * np.pi * (1.0 - np.cos(a))


OMEGA = omega_pupil(F_NUM)
OMEGA_APPROX = np.pi / (4.0 * F_NUM ** 2)

GEO = RHO * TAU / (4.0 * F_NUM ** 2)   # общий геометрический коэффициент


def sens_irradiance(c):
    return GEO * np.trapezoid(E_SPEC * Q_BAND[c], WL)   # Вт/м2


def electrons(c):
    return T_EXP * A_PIX * GEO * \
        np.trapezoid(E_SPEC * Q_BAND[c] * LAM / (H_PLANCK * C_LIGHT), WL)  # e-


E_SENS = {c: sens_irradiance(c) for c in CFA}
N_E = {c: electrons(c) for c in CFA}
LAM_BAR = {c: float(np.trapezoid(E_SPEC * Q_BAND[c] * WL, WL) /
                   np.trapezoid(E_SPEC * Q_BAND[c], WL)) for c in CFA}
K_CONV = FWC / DN_MAX   # e-/ДН
DN_RAW = {c: min(N_E[c] / K_CONV + OFFSET, DN_MAX) for c in CFA}

WB_TYP = {"R": 1.4, "G": 1.0, "B": 2.0}                 # сценарное допущение
WB_IDEAL = {"R": N_E["G"] / N_E["R"], "G": 1.0, "B": N_E["G"] / N_E["B"]}


def apply_wb(dn, gains):
    return {c: gains[c] * (dn[c] - OFFSET) + OFFSET for c in CFA}


DN_WB_TYP = apply_wb(DN_RAW, WB_TYP)
DN_WB_IDEAL = apply_wb(DN_RAW, WB_IDEAL)


def to_8bit(dn):
    return {c: round(dn[c] / 16.0) for c in CFA}


DN8 = to_8bit(DN_WB_IDEAL)


def gamma_curve(v, g=2.2):
    return 255.0 * (v / 255.0) ** (1.0 / g)


def srgb_curve(v):
    x = v / 255.0
    y = np.where(x <= 0.0031308, 12.92 * x,
                 1.055 * np.power(x, 1.0 / 2.4) - 0.055)
    return float(255.0 * y)


DN_GAMMA = {c: gamma_curve(DN8[c]) for c in CFA}
DN_SRGB = {c: srgb_curve(DN8[c]) for c in CFA}

SLOPE_R_E = N_E["R"] / E_V_TARGET            # e-/лк
SLOPE_G_E = N_E["G"] / E_V_TARGET
SLOPE_B_E = N_E["B"] / E_V_TARGET
E_SAT_R = (DN_MAX - OFFSET) * K_CONV / SLOPE_R_E   # лк
E_SAT_G = (DN_MAX - OFFSET) * K_CONV / SLOPE_G_E
E_SAT_B = (DN_MAX - OFFSET) * K_CONV / SLOPE_B_E

L555 = RHO * E_SPEC[int(555 - 380)] / np.pi   # Вт/(м2*ср*нм)

print("=== Блок 6: численный пример (все параметры - сценарные допущения) ===")
print("E_v = {0:.1f} лк (проверка {1:.4f}), T = {2:.0f} K".format(E_V_TARGET, E_V_CHECK, T_CCT))
print("s = {0:.3e} | E_vis(400-700) = {1:.4f} Вт/м2 | K_eff = {2:.1f} лм/Вт".format(S_SCALE, E_TOTAL_VIS, K_EFF))
print("Omega = {0:.5f} ср (прибл. {1:.5f} ср), GEO = {2:.5f}".format(OMEGA, OMEGA_APPROX, GEO))
for c in CFA:
    print("{0}: E_sens = {1:.4e} Вт/м2 | lam_bar = {2:.1f} нм | n_e = {3:.1f} e- | DN_raw = {4:.1f}".format(
        c, E_SENS[c], LAM_BAR[c], N_E[c], DN_RAW[c]))
print("k = {0:.3f} e-/ДН, offset = {1:.0f} ДН".format(K_CONV, OFFSET))
print("WB typ  ", {c: WB_TYP[c] for c in CFA}, "->", {c: round(DN_WB_TYP[c], 1) for c in CFA})
print("WB ideal", {c: round(WB_IDEAL[c], 3) for c in CFA}, "->", {c: round(DN_WB_IDEAL[c], 1) for c in CFA})
print("8 бит:", {c: DN8[c] for c in CFA},
      "| gamma 2.2:", {c: round(DN_GAMMA[c], 1) for c in CFA},
      "| sRGB:", {c: round(DN_SRGB[c], 1) for c in CFA})
print("E_sat: R {0:.0f} лк | G {1:.0f} лк | B {2:.0f} лк".format(E_SAT_R, E_SAT_G, E_SAT_B))

# ------------------ таблица block06_numeric_example.csv ------------------
rows = []


def add(step, stage, sym, formula, value, unit, note):
    rows.append([str(step), stage, sym, formula, value, unit, note])


add(1, "Фотопическая освещённость на серой карте", "E_v", "-", "50", "лк",
    "сценарное допущение (вход примера)")
add(2, "Цветовая температура источника (АЧТ)", "T_c", "Планк B(λ,T)", "3000", "K",
    "сценарное допущение (JSON 2200-6500 K)")
add(3, "Нормировочный множитель СПД", "s", "E_v = K_m*s*∫V(λ)B(λ,T)dλ", "{0:.3e}".format(S_SCALE),
    "ср^-1", "расчёт; V(λ) - гауссова аппроксимация CIE 1924")
add(4, "Полная видимая облучённость (400-700 нм)", "E_vis", "∫E(λ)dλ", "{0:.4f}".format(E_TOTAL_VIS),
    "Вт/м2", "расчёт")
add(5, "Фотопическая световая эффективность излучения", "K_eff", "E_v/E_vis", "{0:.1f}".format(K_EFF),
    "лм/Вт", "расчёт (для человека; для свиней - блок 1)")
add(6, "Коэффициент отражения (серая карта)", "ρ", "Ламберт: L = ρE/π", "0.18", "-",
    "сценарное допущение")
add(7, "Спектральная яркость на λ = 555 нм", "L(555)", "ρ*E(555)/π", "{0:.3e}".format(L555),
    "Вт/(м2*ср*нм)", "расчёт")
add(8, "Телесный угол выходного зрачка", "Ω", "2π(1-cos(atan(1/2F)))", "{0:.4f}".format(OMEGA), "ср",
    "расчёт; приближение π/(4F^2) = {0}".format("{0:.4f}".format(OMEGA_APPROX)) + " ср")
add(9, "Пропускание объектива", "τ_lens", "-", "0.90", "-", "сценарное допущение")
add(10, "Облучённость на сенсоре, канал R", "E_sens,R", "(π/4)*(τ/F^2)*∫L*q_R dλ",
    "{0:.3e}".format(E_SENS["R"]), "Вт/м2", "расчёт; q_R: гауссова полоса 610±45 нм, пик 0.5, ИК-фильтр 700 нм (сценарное)")
add(11, "Облучённость на сенсоре, канал G", "E_sens,G", "(π/4)*(τ/F^2)*∫L*q_G dλ",
    "{0:.3e}".format(E_SENS["G"]), "Вт/м2", "расчёт; q_G: 540±42 нм, пик 0.5, ИК-фильтр 700 нм (сценарное)")
add(12, "Облучённость на сенсоре, канал B", "E_sens,B", "(π/4)*(τ/F^2)*∫L*q_B dλ",
    "{0:.3e}".format(E_SENS["B"]), "Вт/м2", "расчёт; q_B: 460±40 нм, пик 0.5, ИК-фильтр 700 нм (сценарное)")
add(13, "Средняя длина волны каналов", "λ_ср,c", "∫λE*q_c dλ / ∫E*q_c dλ",
    "R {0:.1f} | G {1:.1f} | B {2:.1f}".format(LAM_BAR["R"], LAM_BAR["G"], LAM_BAR["B"]), "нм", "расчёт")
add(14, "Экспозиция", "t_exp", "-", "5", "мс", "сценарное допущение")
add(15, "Площадь пикселя", "A_pix", "(3.45 мкм)^2", "11.9025", "мкм2", "сценарное допущение")
add(16, "Число фотоэлектронов, канал R", "n_e,R", "t*A_pix*(π/4)(τ/F^2)∫L*q_R*λ/(hc) dλ",
    "{0:.1f}".format(N_E["R"]), "e-", "расчёт")
add(17, "Число фотоэлектронов, канал G", "n_e,G", "t*A_pix*(π/4)(τ/F^2)∫L*q_G*λ/(hc) dλ",
    "{0:.1f}".format(N_E["G"]), "e-", "расчёт")
add(18, "Число фотоэлектронов, канал B", "n_e,B", "t*A_pix*(π/4)(τ/F^2)∫L*q_B*λ/(hc) dλ",
    "{0:.1f}".format(N_E["B"]), "e-", "расчёт")
add(19, "Полная ёмкость пикселя", "FWC", "-", "10000", "e-", "сценарное допущение")
add(20, "Коэффициент преобразования АЦП", "k", "FWC/(2^12-1)", "{0:.3f}".format(K_CONV), "e-/ДН",
    "расчёт из сценарной FWC")
add(21, "Уровень чёрного", "offset", "-", "64", "ДН", "сценарное допущение")
add(22, "Аналоговое усиление", "G", "G0*10^(gain_dB/20)", "1.0", "-",
    "ISO100 -> 0 дБ (сценарное)")
add(23, "RAW-сигнал до баланса белого", "DN_c", "clamp(n_e,c/k + offset, 0, 4095)",
    "R {0:.0f} | G {1:.0f} | B {2:.0f}".format(DN_RAW["R"], DN_RAW["G"], DN_RAW["B"]), "ДН", "расчёт")
add(24, "AWB-коэффициенты (типовые)", "g_c", "-", "R 1.4 | G 1.0 | B 2.0", "-",
    "сценарное допущение")
add(25, "После WB (типовые)", "DN'_c", "g_c*(DN_c-offset)+offset",
    "R {0:.0f} | G {1:.0f} | B {2:.0f}".format(DN_WB_TYP["R"], DN_WB_TYP["G"], DN_WB_TYP["B"]), "ДН", "расчёт")
add(26, "AWB-коэффициенты (идеальный серый)", "g_c", "g_G=1; g_R=n_G/n_R; g_B=n_G/n_B",
    "R {0:.3f} | G 1.000 | B {1:.3f}".format(WB_IDEAL["R"], WB_IDEAL["B"]), "-",
    "расчёт: серая карта должна остаться серой")
add(27, "После WB (идеальный серый)", "DN'_c", "g_c*(DN_c-offset)+offset",
    "R {0:.0f} | G {1:.0f} | B {2:.0f}".format(DN_WB_IDEAL["R"], DN_WB_IDEAL["G"], DN_WB_IDEAL["B"]), "ДН", "расчёт")
add(28, "Переход к 8 битам", "DN'_8", "round(DN'/16)",
    "R {0:.0f} | G {1:.0f} | B {2:.0f}".format(DN8["R"], DN8["G"], DN8["B"]), "ДН (0-255)",
    "сценарное допущение о делении на 16")
add(29, "Гамма γ = 2.2", "DN''", "255*(DN'_8/255)^(1/2.2)",
    "R {0:.0f} | G {1:.0f} | B {2:.0f}".format(DN_GAMMA["R"], DN_GAMMA["G"], DN_GAMMA["B"]), "ДН (0-255)",
    "расчёт; значения округлены")
add(30, "sRGB (кусочно-линейный)", "DN''", "1.055*x^(1/2.4)-0.055",
    "R {0:.0f} | G {1:.0f} | B {2:.0f}".format(DN_SRGB["R"], DN_SRGB["G"], DN_SRGB["B"]), "ДН (0-255)",
    "расчёт; кривые производителей свои")
add(31, "Виньетирование", "V(x,y)", "из flat-field калибровки", "центр 1.0 | угол 0.75", "-",
    "сценарное допущение; измеряется калибровкой")
add(32, "Порог клиппинга (красный канал)", "E_sat,R", "(4095-offset)*k/slope_R", "{0:.0f}".format(E_SAT_R),
    "лк", "расчёт; R насыщается первым при тёплом свете")

with open(os.path.join(TAB, "block06_numeric_example.csv"), "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(["step", "stage", "symbol", "formula", "value", "unit", "note"])
    w.writerows(rows)
print("таблица записана: tables/block06_numeric_example.csv")

# ------------------ график block06_dn_vs_E.png ------------------
SIG_READ = 5.0   # e-, шум считывания (сценарное допущение)


def dn_of_E(E, c, noise=False):
    n = N_E[c] * (E / E_V_TARGET)
    dn = n / K_CONV + OFFSET
    if noise:
        sig_dn = np.sqrt(n + SIG_READ ** 2) / K_CONV
        dn = dn + rng.normal(0.0, sig_dn)
    return np.clip(dn, 0.0, DN_MAX)


def dn_vs_E_fig():
    E_pts = np.linspace(5.0, 300.0, 16)
    fig, axes = plt.subplots(1, 3, figsize=(16.5, 5.0))
    colors = {"R": "#c0392b", "G": "#27ae60", "B": "#2980b9"}
    data = {c: [] for c in CFA}
    for c in CFA:
        for e in E_pts:
            for _ in range(3):
                data[c].append((e, dn_of_E(e, c, noise=True)))
    ax = axes[0]
    for c in CFA:
        xs = [t[0] for t in data[c]]
        ys = [t[1] for t in data[c]]
        ax.plot(xs, ys, "o", color=colors[c], ms=3.0, alpha=0.45)
    gx = np.array([t[0] for t in data["G"]]); gy = np.array([t[1] for t in data["G"]])
    kf, bf = np.polyfit(gx, gy, 1)
    ax.plot(E_pts, kf * E_pts + bf, "-", color="#111111", lw=1.6,
            label="МНК по G: DN = {0:.2f}*E + {1:.1f}".format(kf, bf))
    for c in CFA:
        ax.plot(E_pts, dn_of_E(E_pts, c), "--", color=colors[c], lw=1.1, label="идеальная " + c)
    ax.set_xlabel("Освещённость E, лк")
    ax.set_ylabel("DN (12 бит)")
    ax.set_title("(а) Калибровочные измерения с шумом\n(фотонный шум + шум считывания 5 e-; F/2, t=5 мс, ISO100)")
    ax.legend(fontsize=8); ax.grid(alpha=0.3)
    ax = axes[1]
    resid = [d - (kf * e + bf) for (e, d) in data["G"]]
    ax.plot(gx, resid, "o", color="#111111", ms=3.0)
    sd = float(np.std(resid))
    ax.axhline(0.0, color="k", lw=0.8)
    ax.axhline(sd, color="#c0392b", ls="--", lw=0.9, label="±σ остатков = {0:.1f} ДН".format(sd))
    ax.axhline(-sd, color="#c0392b", ls="--", lw=0.9)
    ax.set_xlabel("Освещённость E, лк")
    ax.set_ylabel("Остаток, ДН")
    ax.set_title("(б) Остатки регрессии (канал G): линейность")
    ax.legend(fontsize=8); ax.grid(alpha=0.3)
    ax = axes[2]
    E_full = np.linspace(0.0, 1000.0, 500)
    G_ISO1600 = 10.0 ** (24.0 / 20.0)   # усиление +24 дБ (сценарное: ISO ~1600)
    e_sat_r_800 = (DN_MAX - OFFSET) * K_CONV / (SLOPE_R_E * G_ISO1600)
    for c in CFA:
        kk = N_E[c] / K_CONV / E_V_TARGET
        dn100 = np.clip(kk * E_full + OFFSET, 0.0, DN_MAX)
        dn1600 = np.clip(kk * G_ISO1600 * E_full + OFFSET, 0.0, DN_MAX)
        ax.plot(E_full, dn100, "-", color=colors[c], lw=1.5, label="ISO100: " + c)
        ax.plot(E_full, dn1600, "--", color=colors[c], lw=1.1, alpha=0.85, label="ISO~1600: " + c)
    ax.axhline(DN_MAX, color="k", lw=0.8, ls="--")
    ax.axvline(e_sat_r_800, color=colors["R"], lw=0.9, ls=":")
    ax.text(e_sat_r_800 + 8.0, 60.0, "E_sat,R(ISO~1600) ≈ {0:.0f} лк".format(e_sat_r_800),
            rotation=90, color=colors["R"], fontsize=8.5)
    ax.text(30.0, 4150.0, "DN_max = 4095", fontsize=8.5)
    ax.text(30.0, 660.0, "E_sat,R(ISO100) ≈ {0:.0f} лк (за пределами оси)".format(E_SAT_R),
            color=colors["R"], fontsize=8.5)
    ax.set_xlim(0, 1000); ax.set_ylim(0, 4300)
    ax.set_xlabel("Освещённость E, лк")
    ax.set_ylabel("DN (12 бит)")
    ax.set_title("(в) Сдвиг насыщения при усилении AE\n(сплошные: ISO100; пунктир: +24 дБ)")
    ax.legend(fontsize=7.2, loc="upper left", ncol=2); ax.grid(alpha=0.3)
    fig.suptitle("Блок 6. Калибровка DN → E: измерения, остатки, насыщение (SEED=20261223)", fontsize=11)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(os.path.join(PLT, "block06_dn_vs_E.png"), dpi=150)
    plt.close(fig)
    print("график записан: plots/block06_dn_vs_E.png | k_fit={0:.3f} b_fit={1:.1f}".format(kf, bf))


# ------------------ график block06_pipeline.png ------------------
def pipeline_fig():
    fig, ax = plt.subplots(figsize=(10.5, 14.0))
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    stages = [
        ("1. Источник: спектральная облучённость сцены",
         "E(λ) [Вт/(м2·нм)];  E_v = K_m·∫V(λ)·E(λ)dλ [лк], K_m = 683 лм/Вт\nV(λ) - фотопическая кривая человека; для свиней - блок 1"),
        ("2. Отражение сцены (Ламберт)",
         "L(λ) = ρ(λ)·E(λ)/π  [Вт/(м2·ср·нм)]\nM = ρ·E - выходная светимость; для Ламберта L = M/π"),
        ("3. Объектив: облучённость на сенсоре",
         "Ω = 2π(1-cos α), sin α = 1/(2F)  ⇒  Ω ≈ π/(4F^2) [ср]\nE_sens,c = (π/4)·τ_lens·(1/F^2)·∫L(λ)·q_c(λ)dλ [Вт/м2]"),
        ("4. Экспозиция и фотоэлектроны",
         "H_c = E_sens,c·t_exp·A_pix·η_qe,c [Дж]\nn_e,c = t_exp·A_pix·(π/4)·(τ/F^2)·∫L(λ)·q_c(λ)·λ/(h·c) dλ [e-]"),
        ("5. Аналоговое усиление",
         "S_c = H_c·K_conv·G [В];  G = G0·10^(gain_dB/20)\nISO100 → 0 дБ → G = G0 (в примере G = 1)"),
        ("6. АЦП (12 бит)",
         "DN_c = clamp(round(S_c + offset), 0, 4095) [ДН]\nэквивалент: DN_c = n_e,c/k + offset,  k = FWC/4095 [e-/ДН]"),
        ("7. Баланс белого (AWB)",
         "DN'_c = g_c·(DN_c - offset) + offset\ng_c из AWB; при тёплом свете типично g_B > g_R"),
        ("8. Тональная кривая / гамма",
         "DN'' = 255·(DN'_8/255)^(1/γ),  γ ≈ 2.2 (или кусочный sRGB)\nкривые производителей не стандартизованы"),
        ("9. Виньетирование (по калибровке)",
         "E_sens(x,y) = V(x,y)·E_sens(0,0),  V ∈ (0,1]\nV(x,y) - из flat-field калибровки; зависит от F и высоты"),
    ]
    ys = np.linspace(0.955, 0.045, len(stages))
    for (title, body), y in zip(stages, ys):
        ax.text(0.5, y, title + "\n" + body, ha="center", va="center", fontsize=9.3,
                bbox=dict(boxstyle="round,pad=0.32", fc="#f2f7fc", ec="#2b5c8a", lw=1.1))
    for y1, y2 in zip(ys[:-1], ys[1:]):
        ax.annotate("", xy=(0.5, y2 + 0.030), xytext=(0.5, y1 - 0.030),
                    arrowprops=dict(arrowstyle="->", color="#333333", lw=1.3))
    ax.text(0.985, 0.995, "Цепочка формирования RGB-кадра (блок 6)\nE(λ) → L(λ) → E_sens → H → S → DN → WB → γ → V(x,y)",
            ha="right", va="top", fontsize=10.5, style="italic")
    fig.tight_layout()
    fig.savefig(os.path.join(PLT, "block06_pipeline.png"), dpi=150)
    plt.close(fig)
    print("график записан: plots/block06_pipeline.png")


# ------------------ график block06_ae_loop.png ------------------
def ae_loop_fig():
    fig, ax = plt.subplots(figsize=(11.5, 8.2))
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")

    def bx(x, y, title, sub, fc="#eef4fb", ec="#2b5c8a", fs=9.6):
        ax.text(x, y, title + "\n" + sub, ha="center", va="center", fontsize=fs,
                bbox=dict(boxstyle="round,pad=0.35", fc=fc, ec=ec, lw=1.2))

    def arr(p1, p2, label=None, color="#333333", ls="-", lpos=(0.5, 0.05), fs=8.2, rot=0.0):
        ax.annotate("", xy=p2, xytext=p1,
                    arrowprops=dict(arrowstyle="->", color=color, lw=1.4, linestyle=ls,
                                    connectionstyle="arc3,rad=0.0"))
        if label is not None:
            xm = p1[0] * lpos[0] + p2[0] * (1.0 - lpos[0])
            ym = p1[1] * lpos[1] + p2[1] * (1.0 - lpos[1])
            ax.text(xm, ym, label, fontsize=fs, ha="center", color=color, rotation=rot)

    bx(0.50, 0.88, "Регулятор освещения",
       "задаёт u ∈ [0,1]; гистерезис порогов,\nограничение скорости du/dt (блок 9)")
    bx(0.50, 0.72, "LED-кольцо + драйвер",
       "E_led(λ) = u·E_max(λ)\nреальная передаточная функция измеряется (JSON: null)")
    bx(0.50, 0.56, "Сцена: животные, фон, ограждения",
       "E(λ) = E_amb(λ) + E_led(λ)\nL(λ) = ρ(x,y,λ)·E(λ)/π")
    bx(0.50, 0.40, "Камера",
       "t_exp, G, QE_c(λ), F, τ\nDN_raw = f(L, t_exp, G)")
    bx(0.50, 0.22, "ISP: AWB, гамма, AE",
       "DN8; EXIF: t_exp, gain_dB, g_c\nAE выбирает t_exp, G по гистограмме DN")
    bx(0.13, 0.22, "Оценка кадра",
       "Qi (блок 7), f_sat, процентили,\nконтраст, резкость")
    arr((0.50, 0.845), (0.50, 0.765), "u (команда)")
    arr((0.50, 0.685), (0.50, 0.605), "E(λ) [Вт/м2/нм]")
    arr((0.50, 0.525), (0.50, 0.445), "L(λ) [Вт/м2/ср/нм]")
    arr((0.50, 0.365), (0.50, 0.285), "DN_raw", lpos=(0.2, 0.5))
    arr((0.31, 0.22), (0.23, 0.22), "DN8, EXIF", lpos=(0.5, -0.6))
    ax.annotate("", xy=(0.40, 0.845), xytext=(0.13, 0.26),
                arrowprops=dict(arrowstyle="->", color="#1e6b3a", lw=1.5,
                                connectionstyle="arc3,rad=-0.12"))
    ax.text(0.175, 0.565, "Qi, f_sat → u\n(желаемая\nотрицательная ОС)", fontsize=8.2, color="#1e6b3a", ha="center")
    arr((0.40, 0.26), (0.40, 0.365), "t_exp, G - контур AE", color="#8a5c2b",
        lpos=(-0.12, 0.5), fs=8.0)
    ax.text(0.5, 0.0525,
            "Риск положительной ОС: u↓ → E↓ → AE поднимает G, t_exp → DN8 ≈ const → регулятор «не видит» затемнения → u↓ ещё → колебания/раскачка.\nМеры: AE-lock на цикл, инвариантные к усилению статистики, гистерезис, сторожевой таймер (раздел 6.3)",
            ha="center", va="center", fontsize=8.6, color="#a00000",
            bbox=dict(boxstyle="round,pad=0.4", fc="#fff5f5", ec="#a00000", ls="--", lw=1.2))
    ax.text(0.02, 0.985, "Блок 6. Контур «регулятор освещения ↔ автоэкспозиция»",
            ha="left", va="top", fontsize=10.5, style="italic")
    fig.tight_layout()
    fig.savefig(os.path.join(PLT, "block06_ae_loop.png"), dpi=150)
    plt.close(fig)
    print("график записан: plots/block06_ae_loop.png")

# ------------------ блок 7: индекс качества маски Qi ------------------
W = {"Y": 0.18, "Cloc": 0.10, "Cedge": 0.12, "sat": 0.16, "dark": 0.12,
     "R": 0.10, "A": 0.10, "r": 0.06, "conf": 0.06}   # демонстрационные веса
SIG_Y = 40.0; YSTAR = 128.0; C0 = 0.15; TE = 0.2; P_SAT = 2.0; P_DARK = 2.0; R0 = 0.5
A_MIN, A_HI, A_MAX = 0.02, 0.5, 0.8
Q_STAR = 0.70   # демонстрационный порог
Q_EXP = 4.0     # показатель отрицательной p-нормы (сглаживание min)
EPS_LOC = 1.0   # регуляризация C_loc


def s_y(y50):
    return float(np.exp(-(y50 - YSTAR) ** 2 / (2.0 * SIG_Y ** 2)))


def s_cloc(cl):
    return cl / (cl + C0)


def s_cedge(ce):
    return min(ce / TE, 1.0)


def s_sat(fs):
    return (1.0 - fs) ** P_SAT


def s_dark(fd):
    return (1.0 - fd) ** P_DARK


def s_r_sharp(rv):
    return 1.0 - np.exp(-rv / R0)


def s_a(a):
    if a < A_MIN:
        return a / A_MIN
    if a <= A_HI:
        return 1.0
    return max(0.0, (A_MAX - a) / (A_MAX - A_HI))


def s_r_pos(r):
    return 1.0 - r


def s_conf(cf):
    return cf


masks = [
    {"id": "A (хорошая)", "Y50": 120.0, "Y10": 60.0, "Y90": 190.0, "Cedge": 0.25,
     "fsat": 0.005, "fdark": 0.01, "R": 0.8, "A": 0.15, "r": 0.3, "conf": 0.92},
    {"id": "B (тёмная)", "Y50": 35.0, "Y10": 8.0, "Y90": 70.0, "Cedge": 0.08,
     "fsat": 0.0, "fdark": 0.25, "R": 0.6, "A": 0.20, "r": 0.7, "conf": 0.55},
    {"id": "C (пересвеченная)", "Y50": 200.0, "Y10": 140.0, "Y90": 252.0, "Cedge": 0.05,
     "fsat": 0.18, "fdark": 0.0, "R": 0.3, "A": 0.30, "r": 0.2, "conf": 0.85},
]
for m in masks:
    m["Cloc"] = (m["Y90"] - m["Y10"]) / (m["Y90"] + m["Y10"] + EPS_LOC)
    m["sY"] = s_y(m["Y50"]); m["sCloc"] = s_cloc(m["Cloc"]); m["sCedge"] = s_cedge(m["Cedge"])
    m["sSat"] = s_sat(m["fsat"]); m["sDark"] = s_dark(m["fdark"]); m["sR"] = s_r_sharp(m["R"])
    m["sA"] = s_a(m["A"]); m["sRpos"] = s_r_pos(m["r"]); m["sConf"] = s_conf(m["conf"])
    svec = np.array([m["sY"], m["sCloc"], m["sCedge"], m["sSat"], m["sDark"],
                     m["sR"], m["sA"], m["sRpos"], m["sConf"]])
    wvec = np.array([W["Y"], W["Cloc"], W["Cedge"], W["sat"], W["dark"],
                     W["R"], W["A"], W["r"], W["conf"]])
    m["Qsum"] = float(np.dot(wvec, svec))
    m["Qprod"] = float(np.exp(np.sum(wvec * np.log(np.maximum(svec, 1e-3)))))
    m["Qbn"] = float(1.0 - np.mean((1.0 - svec) ** Q_EXP) ** (1.0 / Q_EXP))
    m["Qmin"] = float(svec.min())

header = ["mask", "Y50", "Y10", "Y90", "C_loc", "C_edge", "f_sat", "f_dark", "R", "A",
          "r", "conf", "s_Y", "s_Cloc", "s_Cedge", "s_sat", "s_dark", "s_R", "s_A",
          "s_r", "s_conf", "Q_sum", "Q_prod", "Q_bn(q=4)", "Q_min",
          "годен_sum(Q*=0.70)", "годен_prod(Q*=0.70)", "годен_bn(Q*=0.70)"]
with open(os.path.join(TAB, "block07_qi_example.csv"), "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(header)
    for m in masks:
        w.writerow([m["id"], m["Y50"], m["Y10"], m["Y90"], round(m["Cloc"], 4), m["Cedge"],
                    m["fsat"], m["fdark"], m["R"], m["A"], m["r"], m["conf"],
                    round(m["sY"], 4), round(m["sCloc"], 4), round(m["sCedge"], 4),
                    round(m["sSat"], 4), round(m["sDark"], 4), round(m["sR"], 4),
                    round(m["sA"], 4), round(m["sRpos"], 4), round(m["sConf"], 4),
                    round(m["Qsum"], 4), round(m["Qprod"], 4), round(m["Qbn"], 4),
                    round(m["Qmin"], 4),
                    int(m["Qsum"] >= Q_STAR), int(m["Qprod"] >= Q_STAR), int(m["Qbn"] >= Q_STAR)])
for m in masks:
    print("маска", m["id"], "| Q_sum {0:.3f} | Q_prod {1:.3f} | Q_bn {2:.3f} | Q_min {3:.3f}".format(
        m["Qsum"], m["Qprod"], m["Qbn"], m["Qmin"]))
print("таблица записана: tables/block07_qi_example.csv")

# ------------------ график block07_subscore_curves.png ------------------
def subscore_fig():
    fig, axes = plt.subplots(3, 3, figsize=(14, 11))
    x255 = np.linspace(0, 255, 400)
    mcol = {"A (хорошая)": "#27ae60", "B (тёмная)": "#c0392b", "C (пересвеченная)": "#e67e22"}
    mlet = {"A (хорошая)": "А", "B (тёмная)": "Б", "C (пересвеченная)": "В"}

    ax = axes[0, 0]
    ax.plot(x255, [s_y(v) for v in x255], "-", color="#2b5c8a", lw=1.8)
    for m in masks:
        ax.plot(m["Y50"], m["sY"], "o", color=mcol[m["id"]], ms=7)
        ax.annotate(mlet[m["id"]], (m["Y50"], m["sY"]), textcoords="offset points",
                    xytext=(7, 7), color=mcol[m["id"]], fontsize=9)
    ax.axvline(YSTAR, color="gray", ls=":", lw=0.9)
    ax.set_xlabel("Y50 (0-255)"); ax.set_ylabel("s_Y")
    ax.set_title("s_Y = exp(-(Y50-128)^2/(2·σ_Y^2)), σ_Y=40"); ax.grid(alpha=0.3)

    ax = axes[0, 1]
    xs = np.linspace(0, 0.6, 200)
    ax.plot(xs, s_sat(xs), "-", color="#2b5c8a", lw=1.8)
    for m in masks:
        ax.plot(m["fsat"], m["sSat"], "o", color=mcol[m["id"]], ms=7)
        ax.annotate(mlet[m["id"]], (m["fsat"], m["sSat"]), textcoords="offset points",
                    xytext=(7, 7), color=mcol[m["id"]], fontsize=9)
    ax.set_xlabel("f_sat (доля пикселей с каналом ≥250)"); ax.set_ylabel("s_sat")
    ax.set_title("s_sat = (1-f_sat)^2 - ужесточение"); ax.grid(alpha=0.3)

    ax = axes[0, 2]
    xs = np.linspace(0, 0.6, 200)
    ax.plot(xs, s_dark(xs), "-", color="#2b5c8a", lw=1.8)
    for m in masks:
        ax.plot(m["fdark"], m["sDark"], "o", color=mcol[m["id"]], ms=7)
        ax.annotate(mlet[m["id"]], (m["fdark"], m["sDark"]), textcoords="offset points",
                    xytext=(7, 7), color=mcol[m["id"]], fontsize=9)
    ax.set_xlabel("f_dark (доля пикселей ≤10)"); ax.set_ylabel("s_dark")
    ax.set_title("s_dark = (1-f_dark)^2"); ax.grid(alpha=0.3)

    ax = axes[1, 0]
    xs = np.linspace(0, 1, 200)
    ax.plot(xs, s_cloc(xs), "-", color="#2b5c8a", lw=1.8)
    for m in masks:
        ax.plot(m["Cloc"], m["sCloc"], "o", color=mcol[m["id"]], ms=7)
        ax.annotate(mlet[m["id"]], (m["Cloc"], m["sCloc"]), textcoords="offset points",
                    xytext=(7, 7), color=mcol[m["id"]], fontsize=9)
    ax.set_xlabel("C_loc = (Y90-Y10)/(Y90+Y10+ε)"); ax.set_ylabel("s_Cloc")
    ax.set_title("s_Cloc = C_loc/(C_loc+C0), C0=0.15"); ax.grid(alpha=0.3)

    ax = axes[1, 1]
    xs = np.linspace(0, 0.5, 200)
    ax.plot(xs, [s_cedge(v) for v in xs], "-", color="#2b5c8a", lw=1.8)
    for m in masks:
        ax.plot(m["Cedge"], m["sCedge"], "o", color=mcol[m["id"]], ms=7)
        ax.annotate(mlet[m["id"]], (m["Cedge"], m["sCedge"]), textcoords="offset points",
                    xytext=(7, 7), color=mcol[m["id"]], fontsize=9)
    ax.set_xlabel("C_edge = |Y50_mask-Y50_ring|/255"); ax.set_ylabel("s_Cedge")
    ax.set_title("s_Cedge = min(C_edge/T_e, 1), T_e=0.2"); ax.grid(alpha=0.3)

    ax = axes[1, 2]
    xs = np.linspace(0, 2, 200)
    ax.plot(xs, s_r_sharp(xs), "-", color="#2b5c8a", lw=1.8)
    for m in masks:
        ax.plot(m["R"], m["sR"], "o", color=mcol[m["id"]], ms=7)
        ax.annotate(mlet[m["id"]], (m["R"], m["sR"]), textcoords="offset points",
                    xytext=(7, 7), color=mcol[m["id"]], fontsize=9)
    ax.set_xlabel("R = Var(∇^2Y)/σ_Y^2 (норм. резкость)"); ax.set_ylabel("s_R")
    ax.set_title("s_R = 1-exp(-R/R0), R0=0.5"); ax.grid(alpha=0.3)

    ax = axes[2, 0]
    xs = np.linspace(0, 0.85, 300)
    ax.plot(xs, [s_a(v) for v in xs], "-", color="#2b5c8a", lw=1.8)
    for m in masks:
        ax.plot(m["A"], m["sA"], "o", color=mcol[m["id"]], ms=7)
        ax.annotate(mlet[m["id"]], (m["A"], m["sA"]), textcoords="offset points",
                    xytext=(7, 7), color=mcol[m["id"]], fontsize=9)
    ax.set_xlabel("A (доля кадра)"); ax.set_ylabel("s_A")
    ax.set_title("s_A: трапеция [0.02, 0.5] → 1, спад к 0.8"); ax.grid(alpha=0.3)

    ax = axes[2, 1]
    xs = np.linspace(0, 1, 200)
    ax.plot(xs, [s_r_pos(v) for v in xs], "-", color="#2b5c8a", lw=1.8)
    for m in masks:
        ax.plot(m["r"], m["sRpos"], "o", color=mcol[m["id"]], ms=7)
        ax.annotate(mlet[m["id"]], (m["r"], m["sRpos"]), textcoords="offset points",
                    xytext=(7, 7), color=mcol[m["id"]], fontsize=9)
    ax.set_xlabel("r (норм. радиальное расстояние)"); ax.set_ylabel("s_r")
    ax.set_title("s_r = 1-r"); ax.grid(alpha=0.3)

    ax = axes[2, 2]
    xs = np.linspace(0, 1, 200)
    ax.plot(xs, xs, "-", color="#2b5c8a", lw=1.8)
    for m in masks:
        ax.plot(m["conf"], m["sConf"], "o", color=mcol[m["id"]], ms=7)
        ax.annotate(mlet[m["id"]], (m["conf"], m["sConf"]), textcoords="offset points",
                    xytext=(7, 7), color=mcol[m["id"]], fontsize=9)
    ax.set_xlabel("conf (уверенность детектора)"); ax.set_ylabel("s_conf")
    ax.set_title("s_conf = conf; уверенность ≠ полнота"); ax.grid(alpha=0.3)

    fig.suptitle("Блок 7. Кривые суббаллов s_j с точками примера (А - хорошая, Б - тёмная, В - пересвеченная)",
                 fontsize=11.5)
    fig.tight_layout(rect=[0, 0, 1, 0.955])
    fig.savefig(os.path.join(PLT, "block07_subscore_curves.png"), dpi=150)
    plt.close(fig)
    print("график записан: plots/block07_subscore_curves.png")


dn_vs_E_fig()
pipeline_fig()
ae_loop_fig()
subscore_fig()
print("ГОТОВО: таблицы и графики блоков 6-7 сгенерированы (SEED=20261223)")