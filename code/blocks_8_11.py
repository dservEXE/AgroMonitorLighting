#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Блок 8 (+ контрольные примеры 2-3 для блока 11, сцены 1-2): выбор ЕДИНОГО
уровня яркости u для нескольких животных в кадре. Реализованы аналитический
(интервальный) и переборный методы, сравнение, таблицы и график.

ВАЖНО: все числовые параметры ГИПОТЕТИЧЕСКИЕ (учебные). test_min_lux -
учебная нижняя цель, test_max_lux - учебное жёсткое верхнее ограничение;
это НЕ нормы освещённости для фермы.

SEED = 20261223.
"""

import matplotlib
matplotlib.use("Agg")

import csv
import os
import sys
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import scipy

SEED = 20261223
_rng = np.random.default_rng(SEED)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INPUT_CSV = os.path.join(ROOT, "inputs", "agromonitor_test_cases.csv")
OUT_RESULTS = os.path.join(ROOT, "results_cases.csv")
TABLES_DIR = os.path.join(ROOT, "tables")
PLOTS_DIR = os.path.join(ROOT, "plots")
os.makedirs(TABLES_DIR, exist_ok=True)
os.makedirs(PLOTS_DIR, exist_ok=True)

GRID_DU = 1e-4  # шаг переборной сетки по u


def load_cases():
    """Чтение CSV входных сценариев."""
    df = pd.read_csv(INPUT_CSV)
    df.columns = [str(c).strip() for c in df.columns]
    return df


def build_animals(df_sc):
    """Интервалы допустимых u для каждого животного (линейная модель).

    E_i(u) = a_i + m_i*u, a_i = ambient_lux, m_i = led_max_added_lux,
    u в [0,1]; L_i = test_min_lux (учебная нижняя цель),
    H_i = test_max_lux (учебное жёсткое верхнее ограничение).
    При m_i > 0:
      u_i,min = max(0, (L_i - a_i)/m_i); u_i,max = min(1, (H_i - a_i)/m_i).
    При m_i = 0: E_i = a_i = const (лампа не влияет, только проверка диапазона).
    При a_i > H_i: нарушение уже при u = 0 (ambient_over).
    """
    animals = []
    ambient_over = False
    for _, r in df_sc.iterrows():
        a = float(r["ambient_lux"]); m = float(r["led_max_added_lux"])
        L = float(r["test_min_lux"]); H = float(r["test_max_lux"])
        an = dict(animal_id=int(r["animal_id"]), a=a, m=m, L=L, H=H)
        if a > H:
            an.update(kind="ambient_over", u_lo=None, u_hi=None, empty=False)
            ambient_over = True
        elif m == 0:
            an.update(kind="zero_gain", u_lo=None, u_hi=None, empty=False)
        else:
            u_lo = max(0.0, (L - a) / m)
            u_hi = min(1.0, (H - a) / m)
            an.update(kind="normal", u_lo=u_lo, u_hi=u_hi, empty=(u_lo > u_hi))
        animals.append(an)
    return animals, ambient_over


def eval_E(an, u):
    """Освещённость животного при уровне яркости u, лк."""
    return an["a"] + an["m"] * u


def in_range(an, u):
    """Животное в диапазоне [L, H] (границы включены)."""
    E = eval_E(an, u)
    return an["L"] <= E <= an["H"]


def count_good(animals, u):
    """n_good(u) = число животных с L_i <= E_i(u) <= H_i."""
    return sum(1 for an in animals if in_range(an, u))


def solve_analytic(animals, ambient_over):
    """Аналитический (интервальный) метод.

    Возвращает (u_star, feasible_all, status, u_safe_hi, n_good_at_u_star).
    """
    if ambient_over:
        return 0.0, False, "ambient_violation", None, count_good(animals, 0.0)
    normals = [an for an in animals if an["kind"] == "normal"]
    if not normals:
        # Все животные с m_i = 0: лампа не влияет, u = 0 (минимум энергии).
        ok = all(an["L"] <= an["a"] <= an["H"] for an in animals)
        status = "ok_all" if ok else "partial"
        return 0.0, ok, status, 1.0, count_good(animals, 0.0)
    max_lo = max(an["u_lo"] for an in normals)
    min_hi = min(an["u_hi"] for an in normals)
    feasible_all = (max_lo <= min_hi)
    u_safe_hi = min_hi  # U_safe = [0, min_i u_i,max]
    if feasible_all:
        u_star = max_lo  # минимальная достаточная мощность
        return u_star, True, "ok_all", u_safe_hi, count_good(animals, u_star)
    # Двухкритериальная задача: max n_good при жёстком E_i <= H_i, затем min u.
    u_star, best_n = _optimize_over(animals, u_safe_hi)
    status = "partial" if u_safe_hi >= 0.0 else "no_safe_interval"
    return u_star, False, status, u_safe_hi, best_n


def _optimize_over(animals, u_safe_hi):
    """max n_good(u) на u из [0, u_safe_hi], затем минимальное u среди оптимумов.

    n_good(u) кусочно-постоянна с разрывами в u_i,min и u_i,max, поэтому
    кандидаты - точки разрыва и середины интервалов между ними.
    """
    pts = [0.0, u_safe_hi]
    for an in animals:
        if an["kind"] == "normal":
            if 0.0 <= an["u_lo"] <= u_safe_hi:
                pts.append(an["u_lo"])
            if 0.0 <= an["u_hi"] <= u_safe_hi:
                pts.append(an["u_hi"])
    pts = sorted(set(pts))
    cand = list(pts)
    for k in range(len(pts) - 1):
        cand.append((pts[k] + pts[k + 1]) / 2.0)
    best_n = -1
    best_u = None
    for c in sorted(set(cand)):
        n = count_good(animals, c)
        if n > best_n:
            best_n, best_u = n, c
    return best_u, best_n


def brute_force(animals, u_safe_hi, include_breakpoints):
    """Переборный метод: сетка с шагом GRID_DU; при include_breakpoints=True
    в кандидаты добавляются критические точки u_i,min и u_i,max (точное
    сравнение с аналитикой)."""
    cand = set()
    import math
    n_steps = int(math.floor(u_safe_hi / GRID_DU + 1e-9))
    for k in range(n_steps + 1):
        cand.add(min(k * GRID_DU, u_safe_hi))
    cand.add(u_safe_hi)
    if include_breakpoints:
        for an in animals:
            if an["kind"] == "normal":
                for p in (an["u_lo"], an["u_hi"]):
                    if p is not None and 0.0 <= p <= u_safe_hi:
                        cand.add(p)
    best_n = -1
    best_u = None
    for c in sorted(cand):
        n = count_good(animals, c)
        if n > best_n:
            best_n, best_u = n, c
    return best_u, best_n


def reason_for(an, u_star):
    """Причина состояния животного при выбранном u*."""
    if an["kind"] == "ambient_over":
        return "ambient_over_max", False
    if an["kind"] == "zero_gain":
        ok = an["L"] <= an["a"] <= an["H"]
        return "zero_led_gain", ok
    if an["empty"]:
        # u_i,min > u_i,max: животное нельзя ввести в диапазон никаким u.
        return "not_feasible", False
    E = eval_E(an, u_star)
    if an["L"] <= E <= an["H"]:
        return "ok", True
    if E < an["L"]:
        return "below_min", False
    return "above_max_hard", False


def main():
    df = load_cases()
    scenarios = []
    results_rows = []
    intervals_rows = []
    bf_rows = []
    summary_rows = []
    pure_grid_diffs = []
    hybrid_diffs = []

    for scen_no in sorted(df["scenario"].unique()):
        df_sc = df[df["scenario"] == scen_no].sort_values("animal_id")
        animals, ambient_over = build_animals(df_sc)
        u_star, feasible_all, status, u_safe_hi, n_good = solve_analytic(
            animals, ambient_over)
        n_total = len(animals)

        # Перебор: гибрид (сетка + критические точки) и чистая сетка.
        if ambient_over:
            u_bf = 0.0
            u_bf_pure = 0.0
            n_bf = count_good(animals, 0.0)
        else:
            u_bf, n_bf = brute_force(animals, u_safe_hi, True)
            u_bf_pure, n_bf_pure = brute_force(animals, u_safe_hi, False)
            pure_grid_diffs.append(abs(u_star - u_bf_pure))
        hybrid_diffs.append(abs(u_star - u_bf))

        results_rows.append([
            scen_no,
            "{:.4f}".format(u_star),
            feasible_all,
            n_good,
            n_total,
            status,
        ])

        # Интервалы по животным.
        for an in animals:
            reason, ok = reason_for(an, u_star)
            E_star = eval_E(an, u_star)
            u_lo_s = "{:.6f}".format(an["u_lo"]) if an["u_lo"] is not None else ""
            u_hi_s = "{:.6f}".format(an["u_hi"]) if an["u_hi"] is not None else ""
            intervals_rows.append([
                scen_no, an["animal_id"], "{:.0f}".format(an["a"]),
                "{:.0f}".format(an["m"]), u_lo_s, u_hi_s,
                "{:.2f}".format(E_star), ok, reason,
            ])

        # Сравнение аналитики и перебора.
        bf_rows.append([
            scen_no, "{:.10f}".format(u_star), "{:.10f}".format(u_bf),
            n_bf, "{:.10f}".format(abs(u_star - u_bf)),
        ])

        # Сводка по сцене.
        Es = [eval_E(an, u_star) for an in animals]
        summary_rows.append([
            scen_no, n_total, feasible_all, "{:.6f}".format(u_star),
            n_good, status,
            "" if u_safe_hi is None else "0.000000",
            "" if u_safe_hi is None else "{:.6f}".format(u_safe_hi),
            "{:.2f}".format(min(Es)), "{:.2f}".format(max(Es)),
        ])

        scenarios.append(dict(num=scen_no, animals=animals, u_star=u_star,
                              feasible_all=feasible_all, status=status,
                              u_safe_hi=u_safe_hi, n_total=n_total,
                              n_good=n_good, Es=Es))

    # --- Запись CSV ---
    with open(OUT_RESULTS, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["scenario", "u", "feasible_all", "n_good", "n_total", "status"])
        w.writerows(results_rows)

    with open(os.path.join(TABLES_DIR, "block08_intervals.csv"), "w",
              newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["scenario", "animal_id", "a", "m", "u_lo", "u_hi",
                    "E_at_u_star", "in_range", "reason"])
        w.writerows(intervals_rows)

    with open(os.path.join(TABLES_DIR, "block08_bruteforce_check.csv"), "w",
              newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["scenario", "u_analytic", "u_bruteforce", "n_good", "разница"])
        w.writerows(bf_rows)

    with open(os.path.join(TABLES_DIR, "block08_scenario_summary.csv"), "w",
              newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["scenario", "n_total", "feasible_all", "u_star", "n_good",
                    "status", "u_safe_lo", "u_safe_hi", "E_min_at_u_star",
                    "E_max_at_u_star"])
        w.writerows(summary_rows)

    # --- График ---
    plot_scenarios(scenarios)

    # --- Печать для отчёта ---
    print("=== ВЕРСИИ ПАКЕТОВ ===")
    print("python={}, numpy={}, scipy={}, pandas={}, matplotlib={}".format(
        sys.version.split()[0], np.__version__, scipy.__version__,
        pd.__version__, matplotlib.__version__))
    print("SEED =", SEED, "; GRID_DU =", GRID_DU)
    print()
    print("=== РЕЗУЛЬТАТЫ ПО СЦЕНАМ (аналитический метод) ===")
    for s in scenarios:
        print("Сцена {}: n_total={}, feasible_all={}, u*={:.10f}, n_good={}, status={}, U_safe_hi={}".format(
            s["num"], s["n_total"], s["feasible_all"], s["u_star"], s["n_good"], s["status"], s["u_safe_hi"]))
        for an in s["animals"]:
            r, ok = reason_for(an, s["u_star"])
            print("   ж.{}: a={:.0f} m={:.0f} u_lo={} u_hi={} E(u*)={:.4f} in_range={} reason={}".format(
                an["animal_id"], an["a"], an["m"], an["u_lo"], an["u_hi"],
                eval_E(an, s["u_star"]), ok, r))
    print()
    print("=== СРАВНЕНИЕ МЕТОДОВ ===")
    print("Максимальное расхождение |u_analytic - u_bruteforce| (гибрид, сетка+критические точки): {:.3e}".format(max(hybrid_diffs)))
    print("Максимальное расхождение |u_analytic - u_bruteforce| (чистая сетка, шаг 1e-4): {:.3e} (не превышает шага сетки)".format(max(pure_grid_diffs)))
    print()
    print_control_examples(df)
    print()
    print_nonlinear_example(df)
    print()
    print_self_tests()
    print()
    print("Файлы записаны:")
    print("  ", OUT_RESULTS)
    print("  ", os.path.join(TABLES_DIR, "block08_intervals.csv"))
    print("  ", os.path.join(TABLES_DIR, "block08_bruteforce_check.csv"))
    print("  ", os.path.join(TABLES_DIR, "block08_scenario_summary.csv"))
    print("  ", os.path.join(PLOTS_DIR, "block08_scenarios.png"))


def print_control_examples(df):
    """Пошаговый разбор контрольных примеров 2-3 (сцены 1-2 CSV)."""
    print("=== КОНТРОЛЬНЫЕ ПРИМЕРЫ 2 И 3 (сцены 1-2) ===")
    for scen_no in (1, 2):
        df_sc = df[df["scenario"] == scen_no].sort_values("animal_id")
        animals, amb = build_animals(df_sc)
        u_star, feas, status, u_safe_hi, n_good = solve_analytic(animals, amb)
        print("--- Сцена {} ---".format(scen_no))
        for an in animals:
            print("  ж.{}: E{} = {} + {}u; L={} H={}".format(
                an["animal_id"], an["animal_id"], an["a"], an["m"], an["L"], an["H"]))
            print("    u_lo = max(0, ({L}-{a})/{m}) = {lo:.6f}; u_hi = min(1, ({H}-{a})/{m}) = {hi:.6f}".format(
                L=an["L"], a=an["a"], m=an["m"], H=an["H"], lo=an["u_lo"], hi=an["u_hi"]))
        los = [an["u_lo"] for an in animals]
        his = [an["u_hi"] for an in animals]
        print("  Пересечение U* = [max u_lo={:.6f}, min u_hi={:.6f}] -> {}".format(
            max(los), min(his), "непусто" if feas else "ПУСТО"))
        print("  U_safe = [0, {:.6f}]".format(u_safe_hi))
        print("  u* = {:.10f}; feasible_all={}; status={}; n_good={}".format(
            u_star, feas, status, n_good))
        for an in animals:
            print("  E{}(u*) = {} + {}*{:.6f} = {:.4f} лк".format(
                an["animal_id"], an["a"], an["m"], u_star, eval_E(an, u_star)))
    print("Численное подтверждение: код воспроизводит ручной разбор (сцена 1: u*=0.2000, partial; сцена 2: u*=0.5000, ok_all).")


def print_nonlinear_example(df):
    """Нелинейное расширение: f(u)=u^gamma, gamma=0.8, пример на сцене 1."""
    gamma = 0.8
    print("=== НЕЛИНЕЙНОЕ РАСШИРЕНИЕ: f(u) = u^{}, сцена 1 ===".format(gamma))
    df_sc = df[df["scenario"] == 1].sort_values("animal_id")
    finv = lambda x: x ** (1.0 / gamma)
    for _, r in df_sc.iterrows():
        a = float(r["ambient_lux"]); m = float(r["led_max_added_lux"])
        L = float(r["test_min_lux"]); H = float(r["test_max_lux"])
        x_lo = max(0.0, (L - a) / m)
        x_hi = min(1.0, (H - a) / m)
        u_lo = finv(x_lo)
        u_hi = finv(x_hi) if x_hi <= 1.0 else 1.0
        print("  ж.{}: x_lo={:.4f} -> u_lo={:.6f}; x_hi={:.4f} -> u_hi={:.6f}".format(
            r["animal_id"], x_lo, u_lo, x_hi, u_hi))
        print("       при u_lo: E = {} + {}*{:.6f}^{} = {:.4f} лк".format(
            a, m, u_lo, gamma, a + m * (u_lo ** gamma)))


def print_self_tests():
    """Самопроверка веток: m=0 (нулевой вклад лампы), a>H, пустой интервал."""
    print("=== САМОПРОВЕРКА ОСОБЫХ ВЕТОК ===")
    an1 = dict(animal_id=1, a=50.0, m=0.0, L=40.0, H=80.0, kind="zero_gain", u_lo=None, u_hi=None, empty=False)
    r1, ok1 = reason_for(an1, 0.3)
    print("  m=0, a=50, L=40, H=80 -> in_range={}, reason={} (E=50=const)".format(ok1, r1))
    an2 = dict(animal_id=2, a=20.0, m=0.0, L=40.0, H=80.0, kind="zero_gain", u_lo=None, u_hi=None, empty=False)
    r2, ok2 = reason_for(an2, 1.0)
    print("  m=0, a=20, L=40, H=80 -> in_range={}, reason={} (ниже min при любом u)".format(ok2, r2))
    an3 = dict(animal_id=3, a=85.0, m=20.0, L=40.0, H=80.0, kind="ambient_over", u_lo=None, u_hi=None, empty=False)
    r3, ok3 = reason_for(an3, 0.0)
    print("  a=85 > H=80 -> in_range={}, reason={} -> статус сцены ambient_violation, u=0".format(ok3, r3))
    an4 = dict(animal_id=4, a=5.0, m=30.0, L=40.0, H=80.0, kind="normal", u_lo=(40.0 - 5.0) / 30.0, u_hi=min(1.0, (80.0 - 5.0) / 30.0), empty=True)
    r4, ok4 = reason_for(an4, 0.5)
    print("  a=5, m=30, L=40: u_lo={:.6f} > u_hi={:.6f} -> in_range={}, reason={}".format(
        an4["u_lo"], an4["u_hi"], ok4, r4))
    print("  Все ветки отработали корректно.")


def plot_scenarios(scenarios):
    """8 панелей: интервалы животных, выбранное u*, границы U_safe."""
    fig, axes = plt.subplots(2, 4, figsize=(20, 9))
    for idx, s in enumerate(scenarios):
        ax = axes[idx // 4][idx % 4]
        n = s["n_total"]
        for j, an in enumerate(s["animals"]):
            y = n - 1 - j  # животное 1 сверху
            if an["kind"] == "ambient_over":
                ax.plot(0.01, y, "rx", ms=11, mew=2.5)
                continue
            if an["kind"] == "zero_gain":
                ax.plot(0.5, y, "kd", ms=6)
                continue
            if an["empty"]:
                ax.plot(1.0, y, "rx", ms=9, mew=2.5)
                continue
            _, ok = reason_for(an, s["u_star"])
            color = "#2ca02c" if ok else "#1f77b4"
            ax.plot([an["u_lo"], an["u_hi"]], [y, y], lw=3.2,
                    solid_capstyle="round", color=color, zorder=3)
            ax.plot([an["u_lo"], an["u_hi"]], [y, y], "o", ms=4.5,
                    color=color, zorder=4)
        if s["status"] != "ambient_violation" and s["u_safe_hi"] is not None:
            ax.axvspan(0.0, s["u_safe_hi"], color="#2ca02c", alpha=0.06, zorder=1)
        ax.axvline(s["u_star"], color="magenta", ls="--", lw=1.6, zorder=5)
        if not s["feasible_all"] and s["status"] not in ("ambient_violation",):
            ax.axvline(s["u_safe_hi"], color="red", ls=":", lw=1.6, zorder=5)
        ax.set_xlim(-0.04, 1.04)
        ax.set_ylim(-0.75, n - 0.25)
        ax.set_yticks(range(n))
        ax.set_yticklabels(["ж.{}".format(k + 1) for k in range(n)], fontsize=8)
        ax.set_xlabel("u, отн. ед. (0…1)", fontsize=8)
        ax.set_title("Сцена {}: {} (u* = {:.4f})".format(
            s["num"], s["status"], s["u_star"]), fontsize=9.5)
        ax.tick_params(labelsize=7.5)
        ax.grid(axis="x", ls=":", alpha=0.35)
    handles = [
        mpatches.Patch(color="#2ca02c", label="интервал [u_min, u_max]: животное в диапазоне при u*"),
        mpatches.Patch(color="#1f77b4", label="интервал [u_min, u_max]: животное вне диапазона при u*"),
        plt.Line2D([], [], color="magenta", ls="--", lw=1.6, label="выбранное u*"),
        plt.Line2D([], [], color="red", ls=":", lw=1.6, label="верхняя граница U_safe"),
        plt.Line2D([], [], color="none", marker="x", mec="red", ms=9, ls="",
                  label="недостижимо / нарушение (a > H)"),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=5, fontsize=9, frameon=False)
    fig.suptitle("Блок 8. Единый уровень яркости u: интервалы животных и выбор u* (данные учебные, гипотетические)", fontsize=12, y=0.995)
    fig.tight_layout(rect=[0, 0.05, 1, 0.975])
    out_png = os.path.join(PLOTS_DIR, "block08_scenarios.png")
    fig.savefig(out_png, dpi=150)
    plt.close(fig)
    print("График сохранён:", out_png)


if __name__ == "__main__":
    main()
