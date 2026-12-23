# -*- coding: utf-8 -*-
"""
AgroMonitor: блоки 2-5 (светотехника/фотометрия) -- параметрическая модель
системы освещения подвесного модуля (RGB-камера вниз, кольцевой LED-светильник).
Все физические величины СЦЕНАРНЫЕ (inputs/agromonitor_parameters.json, hypothetical).
SEED = 20261223; все случайные величины через numpy.random.default_rng(SEED).
Запуск из корня исследования: .venv/bin/python code/blocks_2_5.py
"""
from pathlib import Path
import math
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Polygon
from scipy.optimize import brentq

SEED = 20261223
RNG = np.random.default_rng(SEED)
ROOT = Path(__file__).resolve().parent.parent
TAB = ROOT / "tables"
PLT = ROOT / "plots"
TAB.mkdir(exist_ok=True)
PLT.mkdir(exist_ok=True)
plt.rcParams.update({"figure.dpi": 150, "savefig.dpi": 150, "font.size": 9,
    "axes.titlesize": 10, "axes.labelsize": 9.5, "legend.fontsize": 8})
TRAP = np.trapezoid if hasattr(np, "trapezoid") else np.trapz

# ================================================================
# CIE 1931, 2-градусный стандартный наблюдатель, шаг 5 нм (360-830 нм).
# Источник: таблицы CIE (CIE 15 / диск CIE Publ. 18.2, S001-S002),
# цифровые значения воспроизведены по таблице oceanopticsbook.info
# (https://oceanopticsbook.info/packages/iws_l2h/conversion/files/CIE1931_tristimulus_5nm.txt).
# ================================================================
CIE_ROWS = [
(360,0.000129900000,0.000003917000,0.000606100000),
(365,0.000232100000,0.000006965000,0.001086000000),
(370,0.000414900000,0.000012390000,0.001946000000),
(375,0.000741600000,0.000022020000,0.003486000000),
(380,0.001368000000,0.000039000000,0.006450001000),
(385,0.002236000000,0.000064000000,0.010549990000),
(390,0.004243000000,0.000120000000,0.020050010000),
(395,0.007650000000,0.000217000000,0.036210000000),
(400,0.014310000000,0.000396000000,0.067850010000),
(405,0.023190000000,0.000640000000,0.110200000000),
(410,0.043510000000,0.001210000000,0.207400000000),
(415,0.077630000000,0.002180000000,0.371300000000),
(420,0.134380000000,0.004000000000,0.645600000000),
(425,0.214770000000,0.007300000000,1.039050100000),
(430,0.283900000000,0.011600000000,1.385600000000),
(435,0.328500000000,0.016840000000,1.622960000000),
(440,0.348280000000,0.023000000000,1.747060000000),
(445,0.348060000000,0.029800000000,1.782600000000),
(450,0.336200000000,0.038000000000,1.772110000000),
(455,0.318700000000,0.048000000000,1.744100000000),
(460,0.290800000000,0.060000000000,1.669200000000),
(465,0.251100000000,0.073900000000,1.528100000000),
(470,0.195360000000,0.090980000000,1.287640000000),
(475,0.142100000000,0.112600000000,1.041900000000),
(480,0.095640000000,0.139020000000,0.812950100000),
(485,0.057950010000,0.169300000000,0.616200000000),
(490,0.032010000000,0.208020000000,0.465180000000),
(495,0.014700000000,0.258600000000,0.353300000000),
(500,0.004900000000,0.323000000000,0.272000000000),
(505,0.002400000000,0.407300000000,0.212300000000),
(510,0.009300000000,0.503000000000,0.158200000000),
(515,0.029100000000,0.608200000000,0.111700000000),
(520,0.063270000000,0.710000000000,0.078249990000),
(525,0.109600000000,0.793200000000,0.057250010000),
(530,0.165500000000,0.862000000000,0.042160000000),
(535,0.225749900000,0.914850100000,0.029840000000),
(540,0.290400000000,0.954000000000,0.020300000000),
(545,0.359700000000,0.980300000000,0.013400000000),
(550,0.433449900000,0.994950100000,0.008749999000),
(555,0.512050100000,1.000000000000,0.005749999000),
(560,0.594500000000,0.995000000000,0.003900000000),
(565,0.678400000000,0.978600000000,0.002749999000),
(570,0.762100000000,0.952000000000,0.002100000000),
(575,0.842500000000,0.915400000000,0.001800000000),
(580,0.916300000000,0.870000000000,0.001650001000),
(585,0.978600000000,0.816300000000,0.001400000000),
(590,1.026300000000,0.757000000000,0.001100000000),
(595,1.056700000000,0.694900000000,0.001000000000),
(600,1.062200000000,0.631000000000,0.000800000000),
(605,1.045600000000,0.566800000000,0.000600000000),
(610,1.002600000000,0.503000000000,0.000340000000),
(615,0.938400000000,0.441200000000,0.000240000000),
(620,0.854449900000,0.381000000000,0.000190000000),
(625,0.751400000000,0.321000000000,0.000100000000),
(630,0.642400000000,0.265000000000,0.000049999990),
(635,0.541900000000,0.217000000000,0.000030000000),
(640,0.447900000000,0.175000000000,0.000020000000),
(645,0.360800000000,0.138200000000,0.000010000000),
(650,0.283500000000,0.107000000000,0.000000000000),
(655,0.218700000000,0.081600000000,0.000000000000),
(660,0.164900000000,0.061000000000,0.000000000000),
(665,0.121200000000,0.044580000000,0.000000000000),
(670,0.087400000000,0.032000000000,0.000000000000),
(675,0.063600000000,0.023200000000,0.000000000000),
(680,0.046770000000,0.017000000000,0.000000000000),
(685,0.032900000000,0.011920000000,0.000000000000),
(690,0.022700000000,0.008210000000,0.000000000000),
(695,0.015840000000,0.005723000000,0.000000000000),
(700,0.011359160000,0.004102000000,0.000000000000),
(705,0.008110916000,0.002929000000,0.000000000000),
(710,0.005790346000,0.002091000000,0.000000000000),
(715,0.004109457000,0.001484000000,0.000000000000),
(720,0.002899327000,0.001047000000,0.000000000000),
(725,0.002049190000,0.000740000000,0.000000000000),
(730,0.001439971000,0.000520000000,0.000000000000),
(735,0.000999949300,0.000361100000,0.000000000000),
(740,0.000690078600,0.000249200000,0.000000000000),
(745,0.000476021300,0.000171900000,0.000000000000),
(750,0.000332301100,0.000120000000,0.000000000000),
(755,0.000234826100,0.000084800000,0.000000000000),
(760,0.000166150500,0.000060000000,0.000000000000),
(765,0.000117413000,0.000042400000,0.000000000000),
(770,0.000083075270,0.000030000000,0.000000000000),
(775,0.000058706520,0.000021200000,0.000000000000),
(780,0.000041509940,0.000014990000,0.000000000000),
(785,0.000029353260,0.000010600000,0.000000000000),
(790,0.000020673830,0.000007465700,0.000000000000),
(795,0.000014559770,0.000005257800,0.000000000000),
(800,0.000010253980,0.000003702900,0.000000000000),
(805,0.000007221456,0.000002607800,0.000000000000),
(810,0.000005085868,0.000001836600,0.000000000000),
(815,0.000003581652,0.000001293400,0.000000000000),
(820,0.000002522525,0.000000910930,0.000000000000),
(825,0.000001776509,0.000000641530,0.000000000000),
(830,0.000001251141,0.000000451810,0.000000000000),
]
WL = np.array([r[0] for r in CIE_ROWS], dtype=float)
XBAR = np.array([r[1] for r in CIE_ROWS], dtype=float)
YBAR = np.array([r[2] for r in CIE_ROWS], dtype=float)
ZBAR = np.array([r[3] for r in CIE_ROWS], dtype=float)
VIS = (WL >= 380.0) & (WL <= 780.0)
LOC = (WL >= 380.0) & (WL <= 700.0)

# ---------- колориметрические функции ----------
def xyz_from_spd(spd):
    m = VIS
    X = TRAP(spd[m] * XBAR[m], WL[m])
    Y = TRAP(spd[m] * YBAR[m], WL[m])
    Z = TRAP(spd[m] * ZBAR[m], WL[m])
    return X, Y, Z

def xy_from_spd(spd):
    X, Y, Z = xyz_from_spd(spd)
    s = X + Y + Z
    return X / s, Y / s

