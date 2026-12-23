# -*- coding: utf-8 -*-
"""Демо-стенд адаптивной подсветки (tkinter): время суток, автоматика,
люмены, ватты, повербанк, модели LED, движение свиней, ускорение времени.

Запуск: python gui.py | самопроверка: python gui.py --selftest
Бенчмарк: python gui.py --bench (300 тактов _advance без окна, мс/такт)

Тёмная тема, панель из LabelFrame, мини-график u(t), счётчик реального FPS,
пуск/пауза по пробелу, ползунок времени с защитой от «борьбы» с автосинком.
"""

import collections
import datetime
import os
import pathlib
import sys
import time

import numpy as np
import tkinter as tk
from tkinter import ttk

_HERE = pathlib.Path(__file__).resolve()
if str(_HERE.parents[1]) not in sys.path:
    sys.path.insert(0, str(_HERE.parents[1]))

from agrolight.config import load_config
from agrolight.simulator import PigScene
from agrolight.masks import SyntheticMaskSource
from agrolight.light import SimLight
from agrolight.main import Pipeline
from agrolight.daylight import daylight_lux, hhmm
from agrolight.led_models import (LED_MODELS, lamp_flux_lm, lamp_power_w,
                                  powerbank_hours)

SCENARIOS = {'Равномерный свет в корпусе': 'weak_uniform', 'Окно + тень (неравномерно)': 'nonuniform'}
SPEEDS = [('×1 — реальное время', 1.0), ('×2', 2.0), ('×5', 5.0), ('×10', 10.0),
          ('×30', 30.0), ('×60 — минута за секунду', 60.0),
          ('×300', 300.0), ('×600 — час за 6 секунд', 600.0)]
CYCLE_MS = 33           # период такта реального времени (~30 Гц)
FPS_SIM = 30.0          # частота тактов регулятора (рампа, контроллер)
MAX_SUBSTEPS = 24       # предел субшагов на такт (быстрое ускорение)
HISTORY_WINDOW_S = 60.0 # окно мини-графика u(t), секунд симуляции

BG = '#1e1e1e'
FG = '#e0e0e0'


class MemLogger:
    def __init__(self):
        self.rows = []

    def write_row(self, row):
        self.rows.append(row)
        if len(self.rows) > 500:   # журнал в памяти не растёт бесконечно
            self.rows = self.rows[-250:]

    def last_line(self):
        if not self.rows:
            return 'журнал пуст'
        r = self.rows[-1]
        return ('%s | u=%s (команда %s) | Y50=%s | f_sat=%s | масок=%s | %s'
                % (r.get('timestamp_iso', ''), r.get('u_actual'), r.get('u_command'),
                   r.get('y50_frame'), r.get('f_sat_frame'), r.get('n_masks'), r.get('status')))


class SceneMaskSource(SyntheticMaskSource):
    def __init__(self, rng, scene):
        super().__init__(rng)
        self.scene = scene
        self.u_lit = 0.0

    def detect(self, frame, frame_id='', **kw):
        e_means = self.scene.illuminance_in_masks(self.u_lit)
        return super().detect(frame, gt_masks=self.scene.gt_masks, e_means=e_means,
                              u=self.u_lit, fence_positions=None, frame_id=frame_id)


def np_to_photo(arr):
    h, w = arr.shape[:2]
    ppm = b'P6 %d %d 255 ' % (w, h) + arr.tobytes()
    return tk.PhotoImage(width=w, height=h, data=ppm, format='PPM')


def config_path():
    if getattr(sys, 'frozen', False):
        p = os.path.join(getattr(sys, '_MEIPASS', os.getcwd()), 'config.yaml')
        return p if os.path.exists(p) else None
    return str(_HERE.parent / 'config.yaml')


