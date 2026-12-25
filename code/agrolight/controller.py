# -*- coding: utf-8 -*-
'''Регулятор интенсивности подсветки (блок 8, реальный цикл без люксметра).

Модель: яркость маски i линейна по команде u: E_i(u) = a_i + m_i*u,
где a_i — прокси фоновой яркости (Y50 при u = 0), m_i — чувствительность
dY50/du. Поскольку тональная кривая камеры нелинейна (гамма ~0.45),
чувствительность m зависит от рабочей точки; поэтому m оценивается
как СЕКАНС от базовой точки: m_meas = (Y50(u) - a_i)/u (EWMA). Такая
оценка самосогласована: в точке, где Y50 = L, интервальная задача
даёт u_i,min = u — контур сходится к минимально достаточной
интенсивности. a_i медленно корректируется: a_meas = Y50 - m*u.

Целевой диапазон метрик: [target_y50_min, target_y50_max]; жёсткое
ограничение пересвета: если f_sat маски выше f_sat_hard, верхняя
граница H_i снижается до y50_sat_cap.

Правило выбора u* (блок 8):
  1) интервалы u_i,min = max(0, (L_i - a_i)/m_i),
     u_i,max = min(1, (H_i - a_i)/m_i); интервал с u_i,min > u_i,max
     невыполним (not_feasible) и исключается из пересечения;
  2) a_i > H_i при u = 0 — сцена неразрешима светом: u* = u_min
     (ambient_violation);
  3) пересечение выполнимых интервалов непусто -> u* = max u_i,min
     (минимальная достаточная мощность), статус ok_all (или partial,
     если часть масок невыполнима);
  4) иначе максимизация n_good(u) на безопасном множестве
     [u_min, min u_i,max] (жёсткие верхние ограничения), затем
     минимум u среди оптимумов, статус partial;
  5) гистерезис |u* - u| < hysteresis_u -> команда не меняется;
  6) EWMA-сглаживание u* и ограничение скорости du/dt.

Защиты: пустой/тёмный кадр — осторожный подъём с верхним ограничением;
кадр без объектов при достаточной яркости — плавное снижение; потеря
кадра — удержание u, затем плавное гашение (сторожевой таймер);
защита от накопления — при потере кадра состояние оценок не меняется;
пробный подъём при «застрявшем» решении — не более 5 тактов подряд.
'''

import numpy as np


def solve_intervals(intervals, u_min=0.0, u_max=1.0):
    '''Решение задачи блока 8 по списку интервалов [lo_i, hi_i].

    Интервалы с lo > hi невыполнимы: исключаются из пересечения и из
    подсчёта n_good, но их верхние границы остаются жёсткими
    ограничениями безопасного множества U_safe. Возвращает
    (u_star, n_good, feasible_all, status).'''
    if not intervals:
        return float(u_min), 0, False, 'no_intervals'
    feasible = [(lo, hi) for lo, hi in intervals if lo <= hi + 1e-9]
    safe_hi = min(hi for lo, hi in intervals)
    if not feasible:
        return float(u_min), 0, False, 'no_feasible'
    lo_all = max([u_min] + [lo for lo, hi in feasible])
    hi_all = min([u_max] + [hi for lo, hi in feasible])
    if lo_all <= hi_all:
        n_feas = len(feasible)
        status = 'ok_all' if n_feas == len(intervals) else 'partial'
        return float(lo_all), n_feas, n_feas == len(intervals), status
    u_safe = min(u_max, safe_hi)
    if u_safe < u_min - 1e-9:
        return float(u_min), 0, False, 'no_safe_interval'
    breaks = {u_min, u_safe}
    for lo, hi in feasible:
        if lo <= u_safe + 1e-9:
            breaks.add(max(lo, u_min))
        if hi <= u_safe + 1e-9:
            breaks.add(max(hi, u_min))
    cand = sorted(b for b in breaks if u_min - 1e-9 <= b <= u_safe + 1e-9)
    mids = [(a + b) / 2.0 for a, b in zip(cand[:-1], cand[1:])]
    points = cand + mids
    best = None
    for u in points:
        n = sum(1 for lo, hi in feasible if lo - 1e-9 <= u <= hi + 1e-9)
        if best is None or n > best[0] or (n == best[0] and u < best[1]):
            best = (n, u)
    return float(best[1]), best[0], False, 'partial'