def uv_from_xy(x, y):
    d = -2.0 * x + 12.0 * y + 3.0
    return 4.0 * x / d, 6.0 * y / d

def xy_from_uv(u, v):
    d = 2.0 * u - 8.0 * v + 4.0
    return 3.0 * u / d, 2.0 * v / d

def planck(wl_nm, T):
    lam = wl_nm * 1e-9
    c1 = 3.741771852e-16
    c2 = 1.438776877e-2
    return c1 / (lam ** 5 * (np.exp(c2 / (lam * T)) - 1.0))

# Сетка планковских источников для определения CCT/duv
TS = np.geomspace(1000.0, 25000.0, 24001)
UT = np.empty_like(TS)
VT = np.empty_like(TS)
XT = np.empty_like(TS)
YT = np.empty_like(TS)
for i, T in enumerate(TS):
    xp, yp = xy_from_spd(planck(WL, T))
    XT[i], YT[i] = xp, yp
    UT[i], VT[i] = uv_from_xy(xp, yp)

def cct_duv(x, y):
    u, v = uv_from_xy(x, y)
    i = int(np.argmin((UT - u) ** 2 + (VT - v) ** 2))
    i0 = max(i - 1, 0)
    i1 = min(i + 1, TS.size - 1)
    duT = UT[i1] - UT[i0]
    dvT = VT[i1] - VT[i0]
    nrm = math.hypot(duT, dvT)
    nx, ny = -dvT / nrm, duT / nrm
    du, dv = u - UT[i], v - VT[i]
    return float(TS[i]), float(du * nx + dv * ny)

# ---------- гауссова полоса ----------
def gauss(wl, mu, sig):
    return np.exp(-0.5 * ((wl - mu) / sig) ** 2)

# Модельный SPD белого pc-LED: синий пик ~450 нм + люминофорные гауссовы полосы.
# ПАРАМЕТРЫ -- модельное приближение типовых WW/CW LED (см. block02.md).
def led_model(mu_b, sg_b, a_b, mu_g, sg_g, a_g, mu_r, sg_r, a_r):
    return (a_b * gauss(WL, mu_b, sg_b) + a_g * gauss(WL, mu_g, sg_g)
            + a_r * gauss(WL, mu_r, sg_r))

def cct_of_ar(a_r, mu_b, sg_b, a_b, mu_g, sg_g, a_g, mu_r, sg_r, target):
    spd = led_model(mu_b, sg_b, a_b, mu_g, sg_g, a_g, mu_r, sg_r, a_r)
    x, y = xy_from_spd(spd)
    T, _ = cct_duv(x, y)
    return T - target

def normalize_y1(spd):
    X, Y, Z = xyz_from_spd(spd)
    return spd / Y

print("версии пакетов: numpy", np.__version__, "| scipy", __import__("scipy").__version__,
      "| pandas", pd.__version__, "| matplotlib", matplotlib.__version__)
print("SEED =", SEED, "| RNG =", RNG, "| корень исследования:", ROOT)

# ================================================================
# БЛОК 2. Сравнение CCT для подсветки свиней под RGB-камерой
# ================================================================
# --- (а) модельные SPD тёплого/холодного белого LED (приближение) ---
# WW 2700 K: синий 450 нм + широкая жёлто-зелёная + красная полосы;
# CW 6500 K: синий 450 нм + зелёно-жёлтая + узкая красная.
# Амплитуда красной полосы подбирается численно под целевую CCT.
PWW = dict(mu_b=450.0, sg_b=14.0, a_b=1.0, mu_g=560.0, sg_g=55.0, a_g=0.60, mu_r=630.0, sg_r=45.0)
PCW = dict(mu_b=450.0, sg_b=14.0, a_b=1.0, mu_g=545.0, sg_g=48.0, a_g=0.42, mu_r=610.0, sg_r=42.0)
AR_WW = brentq(lambda ar: cct_of_ar(ar, target=2700.0, **PWW), 0.05, 10.0, xtol=1e-6)
AR_CW = brentq(lambda ar: cct_of_ar(ar, target=6500.0, **PCW), 0.02, 5.0, xtol=1e-6)
SPD_WW = led_model(a_r=AR_WW, **PWW)
SPD_CW = led_model(a_r=AR_CW, **PCW)
x_ww, y_ww = xy_from_spd(SPD_WW)
x_cw, y_cw = xy_from_spd(SPD_CW)
cct_ww, duv_ww = cct_duv(x_ww, y_ww)
cct_cw, duv_cw = cct_duv(x_cw, y_cw)
print("LED модель: A_r(WW)=", round(AR_WW, 4), "| xy(WW)=", round(x_ww, 4), round(y_ww, 4),
      "| CCT(WW)=", round(cct_ww, 0), "K | duv=", round(duv_ww, 5))
print("LED модель: A_r(CW)=", round(AR_CW, 4), "| xy(CW)=", round(x_cw, 4), round(y_cw, 4),
      "| CCT(CW)=", round(cct_cw, 0), "K | duv=", round(duv_cw, 5))

# --- (б) смешивание S_mix = a*S_ww + b*S_cw, нормировка по потоку (Y=1) ---
SPD_WW1 = normalize_y1(SPD_WW)
SPD_CW1 = normalize_y1(SPD_CW)
AA = np.linspace(0.0, 1.0, 101)
mix_rows = []
for a in AA:
    spd = a * SPD_WW1 + (1.0 - a) * SPD_CW1
    x, y = xy_from_spd(spd)
    T, d = cct_duv(x, y)
    u, v = uv_from_xy(x, y)
    mix_rows.append((a, x, y, u, v, T, d))
MIX = pd.DataFrame(mix_rows, columns=["a", "x", "y", "u", "v", "CCT_K", "duv"])
MIX.to_csv(TAB / "block02_mixing_gamut.csv", index=False)
a_4000 = float(np.interp(4000.0, MIX["CCT_K"].values[::-1], MIX["a"].values[::-1]))
cct_a05 = float(np.interp(0.5, MIX["a"].values, MIX["CCT_K"].values))
cct_lin_a05 = 2700.0 + 0.5 * (6500.0 - 2700.0)
print("смешивание: a(4000K) =", round(a_4000, 4), "| CCT(a=0.5) =", round(cct_a05, 0),
      "K | линейная интерполяция K дала бы", cct_lin_a05, "K")
# проверка: точки смеси лежат на отрезке WW-CW в (x,y) (аддитивное смешивание)
dxs = x_cw - x_ww; dys = y_cw - y_ww; nrm = math.hypot(dxs, dys)
dist_seg = np.abs(dys * (MIX["x"].values - x_ww) - dxs * (MIX["y"].values - y_ww)) / nrm
print("макс. отклонение точек смеси от отрезка (x,y):", float(dist_seg.max()))

# --- (в) ограничения CCT: CRI/R9 -- качественно (см. текст), числа типовые из литературы ---

# --- (г) RGB-камера: модельные кривые Байера (ДОПУЩЕНИЕ) ---
# Гауссовы кривые, откалиброванные по пикам QE Sony IMX249 (FLIR EMVA): G 62.5%@523 нм,
# R 38.7%@628 нм; пик B ~48%@465 нм -- сценарное допущение.
QE_B = 0.48 * gauss(WL, 465.0, 35.0)
QE_G = 0.62 * gauss(WL, 523.0, 40.0)
QE_R = 0.39 * gauss(WL, 628.0, 45.0)

def channel_signals(spd_y1):
    sB = TRAP(spd_y1[VIS] * QE_B[VIS], WL[VIS])
    sG = TRAP(spd_y1[VIS] * QE_G[VIS], WL[VIS])
    sR = TRAP(spd_y1[VIS] * QE_R[VIS], WL[VIS])
    return np.array([sB, sG, sR])

CCT_LIST = [2200.0, 2700.0, 3000.0, 3500.0, 4000.0, 5000.0, 6500.0]
cmp_rows = []
sig_store = {}
for T in CCT_LIST:
    spd_p = normalize_y1(planck(WL, T))
    xp, yp = xy_from_spd(spd_p)
    Tp, dp = cct_duv(xp, yp)
    s = channel_signals(spd_p)
    sig_store[(T, "planckian")] = s
    cmp_rows.append(dict(cct_k=T, source="planckian", mix_fraction_a="",
        x=xp, y=yp, duv=dp, share_B=s[0] / s.sum(), share_G=s[1] / s.sum(),
        share_R=s[2] / s.sum()))