def _style_dark(root):
    '''Тёмная тема ttk (clam) и цвета tk-виджетов.'''
    st = ttk.Style(root)
    try:
        st.theme_use('clam')
    except tk.TclError:
        pass
    root.configure(bg=BG)
    st.configure('.', background=BG, foreground=FG, fieldbackground='#2d2d2d',
                 troughcolor='#2d2d2d', bordercolor='#3a3a3a',
                 lightcolor='#3a3a3a', darkcolor='#3a3a3a', focuscolor='#0a84ff')
    st.configure('TFrame', background=BG)
    st.configure('TLabel', background=BG, foreground=FG)
    st.configure('TLabelframe', background=BG, bordercolor='#3a3a3a')
    st.configure('TLabelframe.Label', background=BG, foreground='#8ab4f8')
    st.configure('TButton', background='#333333', foreground=FG,
                 bordercolor='#3a3a3a')
    st.map('TButton', background=[('active', '#454545'), ('pressed', '#2a2a2a')])
    st.configure('Accent.TButton', background='#0a84ff', foreground='#ffffff',
                 bordercolor='#0a84ff')
    st.map('Accent.TButton', background=[('active', '#3794ff'),
                                         ('pressed', '#0858b5')])
    st.configure('TRadiobutton', background=BG, foreground=FG)
    st.map('TRadiobutton', background=[('active', BG)])
    st.configure('TEntry', fieldbackground='#2d2d2d', foreground=FG,
                 insertcolor=FG)
    st.configure('TMenubutton', background='#333333', foreground=FG,
                 arrowcolor=FG)
    st.map('TMenubutton', background=[('active', '#454545')])


def _tk_scale(parent, **kw):
    '''tk.Scale в тёмной теме.'''
    kw.setdefault('bg', BG)
    kw.setdefault('fg', FG)
    kw.setdefault('troughcolor', '#2d2d2d')
    kw.setdefault('highlightthickness', 0)
    kw.setdefault('activebackground', '#3a3a3a')
    kw.setdefault('sliderrelief', 'flat')
    kw.setdefault('sliderlength', 18)
    return tk.Scale(parent, **kw)


def _option(panel, var, choices, command):
    '''ttk.OptionMenu с тёмным выпадающим меню.'''
    om = ttk.OptionMenu(panel, var, var.get(), *choices, command=command)
    menu = om['menu']
    menu.configure(bg='#2d2d2d', fg=FG, activebackground='#0a84ff',
                   activeforeground='#ffffff', bd=0)
    return om