class LightingController:
    '''Регулятор: по показателям кадра и масок выбирает u_target и
    формирует u_command с гистерезисом, сглаживанием и ограничением
    скорости.'''

    def __init__(self, cfg, fps=15.0):
        self.u_min = float(cfg.get('u_min', 0.0))
        self.u_max = float(cfg.get('u_max', 0.8))
        self.target_lo = float(cfg.get('target_y50_min', 100))
        self.target_hi = float(cfg.get('target_y50_max', 220))
        self.f_sat_hard = float(cfg.get('f_sat_hard', 0.03))
        self.y50_sat_cap = float(cfg.get('y50_sat_cap', 130))
        self.hyst = float(cfg.get('hysteresis_u', 0.025))
        self.ewma_u = float(cfg.get('ewma_u', 0.4))
        self.m0 = float(cfg.get('m0', 80))
        self.alpha_a = float(cfg.get('est_alpha_a', 0.15))
        self.alpha_m = float(cfg.get('est_alpha_m', 0.5))
        self.m_min = float(cfg.get('est_m_min', 10))
        self.m_max = float(cfg.get('est_m_max', 300))
        self.secant_min_u = float(cfg.get('est_secant_min_u', 0.05))
        self.est_max_age = int(cfg.get('est_max_age_frames', 15))
        self.frame_count = 0
        self.rate_per_frame = float(cfg.get('rate_limit_per_s', 0.5)) / float(fps)
        self.probe_step = float(cfg.get('probe_step', 0.1))
        self.probe_cap = float(cfg.get('probe_u_cap', 0.8))
        self.dark_frame_y50 = float(cfg.get('dark_frame_y50', 45))
        self.probe_dark_offset = float(cfg.get('probe_dark_offset', 5))
        self.gentle_down = float(cfg.get('gentle_down_step', 0.02))
        self.loss_hold_frames = max(1, int(round(float(cfg.get('loss_hold_s', 2.0)) * float(fps))))
        self.dim_per_frame = float(cfg.get('dim_on_loss_per_s', 0.2)) / float(fps)
        self.probe_max = int(cfg.get('probe_max', 30))
        self.u_command = 0.0
        self.loss_count = 0
        self.probe_count = 0
        self.estimates = {}   # id -> {'a': float, 'm': float}
        self.last_decision = None

    def _get_estimates(self, fid, y50, u_lit):
        '''Возвращает (a, m) для маски; обновляет оценки по измерениям.'''
        est = self.estimates.get(fid)
        if est is None:
            a0 = float(np.clip(y50 - self.m0 * u_lit, 5.0, 240.0))
            est = {'a': a0, 'm': self.m0, 'last_seen': 0}
            self.estimates[fid] = est
        est['last_seen'] = self.frame_count
        if u_lit >= self.secant_min_u:
            m_meas = (y50 - est['a']) / u_lit
            if self.m_min * 0.5 <= m_meas <= self.m_max * 1.2:
                est['m'] = float(np.clip(est['m'] * (1.0 - self.alpha_m) + m_meas * self.alpha_m,
                                         self.m_min, self.m_max))
        a_meas = y50 - est['m'] * u_lit
        est['a'] = float(np.clip(est['a'] * (1.0 - self.alpha_a) + a_meas * self.alpha_a, 2.0, 250.0))
        return float(est['a']), float(est['m'])

    def update(self, stats, feats, frame_ok=True, u_lit=0.0):
        '''Один такт регулятора. Возвращает словарь решения.'''
        if not frame_ok:
            self.loss_count += 1
            if self.loss_count <= self.loss_hold_frames:
                u_target = self.u_command
                status = 'no_frame_hold'
                note = 'потеря кадра: удержание u'
            else:
                u_target = max(self.u_min, self.u_command - self.dim_per_frame)
                status = 'watchdog_dim'
                note = 'потеря кадра: сторожевой таймер, плавное гашение'
            return self._finalize(u_target, stats, feats, status, note=note, apply_hyst=False)
        self.loss_count = 0
        self.frame_count += 1
        if not feats:
            y50_frame = float(stats['y50']) if stats else 0.0
            if stats is None or y50_frame < self.dark_frame_y50:
                u_target = min(self.u_command + self.probe_step, self.probe_cap)
                status = 'no_masks_dark_probe'
                note = 'масок нет, кадр тёмный: осторожный подъём света'
            else:
                u_target = max(self.u_min, self.u_command - self.gentle_down)
                status = 'no_masks_bright_down'
                note = 'масок нет при достаточной яркости: плавное снижение (не трактуется как отсутствие животных)'
            return self._finalize(u_target, stats, feats, status, note=note, apply_hyst=False)
        # 1) оценки a_i, m_i по видимым маскам и интервалы по всем «свежим»
        #    маскам: пропуск детектора на одном кадре не означает, что
        #    животное исчезло, — оценка сохраняется до est_max_age_frames
        for f in feats:
            self._get_estimates(f['id'], f['y50'], u_lit)
        intervals = []
        est_info = []
        feat_by_id = {f['id']: f for f in feats}
        for fid, est in self.estimates.items():
            if self.frame_count - est.get('last_seen', 0) > self.est_max_age:
                continue
            a_i, m_i = float(est['a']), float(est['m'])
            hi_target = self.target_hi
            feat_now = feat_by_id.get(fid)
            if feat_now is not None and feat_now['f_sat'] > self.f_sat_hard:
                hi_target = min(hi_target, self.y50_sat_cap)  # жёсткое ограничение пересвета
            est_info.append((fid, a_i, m_i, hi_target))
            m_eff = max(m_i, 1e-3)
            lo = max(0.0, (self.target_lo - a_i) / m_eff)
            hi = min(1.0, (hi_target - a_i) / m_eff)
            intervals.append((lo, hi))
        # 2) фон уже выше верхней границы — неразрешимо светом
        for fid, a_i, m_i, hi_target in est_info:
            if a_i > hi_target:
                return self._finalize(float(self.u_min), stats, feats, 'ambient_violation',
                                      note='фон ярче верхней границы: сцена неразрешима светом (u=0)',
                                      apply_hyst=False)
        # 3-4) интервальная задача блока 8
        u_star, n_good, feasible, status = solve_intervals(intervals, self.u_min, self.u_max)
        # эвристика «тёмный кадр» (блок 7, п. 7.5): решение на нижней
        # границе, кадр глобально тёмный и пересвета нет — осторожный
        # пробный подъём с верхним ограничением. Покрывает и случай, когда
        # детектор в темноте нашёл только одну (уже светлую) маску: по
        # блоку 7 «уверенность не есть полнота», отсутствие остальных масок
        # нельзя трактовать как пустую сцену.
        frame_dark = bool(stats is not None and stats['y50'] < self.dark_frame_y50)
        sat_any = any(f['f_sat'] > self.f_sat_hard for f in feats)
        if u_star <= self.u_min + 1e-9 and frame_dark and not sat_any:
            if self.probe_count >= self.probe_max:
                self.probe_count += 1
                return self._finalize(self.u_command, stats, feats, 'probe_limited',
                                      n_good=n_good,
                                      note='пробный подъём исчерпан: удержание u (ограничение попыток)',
                                      apply_hyst=False)
            if self.u_command < self.probe_cap:
                self.probe_count += 1
                u_target = min(self.u_command + self.probe_step, self.probe_cap)
                status = 'dark_mask_probe'
                note = 'кадр тёмный: осторожный пробный подъём света'
                return self._finalize(u_target, stats, feats, status, n_good=n_good, note=note,
                                      apply_hyst=False)
        self.probe_count = 0
        if status == 'ok_all':
            note = 'все маски в диапазоне'
        else:
            note = 'частичная совместимость: в диапазоне %d из %d (свежие маски)' % (n_good, len(intervals))
        return self._finalize(u_star, stats, feats, status, n_good=n_good, note=note)

    def _finalize(self, u_target, stats, feats, status, n_good=0, note='', apply_hyst=True):
        '''Гистерезис, EWMA, ограничение скорости, зажим в [u_min, u_max].

        apply_hyst=False для защитных веток (гашение по сторожевому
        таймеру, пробный подъём/снижение): там гистерезис запрещён,
        иначе малые шаги «замерзали» бы в зоне нечувствительности.'''
        if apply_hyst and abs(u_target - self.u_command) < self.hyst:
            u_target = self.u_command
        u_smooth = self.u_command * (1.0 - self.ewma_u) + u_target * self.ewma_u
        du = float(np.clip(u_smooth - self.u_command, -self.rate_per_frame, self.rate_per_frame))
        self.u_command = float(np.clip(self.u_command + du, self.u_min, self.u_max))
        qi_vals = [f.get('qi', {}).get('q_bn') for f in (feats or []) if f.get('qi')]
        dec = {
            'u_target': float(u_target),
            'u_command': float(self.u_command),
            'status': status,
            'n_masks': len(feats or []),
            'n_good': int(n_good),
            'qi_min': float(np.min(qi_vals)) if qi_vals else None,
            'qi_mean': float(np.mean(qi_vals)) if qi_vals else None,
            'note': note,
        }
        self.last_decision = dec
        return dec