for T in [2700.0, 3000.0, 3500.0, 4000.0, 5000.0, 6500.0]:
    a = 1.0 if T == 2700.0 else (0.0 if T == 6500.0 else
        float(np.interp(T, MIX["CCT_K"].values[::-1], MIX["a"].values[::-1])))
    spd = a * SPD_WW1 + (1.0 - a) * SPD_CW1
    xm, ym = xy_from_spd(spd)
    Tm, dm = cct_duv(xm, ym)
    s = channel_signals(spd)
    sig_store[(T, "led_mix")] = s
    cmp_rows.append(dict(cct_k=T, source="led_mix", mix_fraction_a=round(a, 4),
        x=xm, y=ym, duv=dm, share_B=s[0] / s.sum(), share_G=s[1] / s.sum(),
        share_R=s[2] / s.sum()))
CMP = pd.DataFrame(cmp_rows)
s_ref = sig_store[(4000.0, "planckian")]
CMP["snr_total_rel"] = CMP.apply(lambda r: math.sqrt(sig_store[(r.cct_k, r.source)].sum() / s_ref.sum()), axis=1)
CMP["snr_weakest_rel"] = CMP.apply(lambda r: math.sqrt(min(sig_store[(r.cct_k, r.source)]) / min(s_ref)), axis=1)
CMP.to_csv(TAB / "block02_cct_comparison.csv", index=False)
print(CMP[['cct_k','source','mix_fraction_a','x','y','duv','share_B','share_G','share_R','snr_total_rel','snr_weakest_rel']].round(4).to_string(index=False))

# --- (д)-(е) отражение кожи/фона: сценарные модели (измерения не найдены в открытой
# литературе с достаточной детализацией; см. ссылки в block02.md) ---
RHO_SKIN = 0.30 + 0.20 / (1.0 + np.exp(-(WL - 580.0) / 30.0))   # 0.30 -> 0.50, красноватая
RHO_CONC = np.full_like(WL, 0.30)                                # серый бетон
RHO_STRAW = 0.45 + 0.10 / (1.0 + np.exp(-(WL - 560.0) / 25.0))   # 0.45 -> 0.55, желтоватая
def obj_signal(spd_y1, rho):
    return channel_signals(spd_y1 * rho)
def michelson(s1, s2):
    return (s1 - s2) / (s1 + s2)
print("--- контраст (Микельсон) по каналам ---")
for T, src, label in [(2700.0, "mix", "WW 2700"), (4000.0, "mix", "mix 4000"), (6500.0, "mix", "CW 6500")]:
    if src == "mix":
        a = 1.0 if T == 2700.0 else 0.0 if T == 6500.0 else a_4000
        spd = a * SPD_WW1 + (1.0 - a) * SPD_CW1
    sk, co, st = obj_signal(spd, RHO_SKIN), obj_signal(spd, RHO_CONC), obj_signal(spd, RHO_STRAW)
    cs_c = michelson(sk, co)
    cs_s = michelson(sk, st)
    print(label, "| кожа-бетон B/G/R:", np.round(cs_c, 4), "| кожа-солома B/G/R:", np.round(cs_s, 4))

# --- графики блока 2 ---
fig, axes = plt.subplots(1, 2, figsize=(12, 4.2))
for T, ls in [(2200.0, "-."), (2700.0, "-"), (4000.0, "--"), (5000.0, ":"), (6500.0, "-")]:
    spd = planck(WL, T)
    axes[0].plot(WL[VIS], spd[VIS] / spd[VIS].max(), ls, lw=1.4, label=str(int(T)) + " К")
axes[0].set_title("Планковские SPD (эталон), норм. на максимум")
axes[0].set_xlabel("λ, нм"); axes[0].set_ylabel("S(λ), отн. ед.")
axes[0].legend(); axes[0].grid(alpha=0.3)
a05 = 0.5
spd_mix05 = a05 * SPD_WW1 + (1 - a05) * SPD_CW1
for spd, lbl, ls in [(SPD_WW1, "модель WW (2700 К)", "-"), (SPD_CW1, "модель CW (6500 К)", "-"), (spd_mix05, "смесь a=0.5", "--")]:
    axes[1].plot(WL[VIS], spd[VIS], ls, lw=1.4, label=lbl)
axes[1].set_title("Модельные SPD LED (норм. по потоку Y=1): синий пик 450 нм + люминофор")
axes[1].set_xlabel("λ, нм"); axes[1].set_ylabel("S(λ) при Y=1")
axes[1].legend(); axes[1].grid(alpha=0.3)
for ax in axes: ax.set_xlim(380, 780)
fig.tight_layout(); fig.savefig(PLT / "block02_spd.png"); plt.close(fig)

fig, axes = plt.subplots(1, 2, figsize=(12, 5.0))
ax = axes[0]
ax.plot(XT, YT, "k-", lw=0.8, label="планковский локус")
ax.plot(MIX["x"], MIX["y"], "x", color="0.7", ms=3)
for T in [2700.0, 3000.0, 3500.0, 4000.0, 5000.0, 6500.0]:
    a = float(np.interp(T, MIX["CCT_K"].values[::-1], MIX["a"].values[::-1]))
    spd = a * SPD_WW1 + (1.0 - a) * SPD_CW1
    xm, ym = xy_from_spd(spd)
    ax.plot([xm], [ym], "o", ms=5, color="C2")
    ax.annotate(str(int(T)) + " К", (xm, ym), textcoords="offset points", xytext=(5, 4), fontsize=8)
ax.plot([x_ww], [y_ww], "o", ms=8, color="C3", label="канал WW (2700 К)")
ax.plot([x_cw], [y_cw], "s", ms=8, color="C0", label="канал CW (6500 К)")
ax.plot([x_ww, x_cw], [y_ww, y_cw], "k--", lw=1.2, label="отрезок смешивания")
ax.set_xlabel("x"); ax.set_ylabel("y")
ax.set_title("Цветовой график CIE 1931: линия смешивания WW-CW"); ax.legend(); ax.grid(alpha=0.3)
ax.set_xlim(0.20, 0.56); ax.set_ylim(0.20, 0.52)
ax = axes[1]
ax.plot(MIX["a"], MIX["CCT_K"], "-", lw=1.6, color="C2")
ax.axhline(2700, color="C3", lw=0.8, ls=":")
ax.axhline(6500, color="C0", lw=0.8, ls=":")
ax.plot([a_4000], [4000], "o", color="C2")
ax.annotate("4000 К при a=" + format(a_4000, ".3f"), (a_4000, 4000), textcoords="offset points", xytext=(8, 10), fontsize=8)
ax.plot([0.5], [cct_a05], "s", color="k")
ax.annotate("a=0.5: " + format(cct_a05, ".0f") + " К (линейно по К было бы " + str(int(cct_lin_a05)) + " К)",
    (0.5, cct_a05), textcoords="offset points", xytext=(-80, 12), fontsize=8)
ax.set_xlabel("доля тёплого канала a"); ax.set_ylabel("CCT, К")
ax.set_title("Нелинейность шкалы CCT вдоль линии смешивания")
ax.grid(alpha=0.3)
fig.tight_layout(); fig.savefig(PLT / "block02_gamut.png"); plt.close(fig)

fig, axes = plt.subplots(1, 3, figsize=(13.5, 3.8))
ax = axes[0]
ax.plot(WL[VIS], QE_B[VIS], color="C0", label="B (пик 465 нм)")
ax.plot(WL[VIS], QE_G[VIS], color="C1", label="G (пик 523 нм)")
ax.plot(WL[VIS], QE_R[VIS], color="C3", label="R (пик 628 нм)")
ax.plot(WL[VIS], 0.65 * SPD_WW1[VIS] / SPD_WW1[VIS].max(), "--", color="0.5", lw=1.0, label="SPD WW (ось справа)")
ax.plot(WL[VIS], 0.65 * SPD_CW1[VIS] / SPD_CW1[VIS].max(), ":", color="0.3", lw=1.0, label="SPD CW")
ax.set_title("Кривые QE Байера (модель по IMX249) и SPD"); ax.set_xlabel("λ, нм"); ax.set_ylabel("QE, отн.")
ax.legend(); ax.grid(alpha=0.3); ax.set_xlim(380, 780)
ax = axes[1]
tick = ["2200", "2700", "3000", "3500", "4000", "5000", "6500"]
bottoms = np.zeros(len(CCT_LIST))
for ch, col in [(0, "C0"), (1, "C1"), (2, "C3")]:
    vals = [sig_store[(T, "planckian")][ch] / sig_store[(T, "planckian")].sum() for T in CCT_LIST]
    ax.bar(tick, vals, bottom=bottoms, color=col, width=0.7, label=["B", "G", "R"][ch])
    bottoms += np.array(vals)