class App:
    def __init__(self, root, seed=20261223):
        self.root = root
        self._dragging_time = False
        self._programmatic_set = True   # гасим обработчики на время сборки UI
        self.rng = np.random.default_rng(seed)
        self.cfg = load_config(config_path())
        self.cfg['source']['fps'] = FPS_SIM   # контур управления на 30 Гц
        self.fps = FPS_SIM
        self.logger = MemLogger()
        self.driver = SimLight(self.cfg)
        self.fid = 0
        self.cycle_job = None
        self.energy_wh = 0.0
        self.speed = 1.0
        self.sim_hours = 20.0      # текущее время симуляции (часы, дробно)
        self.sim_day = 1
        self.real_start = None
        self.real_elapsed = 0.0
        self.scene = None
        self.pipeline = None
        self.model = LED_MODELS[0]
        self._display_frame = None
        self._history = collections.deque(maxlen=2000)  # (t_сим, u, день/250)
        self._tick_dur = collections.deque(maxlen=30)  # длительности тактов
        self._next_tick = 0.0
        root.title('АгроМонитор — адаптивная подсветка: время суток, люмены, энергия')
        self._build_ui()
        self._programmatic_set = False
        self.reset_scene()
        root.bind_all('<space>', self._on_space)

    # ------------------------------------------------------------ построение

    def _build_ui(self):
        top = ttk.Frame(self.root, padding=(8, 8))
        top.pack(fill='both', expand=True)
        self.canvas = tk.Canvas(top, width=640, height=480, bg='#202020',
                                highlightthickness=0)
        self.canvas.pack(side='left', padx=(0, 8))
        panel = ttk.Frame(top)
        panel.pack(side='left', fill='both', expand=True)

        # ---- «Освещение и сцена»
        f_scene = ttk.LabelFrame(panel, text='Освещение и сцена', padding=6)
        f_scene.pack(fill='x', pady=(0, 6))
        ttk.Label(f_scene, text='Сцена').pack(anchor='w')
        self.scen_var = tk.StringVar(value='Равномерный свет в корпусе')
        _option(f_scene, self.scen_var, list(SCENARIOS.keys()),
                lambda _e: self.reset_scene()).pack(fill='x', pady=(2, 6))

        row_t = ttk.Frame(f_scene)
        row_t.pack(fill='x')
        ttk.Label(row_t, text='Время суток:').pack(side='left')
        self.time_info_var = tk.StringVar(value='—')
        ttk.Label(row_t, textvariable=self.time_info_var,
                  foreground='#8ab4f8').pack(side='left', padx=4)
        self.time_scale = _tk_scale(f_scene, from_=0, to=24, resolution=0.5,
                                    orient='horizontal',
                                    command=lambda _v: self._apply_daylight())
        self.time_scale.set(20.0)
        self.time_scale.pack(fill='x', pady=(2, 6))
        self.time_scale.bind('<ButtonPress-1>', self._on_time_press)
        self.time_scale.bind('<ButtonRelease-1>', self._on_time_release)

        ttk.Label(f_scene, text='Облачность (%)').pack(anchor='w')
        self.cloud_scale = _tk_scale(f_scene, from_=30, to=100, resolution=5,
                                     orient='horizontal',
                                     command=lambda _v: self._apply_daylight())
        self.cloud_scale.set(60)
        self.cloud_scale.pack(fill='x')

        # ---- «Светильник»
        f_light = ttk.LabelFrame(panel, text='Светильник', padding=6)
        f_light.pack(fill='x', pady=(0, 6))
        ttk.Label(f_light, text='Модель LED').pack(anchor='w')
        self.model_var = tk.StringVar(value=LED_MODELS[0]['name'])
        names = [m['name'] for m in LED_MODELS]
        _option(f_light, self.model_var, names,
                lambda _e: self._apply_model()).pack(fill='x', pady=(2, 6))

        ttk.Label(f_light, text='Режим').pack(anchor='w')
        row_m = ttk.Frame(f_light)
        row_m.pack(fill='x', pady=(2, 6))
        self.mode_var = tk.StringVar(value='auto')
        ttk.Radiobutton(row_m, text='Автоматический', variable=self.mode_var,
                        value='auto', command=self.reset_scene).pack(side='left')
        ttk.Radiobutton(row_m, text='Ручной', variable=self.mode_var,
                        value='manual', command=self.reset_scene).pack(side='left', padx=10)

        ttk.Label(f_light, text='Интенсивность (ручной режим)').pack(anchor='w')
        self.u_scale = _tk_scale(f_light, from_=0, to=1, resolution=0.01,
                                 orient='horizontal',
                                 command=lambda _v: self._sync_manual())
        self.u_scale.set(0.5)
        self.u_scale.pack(fill='x', pady=(2, 6))

        row_lim = ttk.Frame(f_light)
        row_lim.pack(fill='x')
        ttk.Label(row_lim, text='Пределы авто u_min / u_max:').pack(side='left')
        self.u_min_var = tk.StringVar(value='0')
        self.u_max_var = tk.StringVar(value='0.8')
        ttk.Entry(row_lim, textvariable=self.u_min_var, width=5).pack(
            side='left', padx=(8, 4))
        ttk.Entry(row_lim, textvariable=self.u_max_var, width=5).pack(side='left')

        # ---- «Управление»
        f_ctl = ttk.LabelFrame(panel, text='Управление', padding=6)
        f_ctl.pack(fill='x', pady=(0, 6))
        row_b = ttk.Frame(f_ctl)
        row_b.pack(fill='x')
        ttk.Button(row_b, text='Шаг', command=self.step_once).pack(side='left')
        self.cycle_btn = ttk.Button(row_b, text='Цикл (пуск)',
                                    style='Accent.TButton',
                                    command=self.toggle_cycle)
        self.cycle_btn.pack(side='left', padx=6)
        ttk.Button(row_b, text='Плавно погасить', command=self.fade_off).pack(side='left')
        ttk.Button(row_b, text='Сброс', command=self.reset_scene).pack(side='left', padx=6)
        self.clock_var = tk.StringVar(
            value='Симуляция: — | Реальное время: 00:00 | FPS: —')
        ttk.Label(f_ctl, textvariable=self.clock_var, foreground='#8ab4f8').pack(
            anchor='w', pady=(6, 0))

        # ---- «Показатели»
        f_metrics = ttk.LabelFrame(panel, text='Показатели', padding=6)
        f_metrics.pack(fill='x', pady=(0, 6))
        self.graph = tk.Canvas(f_metrics, width=260, height=70, bg='#161616',
                               highlightthickness=1,
                               highlightbackground='#3a3a3a')
        self.graph.pack(anchor='w', pady=(0, 4))
        self.metrics = tk.StringVar(value='—')
        ttk.Label(f_metrics, textvariable=self.metrics, justify='left').pack(anchor='w')

        # ---- «Журнал»
        f_log = ttk.LabelFrame(panel, text='Журнал', padding=6)
        f_log.pack(fill='both', expand=True)
        self.log_text = tk.Text(f_log, height=8, width=56, font=('Courier New', 9),
                                bg='#252526', fg=FG, insertbackground=FG,
                                relief='flat', highlightthickness=1,
                                highlightbackground='#3a3a3a', wrap='word',
                                state='disabled')
        self.log_text.pack(fill='both', expand=True)

        self.status = ttk.Label(panel, text='Готово (пробел — пуск/пауза)',
                                foreground='#7f7f7f')
        self.status.pack(anchor='w', pady=(4, 0))

    # ------------------------------------------------------- обработчики

    def _apply_speed(self):
        self.speed = next(s[1] for s in SPEEDS if s[0] == self.speed_var.get())
        self.status.config(text='Скорость времени: ×%g' % self.speed)

    def _apply_daylight(self):
        if self.scene is None or self._programmatic_set:
            return
        hour = (float(self.time_scale.get()) if self._dragging_time
                else self.sim_hours % 24.0)
        cloud = float(self.cloud_scale.get()) / 100.0
        self.scene.set_daylight(daylight_lux(hour) * cloud)

    def _on_time_press(self, _event=None):
        self._dragging_time = True

    def _on_time_release(self, _event=None):
        self._dragging_time = False
        self.sim_hours = float(self.time_scale.get())
        self._apply_daylight()

    def _apply_model(self):
        self.model = next(m for m in LED_MODELS if m['name'] == self.model_var.get())
        if self.scene is not None:
            self.scene.set_flux(self.model['max_lm'])
        self.status.config(text='Модель: %s (до %d лм, %s Вт)' % (
            self.model['name'], self.model['max_lm'], self.model['max_w']))

    def reset_scene(self):
        try:
            self.cfg['control']['auto']['u_min'] = float(self.u_min_var.get())
            self.cfg['control']['auto']['u_max'] = float(self.u_max_var.get())
        except (ValueError, TypeError):
            pass
        self.scene = PigScene(scenario=SCENARIOS[self.scen_var.get()], seed=20261223)
        self.sim_hours = float(self.time_scale.get())
        self.sim_day = 1
        self._apply_model()
        self._apply_daylight()
        self.mask_source = SceneMaskSource(self.rng, self.scene)
        mode = 'auto' if self.mode_var.get() == 'auto' else 'manual'
        self.pipeline = Pipeline(self.cfg, mode, float(self.u_scale.get()),
                                 self.logger, self.driver, mask_source=self.mask_source)
        self.fid = 0
        self.energy_wh = 0.0
        self.real_start = time.monotonic()
        self.real_elapsed = 0.0
        self._display_frame = None
        self._history.clear()
        self._tick_dur.clear()
        self.log_text.configure(state='normal')
        self.log_text.delete('1.0', 'end')
        self.log_text.configure(state='disabled')
        self._render_frame()
        self._draw_graph()
        self._update_clock()
        self.status.config(text='Сцена сброшена')

    def _sync_manual(self):
        if self.pipeline and self.pipeline.mode == 'manual':
            self.pipeline.manual_u = float(self.u_scale.get())

    # ------------------------------------------------------- шаг симуляции

    def _advance(self, dt_sim):
        """Продвинуть симуляцию на dt_sim секунд: время суток, движение,
        субшаги регулятора (рампа видна плавно при малой скорости)."""
        self.sim_hours += dt_sim / 3600.0
        if self.sim_hours >= 24.0:
            self.sim_hours -= 24.0
            self.sim_day += 1
        hour = self.sim_hours % 24.0
        cloud = float(self.cloud_scale.get()) / 100.0
        if not self._dragging_time:
            self.scene.set_daylight(daylight_lux(hour) * cloud)
        self.scene.step_motion(dt_sim)
        self._sync_time_slider()

        n = int(np.clip(round(dt_sim * FPS_SIM), 1, MAX_SUBSTEPS))
        rec = None
        frame = None
        for i in range(n):
            u_now = self.pipeline.ramper.current()
            self.mask_source.u_lit = u_now
            if i == 0 or n <= 8:
                frame = self.scene.render(u_now)
            self.fid += 1
            ts = datetime.datetime.now().isoformat(timespec='milliseconds')
            rec = self.pipeline.step(frame, ts, 'frame_%03d' % self.fid, u_lit=u_now)
        u_act = rec['u_actual']
        self.energy_wh += lamp_power_w(self.model, u_act) * dt_sim / 3600.0
        self.real_elapsed = time.monotonic() - self.real_start
        if frame is not None:
            self._display_frame = frame   # кадр для экрана — он же кадр анализа
        self._history.append((self.sim_hours * 3600.0, u_act,
                              daylight_lux(hour) * cloud / 250.0))
        return rec, u_act

    def _sync_time_slider(self):
        if self._dragging_time:
            return   # не бороться с ручным перетаскиванием
        v = float(self.time_scale.get())
        if abs(v - (self.sim_hours % 24.0)) > 0.01:
            self._programmatic_set = True
            try:
                self.time_scale.set(round(self.sim_hours % 24.0, 2))
            finally:
                self._programmatic_set = False

    def step_once(self):
        t0 = time.monotonic()
        dt_sim = self.speed * CYCLE_MS / 1000.0
        rec, u_act = self._advance(dt_sim)
        self._render_frame()
        self._log_append(self.logger.last_line())
        self._update_clock()
        self._update_metrics(rec, u_act)
        self._draw_graph()
        self._tick_dur.append(time.monotonic() - t0)
        if len(self.pipeline.records) > 200:   # не копить историю кадров
            del self.pipeline.records[:-100]

    def toggle_cycle(self):
        if self.cycle_job:
            self.root.after_cancel(self.cycle_job)
            self.cycle_job = None
            self.cycle_btn.config(text='Цикл (пуск)')
            self.status.config(text='Цикл остановлен')
        else:
            self.cycle_btn.config(text='Цикл (стоп)')
            self.status.config(text='Цикл запущен (пробел — пауза)')
            self._next_tick = time.monotonic()
            self._cycle()

    def _cycle(self):
        self.step_once()
        # абсолютное планирование: такт к такту ~CYCLE_MS, без накопления дрейфа
        self._next_tick = max(self._next_tick + CYCLE_MS / 1000.0, time.monotonic())
        delay = max(1, int((self._next_tick - time.monotonic()) * 1000.0))
        self.cycle_job = self.root.after(delay, self._cycle)

    def _on_space(self, event=None):
        if event is not None and isinstance(event.widget, (tk.Entry, ttk.Entry)):
            return
        self.toggle_cycle()
        return 'break'

    def fade_off(self):
        self.pipeline.ramper.set_target(0.0)
        self.status.config(text='Плавное гашение запущено (квинтическая рампа)')

    # ----------------------------------------------------------- отображение

    def _render_frame(self):
        u_now = self.pipeline.ramper.current()
        frame = self._display_frame
        if frame is None:
            frame = self.scene.render(u_now)
        self.photo = np_to_photo(frame)
        self.canvas.delete('all')
        self.canvas.create_image(0, 0, anchor='nw', image=self.photo)
        for gt in self.scene.gt_masks:
            pts = [c for xy in gt['polygon'] for c in xy]
            self.canvas.create_line(pts, fill='#00ff88', dash=(4, 3), width=1)
        if self.pipeline.records:
            for m in self.pipeline.records[-1]['masks']:
                pts = [c for xy in m['polygon'] for c in xy]
                self.canvas.create_line(pts, fill='#ff5050', width=2)
        hour = self.sim_hours % 24.0
        cloud = float(self.cloud_scale.get()) / 100.0
        lum = lamp_flux_lm(self.model, u_now)
        watt = lamp_power_w(self.model, u_now)
        self.canvas.create_text(12, 12, anchor='nw', fill='#ffffff',
                                text='день %d, %s | облачность %d%% | день ≈ %.0f лк | u = %.3f | %d лм | %.1f Вт' % (
                                    self.sim_day, hhmm(hour), int(self.cloud_scale.get()),
                                    daylight_lux(hour) * cloud, u_now, int(lum), watt))
        self.canvas.create_text(12, 466, anchor='nw', fill='#ffffff',
                                text='зелёный — эталон, красный — обнаружения (синтетическая иллюстрация)')

    def _update_clock(self):
        mm = int(self.real_elapsed // 60)
        ss = int(self.real_elapsed % 60)
        fps = 0
        if self._tick_dur:
            avg = sum(self._tick_dur) / len(self._tick_dur)
            fps = int(round(1.0 / avg)) if avg > 0.001 else 0
        hour = self.sim_hours % 24.0
        lux = daylight_lux(hour) * float(self.cloud_scale.get()) / 100.0
        self.clock_var.set('Симуляция: день %d, %s (×%g) | Реальное: %02d:%02d | FPS: %d' % (
            self.sim_day, hhmm(hour), self.speed, mm, ss, fps))
        self.time_info_var.set('%s · %.0f лк' % (hhmm(hour), lux))

    def _update_metrics(self, rec, u_act):
        st = rec['stats']
        e_means = self.scene.illuminance_in_masks(u_act)
        e_vals = list(e_means.values())
        lum = lamp_flux_lm(self.model, u_act)
        watt = lamp_power_w(self.model, u_act)
        pb_h = powerbank_hours(self.model, u_act)
        cycles = pb_h * 3600.0 / 30.0 if pb_h != float('inf') else float('inf')
        self.metrics.set(
            'Естественный свет: %.0f лк | Подсветка: u = %.3f, %d лм, %.1f Вт\n'
            'Освещённость в масках: %.0f–%.0f лк | Y50 кадра: %s | f_sat: %.3f\n'
            'Масок: %d | Qi ср.: %s | Энергия сеанса: %.2f Вт·ч\n'
            'Повербанк 10 000 мА·ч: ≈ %.1f ч непрерывно (~%d циклов по 30 с)' % (
                self.scene.daylight_lux, u_act, int(lum), watt,
                min(e_vals), max(e_vals), st['y50'], st['f_sat'],
                len(rec['feats']),
                ('%.3f' % rec['qi_mean']) if rec.get('qi_mean') is not None else '—',
                self.energy_wh, pb_h, cycles))

    def _draw_graph(self):
        '''Мини-график: u(t) синяя линия, естественный свет/250 жёлтая,
        окно — последние 60 с симуляции.'''
        cv = self.graph
        cv.delete('all')
        w = 260
        h = 70
        now = self.sim_hours * 3600.0
        hist = self._history
        while hist and now - hist[0][0] > HISTORY_WINDOW_S:
            hist.popleft()
        cv.create_rectangle(4, 12, w - 2, h - 6, outline='#444444')
        for f in (0.25, 0.5, 0.75):
            y = h - 8 - f * (h - 22)
            cv.create_line(4, y, w - 2, y, fill='#2e2e2e')
        cv.create_line(4, h - 8, w - 2, h - 8, fill='#555555')
        pts = list(hist)
        if len(pts) >= 2:
            if len(pts) > 200:
                idx = np.linspace(0, len(pts) - 1, 200).astype(int)
                pts = [pts[i] for i in idx]
            t0 = max(now - HISTORY_WINDOW_S, pts[0][0])
            u_line = []
            d_line = []
            for t, uu, dd in pts:
                x = 4 + (t - t0) / HISTORY_WINDOW_S * (w - 6)
                u_line.append(x)
                u_line.append(h - 8 - max(0.0, min(1.0, uu)) * (h - 22))
                d_line.append(x)
                d_line.append(h - 8 - max(0.0, min(1.0, dd)) * (h - 22))
            cv.create_line(u_line, fill='#4da6ff', width=1)
            cv.create_line(d_line, fill='#ffd54d', width=1)
        cv.create_text(6, 2, anchor='nw', fill='#8a8a8a',
                       font=('TkDefaultFont', 8),
                       text='u(t) синяя · день/250 жёлтая · окно 60 с')

    def _log_append(self, line):
        t = self.log_text
        t.configure(state='normal')
        t.insert('end', line + '\n')
        n = int(t.index('end-1c').split('.')[0])
        if n > 200:
            t.delete('1.0', '%d.0' % (n - 150))
        t.see('end')
        t.configure(state='disabled')


def _headless_app(cfg, speed=1.0):
    '''App без окна: минимальный набор атрибутов для _advance
    (используется в --selftest и --bench).'''
    app = App.__new__(App)
    app.cfg = cfg
    app.fps = FPS_SIM
    app.rng = np.random.default_rng(20261223)
    app.logger = MemLogger()
    app.driver = SimLight(cfg)
    app.fid = 0
    app.energy_wh = 0.0
    app.speed = speed
    app.sim_hours = 20.0
    app.sim_day = 1
    app.real_start = time.monotonic()
    app.real_elapsed = 0.0
    app.model = LED_MODELS[0]
    app._dragging_time = False
    app._programmatic_set = False
    app._history = collections.deque()
    app._display_frame = None
    app.scene = PigScene(scenario='weak_uniform', seed=20261223)
    app.scene.set_daylight(daylight_lux(20.0) * 0.6)
    app.mask_source = SceneMaskSource(app.rng, app.scene)
    app.pipeline = Pipeline(cfg, 'auto', 0.5, app.logger, app.driver,
                            mask_source=app.mask_source)

    class FakeScale:
        def __init__(self, v=0.0):
            self.v = float(v)

        def get(self):
            return self.v

        def set(self, v):
            self.v = float(v)

    app.time_scale = FakeScale(20.0)
    app.cloud_scale = FakeScale(60.0)
    return app


def _selftest_slider_guards():
    '''Проверка гардов ползунка времени без окна: вызовы внутренних методов
    с флагами.'''

    class FakeScale:
        def __init__(self, v=0.0):
            self.v = float(v)
            self.sets = 0

        def get(self):
            return self.v

        def set(self, v):
            self.sets += 1
            self.v = float(v)

    class FakeScene:
        def __init__(self):
            self.calls = 0

        def set_daylight(self, lux):
            self.calls += 1
            self.lux = lux

    app = App.__new__(App)
    app.time_scale = FakeScale(20.0)
    app.cloud_scale = FakeScale(60.0)
    app.sim_hours = 5.0
    app.scene = FakeScene()
    app._dragging_time = True
    app._programmatic_set = False
    App._sync_time_slider(app)
    assert app.time_scale.sets == 0, 'автосинк сработал во время перетаскивания'
    app._dragging_time = False
    App._sync_time_slider(app)
    assert app.time_scale.sets == 1 and abs(app.time_scale.v - 5.0) < 0.01, app.time_scale.v
    # отпускание ползунка применяет выбранное время к симуляции
    app.time_scale = FakeScale(13.5)
    app._dragging_time = False
    app.scene.calls = 0
    App._on_time_press(app)
    assert app._dragging_time
    App._on_time_release(app)
    assert not app._dragging_time and abs(app.sim_hours - 13.5) < 1e-9, app.sim_hours
    # программная установка слайдера не дёргает _apply_daylight
    app.scene.calls = 0
    app._programmatic_set = True
    App._apply_daylight(app)
    assert app.scene.calls == 0, 'программная установка дёргает _apply_daylight'
    app._programmatic_set = False
    App._apply_daylight(app)
    assert app.scene.calls == 1
    print('слайдер: автосинк не борется с перетаскиванием; отпускание применяет время — OK')


def run_selftest():
    """Прогон без окна: адаптация к времени суток, движение, ускорение,
    гарды ползунка."""
    cfg = load_config(config_path())
    cfg['source']['fps'] = FPS_SIM
    ok = True
    for scen in ('weak_uniform', 'nonuniform'):
        scene = PigScene(scenario=scen, seed=20261223)
        ms = SceneMaskSource(np.random.default_rng(20261223), scene)
        logger = MemLogger()
        driver = SimLight(cfg)
        pipe = Pipeline(cfg, 'auto', 0.0, logger, driver, mask_source=ms)

        def run(hour, cloud, steps=40):
            scene.set_daylight(daylight_lux(hour) * cloud)
            us = []
            for k in range(steps):
                u_now = pipe.ramper.current()
                ms.u_lit = u_now
                frame = scene.render(u_now)
                rec = pipe.step(frame, '2026-12-24T00:00:00', 'st_%03d' % k, u_lit=u_now)
                us.append(rec['u_actual'])
            return float(np.mean(us[-10:]))

        u_night = run(1.0, 1.0)
        u_noon = run(13.0, 1.0)
        u_cloudy = run(13.0, 0.3)
        print('сцена %s: ночь u=%.3f | день u=%.3f | пасмурный день u=%.3f'
              % (scen, u_night, u_noon, u_cloudy))
        if not (u_night > u_noon):
            ok = False
        p0 = [(p['cx'], p['cy']) for p in scene.pigs]
        for _ in range(30):
            scene.step_motion(2.0)
        moved = sum(1 for (x0, y0), p in zip(p0, scene.pigs)
                    if abs(p['cx'] - x0) + abs(p['cy'] - y0) > 3.0)
        print('   движение: переместилось свиней %d/5' % moved)
        if moved != 5:
            ok = False
        m = LED_MODELS[0]
        print('   пример: %s -> при u=0.5: %d лм, %.1f Вт, повербанк ≈ %.1f ч'
              % (m['name'], int(lamp_flux_lm(m, 0.5)), lamp_power_w(m, 0.5),
                 powerbank_hours(m, 0.5)))
    # ускорение: час симуляции за 6 секунд реального времени при ×600
    ticks = 6.0 / (CYCLE_MS / 1000.0)
    hours_per_tick = 600.0 * CYCLE_MS / 1000.0 / 3600.0
    hours = ticks * hours_per_tick
    print('ускорение ×600: %.0f тактов за 6 с → %.3f ч симуляции' % (ticks, hours))
    if abs(hours - 1.0) > 0.05:
        ok = False
    # механика ускорения через реальный _advance
    app = _headless_app(cfg)
    h0 = app.sim_hours
    for _ in range(6):
        app._advance(600.0 * CYCLE_MS / 1000.0)
    dh = (app.sim_hours - h0) % 24.0
    print('   проверка _advance: 6 тактов ×600 → %.4f ч (ожидалось 0.0330)' % dh)
    if abs(dh - 0.033) > 1e-4:
        ok = False
    # гарды ползунка времени
    _selftest_slider_guards()
    print('GUI SELF-TEST OK' if ok else 'GUI SELF-TEST FAIL')
    return 0 if ok else 1


def run_bench():
    '''--bench: 300 тактов _advance без окна на ×1 и ×600, мс/такт.'''
    print('бенчмарк _advance (без окна): 300 тактов, маски/анализ включены')
    cfg = load_config(config_path())
    cfg['source']['fps'] = FPS_SIM
    results = {}
    for speed in (1.0, 600.0):
        app = _headless_app(cfg, speed=speed)
        dt_sim = speed * CYCLE_MS / 1000.0
        for _ in range(5):   # прогрев (кэши, оценки контроллера)
            app._advance(dt_sim)
        t0 = time.perf_counter()
        for _ in range(300):
            app._advance(dt_sim)
        ms = (time.perf_counter() - t0) / 300.0 * 1000.0
        results[speed] = ms
        print('×%g: %.2f мс/такт (≈ %.1f Гц при идеальном планировщике)'
              % (speed, ms, 1000.0 / ms))
    t1 = results[1.0]
    if t1 < 25.0:
        print('цель: ×1 < 25 мс/такт — ДОСТИГНУТА')
        return 0
    print('цель: ×1 < 25 мс/такт — не достигнута (%.2f мс)' % t1)
    return 1


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if '--selftest' in argv:
        sys.exit(run_selftest())
    if '--bench' in argv:
        sys.exit(run_bench())
    root = tk.Tk()
    _style_dark(root)
    App(root)
    root.mainloop()
    return 0


if __name__ == '__main__':
    sys.exit(main())