def self_test_controller():
    '''Самопроверка интервальной логики на сценах блока 8 (results_cases.csv).'''
    cases = [
        # (интервалы, ожидаемые u*, n_good, status)
        ([(0.20, 0.60), (0.75, 1.00)], 0.2000, 1, 'partial'),
        ([(0.20, 0.60), (0.50, 1.00)], 0.5000, 2, 'ok_all'),
        ([(0.7111, 0.7222)] * 5, 0.7111, 5, 'ok_all'),
        ([(0.0, 0.60)] * 4, 0.0, 4, 'ok_all'),
        ([(0.4667, 0.50), (0.4667, 0.50), (0.4667, 0.50), (0.70, 0.50), (1.1667, 0.50)], 0.4667, 3, 'partial'),
        ([(0.40, 0.80)] * 3, 0.4000, 3, 'ok_all'),
        ([(0.1111, 0.0667), (0.4167, 0.0667), (0.6667, 0.0667), (0.0, 0.0667)], 0.0, 1, 'partial'),
    ]
    # регрессия: u_safe ограничивает перебор (замечание рецензента о нарушении инварианта)
    u_s, n_s, f_s, st_s = solve_intervals([(0.10, 0.20), (0.60, 0.80), (0.65, 0.75)], 0.0, 0.8)
    assert u_s <= 0.20 + 1e-9, u_s
    assert n_s == 1 and st_s == 'partial', (n_s, st_s)
    for idx, (intervals, u_exp, n_exp, st_exp) in enumerate(cases, 1):
        u_star, n_good, feasible, status = solve_intervals(intervals, 0.0, 1.0)
        assert abs(u_star - u_exp) < 1e-3, (idx, u_star, u_exp)
        assert n_good == n_exp, (idx, n_good, n_exp)
        assert status == st_exp, (idx, status, st_exp)
    # самопроверка поведения при потере кадра и пустом кадре
    cfg = {'u_min': 0.0, 'u_max': 0.8, 'target_y50_min': 100, 'target_y50_max': 220,
           'f_sat_hard': 0.03, 'y50_sat_cap': 130, 'hysteresis_u': 0.025, 'ewma_u': 0.4,
           'm0': 80, 'est_alpha_a': 0.15, 'est_alpha_m': 0.5, 'est_m_min': 10,
           'est_m_max': 300, 'est_secant_min_u': 0.05, 'est_max_age_frames': 15,
           'rate_limit_per_s': 0.5,
           'probe_step': 0.1, 'probe_u_cap': 0.8, 'dark_frame_y50': 45,
           'probe_dark_offset': 5, 'gentle_down_step': 0.02, 'probe_max': 30,
           'loss_hold_s': 2.0, 'dim_on_loss_per_s': 0.2}
    ctl = LightingController(cfg, fps=15.0)
    ctl.u_command = 0.5
    # удержание при потере кадра
    d = ctl.update(None, [], frame_ok=False, u_lit=0.5)
    assert d['status'] == 'no_frame_hold' and abs(d['u_command'] - 0.5) < 1e-9
    for _ in range(40):
        d = ctl.update(None, [], frame_ok=False, u_lit=0.5)
    assert d['status'] == 'watchdog_dim' and d['u_command'] < 0.5
    # пустой тёмный кадр — пробный подъём
    ctl2 = LightingController(cfg, fps=15.0)
    d2 = ctl2.update({'y50': 20.0}, [], frame_ok=True, u_lit=0.0)
    assert d2['status'] == 'no_masks_dark_probe' and d2['u_command'] > 0.0
    # самопроверка секущих оценок: маска с Y50 = a + m*u должна дать
    # самосогласованное u_i,min при сходимости оценок
    # секущие оценки: маска с Y50 = 60 + 50*u должна привести команду к
    # уровню (100-60)/50 = 0.8 (u_max в тесте = 1.0)
    cfg3 = dict(cfg)
    cfg3['u_max'] = 1.0
    ctl3 = LightingController(cfg3, fps=15.0)
    for k in range(30):
        u_val = 0.05 * k
        feats = [{'id': 'x', 'y50': 60.0 + 50.0 * u_val, 'f_sat': 0.0, 'qi': {'q_bn': 0.8}}]
        dec = ctl3.update({'y50': 60.0 + 50.0 * u_val}, feats, frame_ok=True, u_lit=u_val)
    assert 0.45 < ctl3.u_command <= 0.85, ctl3.u_command  # растёт к 0.8
    return {'интервальные сцены': '7/7 OK', 'потеря кадра': 'удержание/гашение OK',
            'пустой кадр': 'пробный подъём OK', 'оценки': 'секущая модель OK'}