ax.set_title("Доли сигнала B/G/R при разных CCT (планковский)")
ax.set_ylabel("доля сигнала"); ax.set_ylim(0, 1); ax.legend(); ax.grid(alpha=0.3, axis="y")
ax = axes[2]
snr_t = [math.sqrt(sig_store[(T, "planckian")].sum() / s_ref.sum()) for T in CCT_LIST]
snr_w = [math.sqrt(min(sig_store[(T, "planckian")]) / min(s_ref)) for T in CCT_LIST]
ax.plot(tick, snr_t, "-o", color="k", label="SNR суммарный (отн.)")
ax.plot(tick, snr_w, "-s", color="C3", label="SNR слабейшего канала после AWB (отн.)")
ax.set_title("Относительный SNR (фотонный предел)"); ax.set_xlabel("CCT, К")
ax.legend(); ax.grid(alpha=0.3)
fig.tight_layout(); fig.savefig(PLT / "block02_camera_response.png"); plt.close(fig)
print("блок 2 готов")

# ================================================================
# БЛОК 3. Геометрия зоны обзора и спад освещённости
# ================================================================
HS = [1.0, 1.5, 2.0, 2.5, 3.0, 4.0]
HFOVS = [60.0, 75.0, 90.0, 110.0]
VFOVS = [40.0, 50.0, 60.0, 80.0]
geo_rows = []
for h in HS:
    for hf in HFOVS:
        for vf in VFOVS:
            W = 2.0 * h * math.tan(math.radians(hf / 2.0))
            L = 2.0 * h * math.tan(math.radians(vf / 2.0))
            S = W * L
            d_short = math.hypot(h, W / 2.0)
            d_long = math.hypot(h, L / 2.0)
            d_corner = math.sqrt(h * h + (W / 2.0) ** 2 + (L / 2.0) ** 2)
            th_s = math.degrees(math.acos(h / d_short))
            th_l = math.degrees(math.acos(h / d_long))
            th_c = math.degrees(math.acos(h / d_corner))
            cs, cl, cc = h / d_short, h / d_long, h / d_corner
            # среднее cos^3 / cos^4 по площади кадра (численно, сетка 101)
            xx = np.linspace(-W / 2, W / 2, 101)
            yy = np.linspace(-L / 2, L / 2, 101)
            XX, YY = np.meshgrid(xx, yy)
            ct = h / np.sqrt(h * h + XX ** 2 + YY ** 2)
            e3 = ct ** 3
            e4 = ct ** 4
            geo_rows.append(dict(h_m=h, hfov_deg=hf, vfov_deg=vf, W_m=W, L_m=L, S_m2=S,
                d_center_m=h, d_short_m=d_short, d_long_m=d_long, d_corner_m=d_corner,
                theta_short_deg=th_s, theta_long_deg=th_l, theta_corner_deg=th_c,
                E3_center=1.0, E3_short=cs ** 3, E3_long=cl ** 3, E3_corner=cc ** 3, E3_mean=float(e3.mean()),
                E4_center=1.0, E4_short=cs ** 4, E4_long=cl ** 4, E4_corner=cc ** 4, E4_mean=float(e4.mean())))
GEO = pd.DataFrame(geo_rows)
GEO.to_csv(TAB / "block03_geometry.csv", index=False)
print("block03_geometry.csv: строк =", len(GEO))
print(GEO[(GEO.h_m == 2.0) & (GEO.hfov_deg == 60.0) & (GEO.vfov_deg == 40.0)].T.to_string())

# чувствительность к высоте животного (спина на 0.2 м выше пола): h -> h-0.2
print("--- чувствительность к высоте спины (+0.2 м): h -> h-0.2 ---")
for h in HS:
    he = h - 0.2
    print("h =", h, "м: W", round(he / h, 4), "L", round(he / h, 4), "S", round((he / h) ** 2, 4),
          "| ΔS =", round((1 - (he / h) ** 2) * 100, 1), "% | E_центр (cos^4) =", round((h / he) ** 2, 4))

# наклон камеры ±5 градусов (h=2 м, 60x40): трассировка лучей
def tilt_footprint(h, hf, vf, tau_deg):
    tau = math.radians(tau_deg)
    a = math.tan(math.radians(hf / 2.0))
    b = math.tan(math.radians(vf / 2.0))
    pts = []
    for sa in (-1.0, 1.0):
        for sb in (-1.0, 1.0):
            dx = math.cos(tau) * sa * a - math.sin(tau)
            dy = sb * b
            dz = -math.sin(tau) * sa * a - math.cos(tau)
            t = h / -dz
            pts.append((t * dx, t * dy))
    pts.sort(key=lambda p: math.atan2(p[1], p[0]))
    # центр кадра
    dxc = -math.sin(tau)
    dzc = -math.cos(tau)
    tc = h / -dzc
    cx = tc * dxc
    return pts, cx
def poly_area(pts):
    n = len(pts)
    return 0.5 * abs(sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n)))
print("--- наклон камеры, h=2 м, 60x40 град ---")
pts0, cx0 = tilt_footprint(2.0, 60.0, 40.0, 0.0)
for tau in (-5.0, 0.0, 5.0):
    pts, cx = tilt_footprint(2.0, 60.0, 40.0, tau)
    print("tau =", tau, "град: центр x =", round(cx, 4), "м (h*tan tau =", round(2.0 * math.tan(math.radians(tau)), 4), "м) | S =", round(poly_area(pts), 4), "м2 | углы:", np.round(np.array(pts), 3))

# --- графики блока 3 ---
fig, ax = plt.subplots(figsize=(7.5, 6.2))
cols = ["C0", "C1", "C2", "C3", "C4", "C5"]
for h, c in zip(HS, cols):
    W = 2 * h * math.tan(math.radians(90 / 2))
    L = 2 * h * math.tan(math.radians(60 / 2))
    ax.add_patch(Rectangle((-W / 2, -L / 2), W, L, fill=False, edgecolor=c, lw=1.6,
        label="h=" + format(h, ".1f") + " м: " + format(W, ".2f") + "×" + format(L, ".2f") + " м, S=" + format(W * L, ".2f") + " м²"))
ax.set_xlabel("x (длинная сторона кадра), м"); ax.set_ylabel("y (короткая сторона), м")
ax.set_title("След кадра на полу при разных высотах (FOV 90×60°)")
ax.legend(fontsize=8); ax.set_aspect("equal"); ax.grid(alpha=0.3)
fig.tight_layout(); fig.savefig(PLT / "block03_footprint_examples.png"); plt.close(fig)

fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
for ax, h in zip(axes, [1.5, 3.0]):
    W = 2 * h * math.tan(math.radians(90 / 2))
    L = 2 * h * math.tan(math.radians(60 / 2))
    dc = math.sqrt(h * h + (W / 2) ** 2 + (L / 2) ** 2)
    s = np.linspace(0, 1, 300)
    r = s * math.sqrt((W / 2) ** 2 + (L / 2) ** 2)
    ct = h / np.sqrt(h * h + r * r)
    ax.plot(s, ct ** 3, label="cos³θ (точечный изотропный)")
    ax.plot(s, ct ** 4, label="cos⁴θ (точечный ламбертовский)")
    for s_mark, nm in [(0, "центр"), (W / 2 / math.sqrt((W / 2) ** 2 + (L / 2) ** 2), "сер. длинной"), (L / 2 / math.sqrt((W / 2) ** 2 + (L / 2) ** 2), "сер. короткой"), (1, "угол")]:
        ct_m = h / np.sqrt(h * h + (s_mark * math.sqrt((W / 2) ** 2 + (L / 2) ** 2)) ** 2)
        ax.plot([s_mark], [ct_m ** 3], "o", color="C0", ms=4)
        ax.plot([s_mark], [ct_m ** 4], "s", color="C1", ms=4)
    ax.set_title("h=" + format(h, ".1f") + " м, FOV 90×60°"); ax.set_xlabel("норм. расстояние вдоль диагонали s")
    ax.set_ylabel("E/E_центр"); ax.legend(); ax.grid(alpha=0.3); ax.set_ylim(0, 1.05)
fig.tight_layout(); fig.savefig(PLT / "block03_cos_falloff.png"); plt.close(fig)

