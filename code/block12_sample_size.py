#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Блок 12 «АгроМонитор» — обоснование объёма выборки полевого сравнения
постоянной и адаптивной подсветки (парный дизайн, тест McNemar).

Запуск:
  /Users/akim/Documents/deepseek-harness/default-workspace/.venv/bin/python \
    /Users/akim/Documents/deepseek-harness/default-workspace/AgroMonitor_lighting_study/code/block12_sample_size.py

Выходные файлы:
  tables/block12_sample_size.csv          — DEFF, N_eff, требуемые N и K от rho(1)
  tables/block12_mcnemar_sensitivity.csv  — чувствительность n0 к psi и delta
  plots/block12_sample_size.png           — трёхпанельный график, dpi=200

Все входные величины — сценарные допущения (параметры оборудования в
inputs/agromonitor_parameters.json неизвестны); см. blocks/block12.md, раздел 12.4.
"""

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats
from pathlib import Path

SEED = 20261223
rng = np.random.default_rng(SEED)

ROOT = Path(__file__).resolve().parents[1]
TABLES = ROOT / "tables"
PLOTS = ROOT / "plots"
TABLES.mkdir(exist_ok=True)
PLOTS.mkdir(exist_ok=True)

# ---------------------------------------------------------------- параметры
ALPHA = 0.05          # двусторонний уровень значимости
POWER = 0.80          # мощность 1 - beta
DELTA = 0.10          # минимально обнаруживаемая разность recall, 10 п.п.
PSI = 0.15            # суммарная доля дискордантных пар кадров p12 + p21 (допущение)
M_FRAMES = 60         # кадров на серию (остановка ~4 с при 15 fps; stop_duration_s = null)
K_MIN = 20            # минимум независимых серий (разные остановки/дни)

Z_A = stats.norm.ppf(1.0 - ALPHA / 2.0)   # 1.959964
Z_B = stats.norm.ppf(POWER)               # 0.841621

# ------------------------------------------------- McNemar: n0 пар кадров
# n0 = psi * (z_{1-alpha/2} + z_{1-beta})^2 / delta^2
n0 = PSI * (Z_A + Z_B) ** 2 / DELTA ** 2
n0_int = int(np.ceil(n0))

print("=" * 72)
print("Блок 12. Обоснование объёма выборки (парный дизайн, тест McNemar)")
print("=" * 72)
print(f"alpha (двустор.)            = {ALPHA}")
print(f"мощность 1 - beta           = {POWER}")
print(f"delta (разность recall)     = {DELTA} ({DELTA*100:.0f} п.п.)")
print(f"psi = p12 + p21 (допущение) = {PSI}")
print(f"z_{{1-alpha/2}}              = {Z_A:.6f}")
print(f"z_{{1-beta}}                 = {Z_B:.6f}")
print(f"n0 = psi*(zA+zB)^2/delta^2  = {n0:.2f} -> {n0_int} независимых пар кадров")
print()

# ------------------------------------------------- DEFF и требуемый объём
def deff_ar1(rho: float) -> float:
    """DEFF = (1+rho)/(1-rho) для AR(1) rho(k)=rho^k: 1+2*sum rho^k."""
    return np.round((1.0 + rho) / (1.0 - rho), 12)

rhos = np.round(np.arange(0.0, 0.91, 0.05), 2)  # 0.0 ... 0.9
rows = []
for rho in rhos:
    deff = deff_ar1(float(rho))
    n_eff_series = M_FRAMES / deff                 # эффект. наблюдений в серии
    n_total = int(np.ceil(n0_int * deff))          # требуемое число пар кадров
    k_req = int(np.ceil(n_total / M_FRAMES))       # требуемое число серий
    k_fin = max(K_MIN, k_req)                      # с учётом минимума K_min
    rows.append({
        "rho1": rho,
        "deff": round(deff, 3),
        "n_eff_in_series_N60": round(n_eff_series, 2),
        "n_pairs_required_total": n_total,
        "k_series_required": k_req,
        "k_series_recommended": k_fin,
    })

df = pd.DataFrame(rows)
df.to_csv(TABLES / "block12_sample_size.csv", index=False, encoding="utf-8")
print("tables/block12_sample_size.csv")
print(df.to_string(index=False))
print()

# ----------------------------------------------- чувствительность n0 к psi, delta
psis = [0.10, 0.15, 0.20, 0.30]
deltas = [0.05, 0.10, 0.15]
sens = []
for psi in psis:
    for delta in deltas:
        n = psi * (Z_A + Z_B) ** 2 / delta ** 2
        sens.append({
            "psi": psi,
            "delta": delta,
            "n0_independent_pairs": int(np.ceil(n)),
        })
df_sens = pd.DataFrame(sens)
df_sens.to_csv(TABLES / "block12_mcnemar_sensitivity.csv", index=False, encoding="utf-8")
print("tables/block12_mcnemar_sensitivity.csv")
print(df_sens.to_string(index=False))
print()

# -------------------------- проверка формулы DEFF моделированием AR(1)
print("Проверка DEFF моделированием (AR(1), seed=%d):" % SEED)
N_SIM = 200
B_SIM = 2000
rho_check = [0.5, 0.8, 0.9]
emp = []
for rho in rho_check:
    means = np.empty(B_SIM)
    for b in range(B_SIM):
        eps = rng.normal(size=N_SIM)
        x = np.empty(N_SIM)
        x[0] = eps[0]
        for t in range(1, N_SIM):
            x[t] = rho * x[t - 1] + np.sqrt(1.0 - rho * rho) * eps[t]
        means[b] = x.mean()
    var_ar1 = means.var(ddof=1)
    var_iid = 1.0 / N_SIM
    deff_emp = var_ar1 / var_iid
    emp.append(deff_emp)
    print(f"  rho={rho}: DEFF теор.={deff_ar1(rho):6.2f}  "
          f"эмпир.={deff_emp:6.2f}  (N={N_SIM}, B={B_SIM})")
print()

# ------------------------------------------------------------------ график
fig, axes = plt.subplots(1, 3, figsize=(15, 4.6))

# Панель 1: N_eff внутри серии из M кадров как функция rho(1)
ax = axes[0]
rho_grid = np.linspace(0.0, 0.95, 96)
ax.plot(rho_grid, M_FRAMES / deff_ar1(rho_grid), color="#1f77b4", lw=2)
ax.axvline(0.8, color="gray", ls="--", lw=1)
ax.axhline(M_FRAMES / deff_ar1(0.8), color="gray", ls="--", lw=1)
ax.plot([0.8], [M_FRAMES / deff_ar1(0.8)], "o", color="#d62728", ms=7)
ax.annotate(
    "ρ(1)=0.8\nN_eff=%.1f\nDEFF=9" % (M_FRAMES / deff_ar1(0.8)),
    xy=(0.8, M_FRAMES / deff_ar1(0.8)),
    xytext=(0.55, 20),
    fontsize=9,
    arrowprops=dict(arrowstyle="->", color="black"),
)
ax.set_xlabel("Автокорреляция соседних кадров ρ(1)")
ax.set_ylabel("N_eff — эффективное число кадров в серии (M=60)")
ax.set_title("а) Эффективный размер серии")
ax.grid(alpha=0.3)

# Панель 2: требуемое число пар кадров и серий как функция rho(1)
ax = axes[1]
rho_grid2 = np.linspace(0.0, 0.92, 93)
n_req = n0_int * deff_ar1(rho_grid2)
k_req = np.ceil(n_req / M_FRAMES)
ax.plot(rho_grid2, n_req, color="#1f77b4", lw=2, label="Требуемое число пар кадров N")
ax.set_xlabel("Автокорреляция соседних кадров ρ(1)")
ax.set_ylabel("N — требуемое число пар кадров", color="#1f77b4")
ax.tick_params(axis="y", labelcolor="#1f77b4")
ax2 = ax.twinx()
ax2.plot(rho_grid2, k_req, color="#d62728", lw=2, ls="--", label="Требуемое число серий K")
ax2.axhline(K_MIN, color="green", ls=":", lw=1.5)
ax2.text(0.62, K_MIN + 0.8, "минимум K=20", color="green", fontsize=9)
ax2.set_ylabel("K — число серий (M=60 кадров)", color="#d62728")
ax2.tick_params(axis="y", labelcolor="#d62728")
ax2.set_ylim(0, 55)
ax.set_title("б) Требуемый объём (n0=%d, δ=0.10, ψ=0.15)" % n0_int)
ax.grid(alpha=0.3)

# Панель 3: проверка формулы DEFF моделированием
ax = axes[2]
ax.plot([1, 19], [1, 19], color="gray", ls="--", lw=1, label="Идеальное совпадение")
ax.plot([deff_ar1(r) for r in rho_check], emp, "o", ms=8,
        color="#2ca02c", label="AR(1), N=200, B=2000")
for r, e in zip(rho_check, emp):
    ax.annotate("ρ=%.1f" % r, xy=(deff_ar1(r), e), xytext=(deff_ar1(r) + 0.3, e + 0.3), fontsize=9)
ax.set_xlabel("Теоретический DEFF = (1+ρ)/(1−ρ)")
ax.set_ylabel("Эмпирический DEFF (симуляция)")
ax.set_title("в) Проверка формулы DEFF, seed=20261223")
ax.grid(alpha=0.3)
ax.legend(fontsize=9, loc="upper left")

fig.suptitle("Блок 12. Объём выборки полевого сравнения постоянной и адаптивной подсветки\n"
             "(парный тест McNemar; сценарные допущения: ψ=0.15, δ=0.10, α=0.05, мощность 0.8, M=60 кадров/серию)",
             fontsize=10)
fig.tight_layout(rect=[0, 0, 1, 0.93])
out_png = PLOTS / "block12_sample_size.png"
fig.savefig(out_png, dpi=200)
plt.close(fig)
print("plots/block12_sample_size.png  (dpi=200)")

print()
n_k = int(np.ceil(n0_int * deff_ar1(0.8)))
k_at_08 = max(K_MIN, int(np.ceil(n_k / M_FRAMES)))
print("Вывод: при rho(1)=0.8 DEFF=9; требуется ~%d пар кадров -> %d серий по %d кадров;"
      % (n_k, k_at_08, M_FRAMES))
print("принимаем K=%d серий на каждый фоновый режим (2 режима -> %d пар съёмок)." % (K_MIN, 2 * K_MIN))