fig, ax = plt.subplots(figsize=(8, 5.2))
for tau, c in [(-5.0, "C0"), (0.0, "C4"), (5.0, "C3")]:
    pts, cx = tilt_footprint(2.0, 60.0, 40.0, tau)
    ax.add_patch(Polygon(pts, closed=True, fill=True, alpha=0.25, color=c, label="наклон " + format(tau, ".0f") + "°"))
    ax.plot([cx], [0], "o", color=c, ms=7)
    ax.annotate("Δx=" + format(cx, ".3f") + " м", (cx, -0.30), ha="center", fontsize=8, color=c)
ax.axhline(0, color="0.6", lw=0.7)
ax.set_xlabel("x, м"); ax.set_ylabel("y, м")
ax.set_title("Смещение следа кадра при наклоне оптической оси (h=2 м, FOV 60×40°)")
ax.legend(); ax.set_aspect("equal"); ax.grid(alpha=0.3)
fig.tight_layout(); fig.savefig(PLT / "block03_tilt_effect.png"); plt.close(fig)
print("блок 3 готов")

# ================================================================
# БЛОК 4. Модели источников света и кольцевой светильник
# ================================================================
def cosm_m(fwhm_deg):
    """m = ln(0.5)/ln(cos(theta_h)), theta_h = FWHM/2 (полный угол FWHM)."""
    return math.log(0.5) / math.log(math.cos(math.radians(fwhm_deg) / 2.0))

def fwhm_from_m(m):
    return 2.0 * math.degrees(math.acos(0.5 ** (1.0 / m)))

# --- нормировки источников (численная проверка) ---
norm_rows = []
PHI0 = 1000.0
theta = np.linspace(0.0, math.pi / 2.0, 400001)
st = np.sin(theta)
for name, m, desc in [
    ("point_isotropic_4pi", None, "точечный изотропный: I = Φ/(4π), телесный угол 4π ср"),
    ("hemi_isotropic_cos0", 0.0, "полусферический изотропный: I = const при θ≤90°, Φ = 2π·I0"),
    ("lambertian_cos1", 1.0, "ламбертовский: I = I0·cosθ, Φ = π·I0, FWHM = 120°"),
    ("cosm_60", cosm_m(60.0), "cos^m, FWHM = 60°"),
    ("cosm_90", cosm_m(90.0), "cos^m, FWHM = 90°"),
]:
    if m is None:
        I0 = PHI0 / (4.0 * math.pi)
        phi_num = 4.0 * math.pi * I0
        phi_an = PHI0
        fwhm = 360.0
    else:
        I0 = PHI0 * (m + 1.0) / (2.0 * math.pi)
        phi_num = float(2.0 * math.pi * TRAP(I0 * np.cos(theta) ** m * st, theta))
        phi_an = 2.0 * math.pi * I0 / (m + 1.0)
        fwhm = 180.0 if m == 0.0 else fwhm_from_m(m)
    norm_rows.append(dict(model=name, description=desc,
        m="" if m is None else round(m, 5), I0_cd_for_1000lm=round(I0, 3),
        Phi_numeric_lm=round(phi_num, 3), Phi_analytic_lm=round(phi_an, 3),
        Omega_eq_sr=round(PHI0 / I0, 4), FWHM_deg=round(fwhm, 3)))
NORM = pd.DataFrame(norm_rows)
NORM.to_csv(TAB / "block04_sources_normalization.csv", index=False)
print("m для FWHM 60/90/120:", [round(cosm_m(f), 5) for f in (60.0, 90.0, 120.0)])
print(NORM.to_string(index=False))

def zone_grid(h, n=101, hfov=60.0, vfov=40.0):
    W = 2.0 * h * math.tan(math.radians(hfov / 2.0))
    L = 2.0 * h * math.tan(math.radians(vfov / 2.0))
    xx = np.linspace(-W / 2.0, W / 2.0, n)
    yy = np.linspace(-L / 2.0, L / 2.0, n)
    X, Y = np.meshgrid(xx, yy)
    return X, Y, W, L

def point_illum(h, Phi, model, n=101, hfov=60.0, vfov=40.0):
    X, Y, W, L = zone_grid(h, n, hfov, vfov)
    r2 = X ** 2 + Y ** 2
    h2 = h * h
    if model == "iso":
        E = Phi / (4.0 * math.pi) * h / (h2 + r2) ** 1.5
    elif model == "hemi":
        E = Phi / (2.0 * math.pi) * h / (h2 + r2) ** 1.5
    elif model == "lambert":
        E = Phi / math.pi * h2 / (h2 + r2) ** 2.0
    elif model == "cosm60":
        m = cosm_m(60.0)
        E = Phi * (m + 1.0) / (2.0 * math.pi) * h ** (m + 1.0) / (h2 + r2) ** ((m + 3.0) / 2.0)
    elif model == "cosm90":
        m = cosm_m(90.0)
        E = Phi * (m + 1.0) / (2.0 * math.pi) * h ** (m + 1.0) / (h2 + r2) ** ((m + 3.0) / 2.0)
    else:
        raise ValueError(model)
    return E, X, Y, W, L

def ring_illum(h, D_mm, N, fwhm_deg, Phi, variant, eta=1.0, kappa=1.0, n=101,
               hfov=60.0, vfov=40.0, m=None):
    X, Y, W, L = zone_grid(h, n, hfov, vfov)
    m0 = cosm_m(fwhm_deg) if m is None else m
    m_eff = m0 / kappa
    R = D_mm / 2000.0
    I0 = Phi * eta * (m_eff + 1.0) / (2.0 * math.pi * N)
    E = np.zeros_like(X)
    h2 = h * h
    for k in range(N):
        ph = 2.0 * math.pi * k / N
        xk = R * math.cos(ph)
        yk = R * math.sin(ph)
        vx = X - xk
        vy = Y - yk
        d = np.sqrt(vx * vx + vy * vy + h2)
        cosb = h / d
        if variant == "A":
            cosa = cosb
        else:
            un = math.hypot(R, h)
            cosa = (-xk * vx - yk * vy + h2) / (un * d)
        E += I0 * np.maximum(cosa, 0.0) ** m_eff * cosb / d ** 2
    return E, X, Y, W, L

def grid_metrics(E, W, L, Phi_out):
    n = E.shape[0]
    dA = (W / (n - 1.0)) * (L / (n - 1.0))
    c = n // 2
    return dict(E_min=float(E.min()), E_max=float(E.max()), E_mean=float(E.mean()),
        E_std=float(E.std()), CV=float(E.std() / E.mean()),
        Emin_Eavg=float(E.min() / E.mean()), Emin_Emax=float(E.min() / E.max()),
        E_center=float(E[c, c]), E_short=float(E[c, -1]), E_long=float(E[-1, c]),
        E_corner=float(E[-1, -1]), eta_util_zone=float(E.sum() * dA / Phi_out))

# --- показательные карты (строго 101×101) ---
scen = {}
scen["point_iso_h2"] = point_illum(2.0, 1000.0, "iso")
scen["point_lambert_h2"] = point_illum(2.0, 1000.0, "lambert")
scen["point_cosm90_h2"] = point_illum(2.0, 1000.0, "cosm90")
scen["ring_D250_N16_F90_h2_A"] = ring_illum(2.0, 250, 16, 90.0, 1000.0, "A")
scen["ring_D250_N16_F90_h2_B"] = ring_illum(2.0, 250, 16, 90.0, 1000.0, "B")
# метрики показательных сценариев (корректные W,L из кортежа)
SCEN_M = {nm: grid_metrics(E, W, L, 1000.0) for nm, (E, X, Y, W, L) in scen.items()}
print("--- показательные сценарии (h=2 м, 60×40°, Φ=1000 лм) ---")
for nm in SCEN_M:
    print(nm, {k2: round(v2, 3) for k2, v2 in SCEN_M[nm].items()})

# --- полный перебор кольца (сетка 51×51) + рассеиватель ---
ring_rows = []
for h in [1.5, 3.0]:
    for D in [150, 250, 350, 450]:
        for N in [8, 16, 32]:
            for fwhm in [60.0, 90.0, 120.0]:
                for variant in ["A", "B"]:
                    E, X, Y, W, L = ring_illum(h, D, N, fwhm, 1000.0, variant, n=51)
                    mm = grid_metrics(E, W, L, 1000.0)
                    ring_rows.append(dict(scenario="ring_base", D_mm=D, N=N, fwhm_deg=fwhm,
                        m=round(cosm_m(fwhm), 4), h_m=h, variant=variant, eta_dif=1.0, kappa=1.0,
                        m_eff=round(cosm_m(fwhm), 4), **mm, k_lx_per_lm=mm["E_center"] / 1000.0))
for eta in [0.70, 0.85, 1.00]:
    for kappa in [1.0, 1.3, 1.6]:
        for variant in ["A", "B"]:
            E, X, Y, W, L = ring_illum(2.0, 250, 16, 90.0, 1000.0, variant, eta=eta, kappa=kappa, n=51)
            mm = grid_metrics(E, W, L, 1000.0 * eta)
            ring_rows.append(dict(scenario="ring_diffuser", D_mm=250, N=16, fwhm_deg=90.0,
                m=round(cosm_m(90.0), 4), h_m=2.0, variant=variant, eta_dif=eta, kappa=kappa,
                m_eff=round(cosm_m(90.0) / kappa, 4), **mm, k_lx_per_lm=mm["E_center"] / (1000.0 * eta)))
RING = pd.DataFrame(ring_rows)

# --- сравнение с точечным ламбертовским при равных Φ и h ---
base = RING[RING.scenario == "ring_base"].copy()
p_rows = []
for h in [1.5, 3.0]:
    Ep, Xp, Yp, Wp, Lp = point_illum(h, 1000.0, "lambert", n=51)
    p_rows.append(dict(h_m=h, mp=grid_metrics(Ep, Wp, Lp, 1000.0)))
PM = {r["h_m"]: r["mp"] for r in p_rows}
base["CV_point"] = base.apply(lambda r: PM[r.h_m]["CV"], axis=1)
base["EminEavg_point"] = base.apply(lambda r: PM[r.h_m]["Emin_Eavg"], axis=1)
base["CV_ratio"] = base["CV"] / base["CV_point"]
base["EminEavg_ratio"] = base["Emin_Eavg"] / base["EminEavg_point"]
base["h_over_D"] = base.apply(lambda r: r.h_m / (r.D_mm / 1000.0), axis=1)
RING = pd.concat([base, RING[RING.scenario != "ring_base"]], ignore_index=True)
RING.to_csv(TAB / "block04_ring_metrics.csv", index=False)
print("block04_ring_metrics.csv: строк =", len(RING))

best_cv = base.loc[base["CV"].idxmin()]
best_uni = base.loc[base["Emin_Eavg"].idxmax()]
worst_cv = base.loc[base["CV"].idxmax()]
def fmt_series(s):
    out = {}
    for k2, v2 in s.items():
        out[k2] = round(v2, 4) if isinstance(v2, (int, float)) else v2
    return out
print("лучшая конфигурация по CV:", fmt_series(best_cv[["D_mm", "N", "fwhm_deg", "h_m", "variant", "CV", "Emin_Eavg", "Emin_Emax", "E_center", "eta_util_zone"]]))
print("лучшая по Emin/Eavg:", fmt_series(best_uni[["D_mm", "N", "fwhm_deg", "h_m", "variant", "CV", "Emin_Eavg", "E_center", "eta_util_zone"]]))
print("худшая по CV:", fmt_series(worst_cv[["D_mm", "N", "fwhm_deg", "h_m", "variant", "CV", "Emin_Eavg", "E_center"]]))
print("точечный ламбертовский h=1.5/3.0:", {h2: {k2: round(v2, 4) for k2, v2 in PM[h2].items()} for h2 in PM})

# карты 101×101 для лучшей/худшей конфигураций
b = best_cv
scen["ring_best_cv"] = ring_illum(b.h_m, b.D_mm, b.N, b.fwhm_deg, 1000.0, b.variant)
w = worst_cv
scen["ring_worst_cv"] = ring_illum(w.h_m, w.D_mm, w.N, w.fwhm_deg, 1000.0, w.variant)
u = best_uni
scen["ring_best_uniformity"] = ring_illum(u.h_m, u.D_mm, u.N, u.fwhm_deg, 1000.0, u.variant)

# --- анализ по h/D: где кольцо выигрывает у точечного ламбертовского ---
print("--- CV_ratio и EminEavg_ratio по диапазонам h/D ---")
for lo, hi in [(0, 5), (5, 10), (10, 15), (15, 25), (25, 45)]:
    sub = base[(base.h_over_D >= lo) & (base.h_over_D < hi)]
    if len(sub):
        print("h/D in [", lo, ",", hi, "): n =", len(sub),
              "| среднее CV_ratio =", round(sub.CV_ratio.mean(), 3),
              "| доля CV_ratio<1 =", round(float((sub.CV_ratio < 1).mean()), 3),
              "| среднее EminEavg_ratio =", round(sub.EminEavg_ratio.mean(), 3),
              "| доля EminEavg_ratio>1 =", round(float((sub.EminEavg_ratio > 1).mean()), 3))

# --- проверка линейности E ∝ Φ ---
E1, X1, Y1, W1, L1 = ring_illum(2.0, 250, 16, 90.0, 1000.0, "A", n=51)
E25, X25, Y25, W25, L25 = ring_illum(2.0, 250, 16, 90.0, 2500.0, "A", n=51)
print("линейность E ∝ Φ (кольцо): E(2500)/E(1000) =", float((E25 / E1).min()), "..", float((E25 / E1).max()))
Ep1, _, _, _, _ = point_illum(2.0, 1000.0, "lambert", n=51)
Ep25, _, _, _, _ = point_illum(2.0, 2500.0, "lambert", n=51)
print("линейность E ∝ Φ (точка): E(2500)/E(1000) =", float((Ep25 / Ep1).min()), "..", float((Ep25 / Ep1).max()))

# --- таблица k = E_center/Φ (пересчёт на потоки 250-5000 лм) ---
ks = []
for _, r in base.iterrows():
    ks.append(dict(source_type="ring", D_mm=r.D_mm, N=r.N, fwhm_deg=r.fwhm_deg, h_m=r.h_m,
        variant=r.variant, eta_dif=1.0, kappa=1.0, m_eff=r.m, k_lx_per_lm=r.k_lx_per_lm))
for _, r in RING[RING.scenario == "ring_diffuser"].iterrows():
    ks.append(dict(source_type="ring_diffuser", D_mm=r.D_mm, N=r.N, fwhm_deg=r.fwhm_deg, h_m=r.h_m,
        variant=r.variant, eta_dif=r.eta_dif, kappa=r.kappa, m_eff=r.m_eff, k_lx_per_lm=r.k_lx_per_lm))
for model in ["iso", "hemi", "lambert", "cosm60", "cosm90"]:
    for h in [1.5, 2.0, 2.5, 3.0]:
        E, X, Y, W, L = point_illum(h, 1000.0, model, n=51)
        mm = grid_metrics(E, W, L, 1000.0)
        ks.append(dict(source_type="point_" + model, D_mm="", N="", fwhm_deg="", h_m=h,
            variant="", eta_dif=1.0, kappa=1.0, m_eff="", k_lx_per_lm=mm["E_center"] / 1000.0))
KS = pd.DataFrame(ks)
KS.to_csv(TAB / "block04_flux_scaling.csv", index=False)
print("block04_flux_scaling.csv: строк =", len(KS))

# --- таблица показательных карт ---
grid_rows = []
for nm, (E, X, Y, W, L) in scen.items():
    for r in range(E.shape[0]):
        for cc in range(E.shape[1]):
            grid_rows.append(dict(scenario=nm, x_m=float(X[r, cc]), y_m=float(Y[r, cc]), E_lx=float(E[r, cc])))
GR = pd.DataFrame(grid_rows)
GR.to_csv(TAB / "block04_showcase_grids.csv", index=False)
print("block04_showcase_grids.csv: строк =", len(GR))

# --- точечные метрики ---
pt_rows = []
for model in ["iso", "hemi", "lambert", "cosm60", "cosm90"]:
    for h in [1.5, 2.0, 2.5, 3.0]:
        E, X, Y, W, L = point_illum(h, 1000.0, model, n=101)
        mm = grid_metrics(E, W, L, 1000.0)
        pt_rows.append(dict(model=model, h_m=h, W_m=W, L_m=L, **mm, k_lx_per_lm=mm["E_center"] / 1000.0))
PT = pd.DataFrame(pt_rows)
PT.to_csv(TAB / "block04_point_metrics.csv", index=False)
print("block04_point_metrics.csv: строк =", len(PT))

# --- графики блока 4 ---
fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.0))
for ax, nm, tl in [(axes[0], "point_iso_h2", "точечный изотропный"),
                   (axes[1], "point_lambert_h2", "точечный ламбертовский"),
                   (axes[2], "point_cosm90_h2", "точечный cos^m (FWHM 90°)")]:
    E, X, Y, W, L = scen[nm]
    mm = grid_metrics(E, W, L, 1000.0)
    im = ax.imshow(E, extent=[-W / 2, W / 2, -L / 2, L / 2], origin="lower", cmap="viridis")
    ax.set_title(tl + "\nE_центр=" + format(mm["E_center"], ".1f") + " лк, Emin/Eavg=" + format(mm["Emin_Eavg"], ".2f"))
    ax.set_xlabel("x, м"); ax.set_ylabel("y, м")
    fig.colorbar(im, ax=ax, label="E, лк", shrink=0.85)
fig.suptitle("Карты освещённости точечных источников, h=2 м, Φ=1000 лм, зона 60×40°", fontsize=10)
fig.tight_layout(); fig.savefig(PLT / "block04_point_maps.png"); plt.close(fig)

fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.0))
for ax, along in [(axes[0], "x"), (axes[1], "diag")]:
    for nm, lbl, ls in [("point_iso_h2", "изотропный", "-"), ("point_lambert_h2", "ламбертовский", "--"), ("point_cosm90_h2", "cos^m FWHM 90°", "-.")]:
        E, X, Y, W, L = scen[nm]
        c = E.shape[0] // 2
        if along == "x":
            prof = E[c, :] / E[c, c]
            xx = X[c, :]
            ax.plot(xx / (W / 2), prof, ls, lw=1.4, label=lbl)
            ax.axvline(1, color="0.6", lw=0.6)
            ax.set_xlabel("норм. координата x/(W/2)")
        else:
            idx = np.arange(E.shape[0])
            prof = E[idx, idx] / E[c, c]
            rr = np.sqrt(X[idx, idx] ** 2 + Y[idx, idx] ** 2)
            ax.plot(rr / math.sqrt((W / 2) ** 2 + (L / 2) ** 2), prof, ls, lw=1.4, label=lbl)
            ax.axvline(1, color="0.6", lw=0.6)
            ax.set_xlabel("норм. расстояние вдоль диагонали")
    ax.set_ylabel("E/E_центр"); ax.legend(); ax.grid(alpha=0.3); ax.set_ylim(0, 1.05)
fig.suptitle("Профили освещённости точечных источников (h=2 м, 60×40°)", fontsize=10)
fig.tight_layout(); fig.savefig(PLT / "block04_point_profiles.png"); plt.close(fig)

fig, axes = plt.subplots(3, 3, figsize=(12.5, 11.5))
for i, D in enumerate([150, 250, 350]):
    for j, fwhm in enumerate([60.0, 90.0, 120.0]):
        E, X, Y, W, L = ring_illum(2.0, D, 16, fwhm, 1000.0, "A")
        mm = grid_metrics(E, W, L, 1000.0)
        ax = axes[i, j]
        im = ax.imshow(E, extent=[-W / 2, W / 2, -L / 2, L / 2], origin="lower", cmap="viridis")
        ax.set_title("D=" + str(D) + " мм, FWHM=" + str(int(fwhm)) + "°\nEmin/Eavg=" + format(mm["Emin_Eavg"], ".2f") + ", CV=" + format(mm["CV"], ".2f") + ", E_ц=" + format(mm["E_center"], ".0f") + " лк", fontsize=8)
        ax.set_xlabel("x, м"); ax.set_ylabel("y, м")
        fig.colorbar(im, ax=ax, shrink=0.85, label="E, лк")
fig.suptitle("Карты освещённости кольца (N=16, h=2 м, Φ=1000 лм, вариант А: оси вниз), зона 60×40°", fontsize=10)
fig.tight_layout(); fig.savefig(PLT / "block04_ring_maps.png"); plt.close(fig)

fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.4))
mk = {"A": "o", "B": "^"}
cols = {60.0: "C0", 90.0: "C1", 120.0: "C2"}
for fwhm in [60.0, 90.0, 120.0]:
    for v in ["A", "B"]:
        sub = base[(base.fwhm_deg == fwhm) & (base.variant == v)]
        axes[0].plot(sub.h_over_D, sub.CV_ratio, mk[v], color=cols[fwhm], ms=5, alpha=0.7,
            label=("FWHM " + str(int(fwhm)) + "°" + (" (оси вниз)" if v == "A" else " (сведение в центр)"))[0] if False else None)
        axes[1].plot(sub.h_over_D, sub.EminEavg_ratio, mk[v], color=cols[fwhm], ms=5, alpha=0.7)
axes[0].axhline(1.0, color="k", lw=0.8, ls=":")
axes[1].axhline(1.0, color="k", lw=0.8, ls=":")
for fwhm in [60.0, 90.0, 120.0]:
    axes[0].plot([], [], "o", color=cols[fwhm], label="FWHM " + str(int(fwhm)) + "°")
axes[0].plot([], [], "o", color="0.4", label="вариант А")
axes[0].plot([], [], "^", color="0.4", label="вариант Б")
axes[0].set_xlabel("h/D"); axes[0].set_ylabel("CV_кольца / CV_точки"); axes[0].set_title("CV: <1 кольцо равномернее точки"); axes[0].legend(fontsize=8); axes[0].grid(alpha=0.3)
axes[1].set_xlabel("h/D"); axes[1].set_ylabel("Emin/Eavg кольца / Emin/Eavg точки"); axes[1].set_title("Emin/Eavg: >1 кольцо лучше"); axes[1].grid(alpha=0.3)
fig.suptitle("Кольцо против точечного ламбертовского источника (равные Φ и h)", fontsize=10)
fig.tight_layout(); fig.savefig(PLT / "block04_ring_vs_point.png"); plt.close(fig)

E3d, X3d, Y3d, W3d, L3d = scen["ring_best_cv"]
fig = plt.figure(figsize=(9.5, 6.5))
ax = fig.add_subplot(111, projection="3d")
ax.plot_surface(X3d, Y3d, E3d, cmap="viridis", linewidth=0, antialiased=True)
ax.set_xlabel("x, м"); ax.set_ylabel("y, м"); ax.set_zlabel("E, лк")
ax.set_title("Кольцо: D=" + str(int(b.D_mm)) + " мм, N=" + str(int(b.N)) + ", FWHM=" + str(int(b.fwhm_deg)) + "°, h=" + format(b.h_m, ".1f") + " м, вариант " + b.variant + " (лучшая по CV)", fontsize=9)
fig.tight_layout(); fig.savefig(PLT / "block04_surface3d.png"); plt.close(fig)

fig, ax = plt.subplots(figsize=(7.5, 4.5))
ff = np.linspace(10.0, 170.0, 400)
ax.plot(ff, [cosm_m(f) for f in ff], "-", lw=1.6)
for f in [60.0, 90.0, 120.0]:
    m_f = cosm_m(f)
    ax.plot([f], [m_f], "o", ms=6)
    ax.annotate("FWHM=" + str(int(f)) + "°, m=" + format(m_f, ".3f"), (f, m_f), textcoords="offset points", xytext=(6, 4), fontsize=8)
ax.set_xlabel("FWHM (полный угол), °"); ax.set_ylabel("m")
ax.set_title("cos^m: m = ln(0.5)/ln(cos(FWHM/2))"); ax.grid(alpha=0.3)
fig.tight_layout(); fig.savefig(PLT / "block04_fwhm_m.png"); plt.close(fig)
print("блок 4 готов")

# ================================================================
# БЛОК 5. Энергетика цепочки без двойного учёта потерь
# ================================================================
ETA_DRV = 0.92   # сценарно
ETA_TH = 0.88    # -0.30%/°C × 40°C = -12% (нагрев pn-перехода), сценарно, ОДИН раз
ETA_OPT = 0.85   # сценарно
ETA_DIF = 0.80   # сценарно

# k = E_центр / Φ_светильника для кольца D=250, N=16, FWHM=90°, h=2 м
k_B = SCEN_M["ring_D250_N16_F90_h2_B"]["E_center"] / 1000.0
k_A = SCEN_M["ring_D250_N16_F90_h2_A"]["E_center"] / 1000.0
print("k (E_центр/Φ_светильника), D=250, N=16, FWHM=90, h=2: вариант A =", round(k_A, 5), "| вариант B =", round(k_B, 5), "лк/лм")
K_USE = k_B

E_ADDS = [10.0, 20.0, 40.0, 60.0, 80.0, 100.0, 150.0, 200.0, 300.0]
LES = [60.0, 80.0, 100.0, 120.0, 150.0]
pw_rows = []
for e in E_ADDS:
    for le in LES:
        phi_fix = e / K_USE
        phi_bare = phi_fix / (ETA_TH * ETA_OPT * ETA_DIF)
        p_led = phi_bare / le
        p_el = p_led / ETA_DRV
        pw_rows.append(dict(E_add_lx=e, LE_lm_per_w=le, k_lx_per_lm=round(K_USE, 5),
            Phi_fixture_lm=phi_fix, Phi_bare_lm=phi_bare, P_LED_W=p_led, P_el_W=p_el))
PW = pd.DataFrame(pw_rows)
PW.to_csv(TAB / "block05_power.csv", index=False)
print("block05_power.csv: строк =", len(PW))
print(PW[PW.LE_lm_per_w == 100.0].round(4).to_string(index=False))

# ручной расчёт E=40 лк, LE=100 (см. block05.md)
phi_fix_m = 40.0 / K_USE
phi_bare_m = phi_fix_m / (ETA_TH * ETA_OPT * ETA_DIF)
p_led_m = phi_bare_m / 100.0
p_el_m = p_led_m / ETA_DRV
print("ручной расчёт E=40 лк, LE=100: Φ_fixture =", round(phi_fix_m, 2), "лм | Φ_bare =", round(phi_bare_m, 2),
      "лм | P_LED =", round(p_led_m, 3), "Вт | P_el =", round(p_el_m, 3), "Вт | светоотдача фикстуры =",
      round(ETA_DRV * 100.0 * ETA_TH * ETA_OPT * ETA_DIF, 2), "лм/Вт")

# энергия цикла
TCY = [2.0, 5.0, 10.0, 15.0, 30.0]
TRM = [0.5, 1.0, 2.0, 3.0, 5.0, 10.0]
en_rows = []
for e in E_ADDS:
    for le in LES:
        p_el = float(PW[(PW.E_add_lx == e) & (PW.LE_lm_per_w == le)]["P_el_W"].iloc[0])
        for tc in TCY:
            for tr in TRM:
                feas = 1 if 2.0 * tr <= tc else 0
                if feas:
                    u_max = 1.0
                    t_on = tc - tr   # площадь под линейной трапецией u(t)
                else:
                    u_max = tc / (2.0 * tr)
                    t_on = tc * tc / (4.0 * tr)
                w_j = p_el * t_on
                en_rows.append(dict(E_add_lx=e, LE_lm_per_w=le, P_el_W=p_el, T_cycle_s=tc, T_ramp_s=tr,
                    feasible=feas, u_max=u_max, W_J=w_j, W_Wh=w_j / 3600.0))
EN = pd.DataFrame(en_rows)
EN.to_csv(TAB / "block05_energy.csv", index=False)
print("block05_energy.csv: строк =", len(EN), "(9×5×5×6 = 1350)")

# --- графики блока 5 ---
fig, ax = plt.subplots(figsize=(8, 4.8))
for le in LES:
    sub = PW[PW.LE_lm_per_w == le]
    ax.plot(sub.E_add_lx, sub.P_el_W, "-o", ms=4, label="LE=" + str(int(le)) + " лм/Вт")
ax.plot([40], [p_el_m], "s", ms=9, color="k")
ax.annotate("E_add=40 лк, LE=100: P_el=" + format(p_el_m, ".2f") + " Вт", (40, p_el_m), textcoords="offset points", xytext=(10, 8), fontsize=8)
ax.set_xlabel("E_add в центре зоны, лк"); ax.set_ylabel("P_el, Вт")
ax.set_title("Потребляемая мощность светильника (кольцо D=250, N=16, FWHM=90°, h=2 м, вариант Б)")
ax.grid(alpha=0.3); ax.legend()
fig.tight_layout(); fig.savefig(PLT / "block05_power_vs_lux.png"); plt.close(fig)

sub_e = EN[(EN.E_add_lx == 40.0) & (EN.LE_lm_per_w == 100.0)]
heat = np.zeros((len(TRM), len(TCY)))
feas = np.zeros((len(TRM), len(TCY)))
for i, tr in enumerate(TRM):
    for j, tc in enumerate(TCY):
        r = sub_e[(sub_e.T_ramp_s == tr) & (sub_e.T_cycle_s == tc)]
        heat[i, j] = r.W_Wh.iloc[0]
        feas[i, j] = r.feasible.iloc[0]
fig, ax = plt.subplots(figsize=(7.5, 5.2))
im = ax.imshow(np.ma.masked_where(feas == 0, heat), aspect="auto", cmap="viridis")
ax.set_xticks(range(len(TCY))); ax.set_xticklabels([str(int(t)) for t in TCY])
ax.set_yticks(range(len(TRM))); ax.set_yticklabels([format(t, ".1f") for t in TRM])
ax.set_xlabel("T_cycle, с"); ax.set_ylabel("T_ramp, с")
for i in range(len(TRM)):
    for j in range(len(TCY)):
        if feas[i, j] == 1:
            ax.text(j, i, format(heat[i, j] * 1000, ".1f") + " мВт·ч", ha="center", va="center", fontsize=8, color="white")
        else:
            ax.text(j, i, "×", ha="center", va="center", fontsize=11, color="red")
ax.set_title("Энергия цикла, мВт·ч (E_add=40 лк, LE=100 лм/Вт); × — 2·T_ramp > T_cycle (нереализуемо)")
fig.colorbar(im, ax=ax, label="W, Вт·ч", shrink=0.85)
fig.tight_layout(); fig.savefig(PLT / "block05_energy_heatmap.png"); plt.close(fig)

fig, axes = plt.subplots(1, 2, figsize=(12, 4.2))
ax = axes[0]
ax.barh(["P_el (сеть)", "P_LED (на LED)"], [p_el_m, p_led_m], color=["C0", "C1"])
ax.barh(["P_LED (на LED)"], [p_el_m - p_led_m], left=[p_led_m], color="C3", alpha=0.6)
ax.set_title("Мощность: η_driver=0.92"); ax.set_xlabel("Вт"); ax.grid(alpha=0.3, axis="x")
for i, v in enumerate([p_el_m, p_led_m]):
    ax.text(v * 1.02, i, format(v, ".2f") + " Вт", va="center", fontsize=8)
ax = axes[1]
stages = ["Φ_bare (LED)", "после η_thermal 0.88", "после η_optical 0.85", "Φ_fixture (после η_diffuser 0.80)", "Φ_useful (η_util=0.7)"]
vals = [phi_bare_m, phi_bare_m * ETA_TH, phi_bare_m * ETA_TH * ETA_OPT, phi_fix_m, phi_fix_m * 0.7]
ax.barh(stages, vals, color=["C0", "C1", "C2", "C3", "C4"])
ax.set_title("Поток: потери по цепочке (без двойного учёта)"); ax.set_xlabel("лм"); ax.grid(alpha=0.3, axis="x")
for i, v in enumerate(vals):
    ax.text(v * 1.02, i, format(v, ".0f") + " лм", va="center", fontsize=8)
fig.suptitle("Бюджет потерь, E_add=40 лк, LE=100 лм/Вт", fontsize=10)
fig.tight_layout(); fig.savefig(PLT / "block05_loss_budget.png"); plt.close(fig)
print("блок 5 готов")

print("======== СВОДКА ДЛЯ ОТЧЁТА ========")
print("duv: WW =", round(duv_ww, 5), "| CW =", round(duv_cw, 5))
print("доли сигнала (планковский) 2700/4000/6500: B/G/R =",
      np.round(sig_store[(2700.0, "planckian")] / sig_store[(2700.0, "planckian")].sum(), 3),
      np.round(sig_store[(4000.0, "planckian")] / sig_store[(4000.0, "planckian")].sum(), 3),
      np.round(sig_store[(6500.0, "planckian")] / sig_store[(6500.0, "planckian")].sum(), 3))
print("η_util_zone (кольцо D250/N16/F90/h2, A/B):",
      round(SCEN_M["ring_D250_N16_F90_h2_A"]["eta_util_zone"], 4),
      round(SCEN_M["ring_D250_N16_F90_h2_B"]["eta_util_zone"], 4))
print("фикстурная светоотдача при LE=100: Φ_fixture/P_el =", round(ETA_DRV * 100 * ETA_TH * ETA_OPT * ETA_DIF, 2), "лм/Вт")
print("готово: все блоки")