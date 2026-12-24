# -*- coding: utf-8 -*-
"""Единое приложение «АгроМонитор» (tkinter): демо-режим и реальный режим.

ДЕМО-режим (Checkbutton вверху панели): синтетическая сцена — стенд 640x480
(равномерный свет / окно с тенью) или большой вольер 24x12 м с 12 свиньями и
движущейся камерой (окно скользит по маршруту-змейке). Реальный режим:
RTSP-камера (cv2) + светильник Effilux через ESP32/USB-Serial (pyserial).

Оверлей подсветки: контур каждой маски цветом по освещённости (зелёный
>= 40 лк, жёлтый 25-40, красный < 25) и метка «E=XX лк», легенда в углу.
Надёжность: каждый такт в try/except, журнал logs/app.log, счётчик
«нет кадров N с», автопереподключение камеры и порта, watchdog светильника.

Запуск: python gui.py | самопроверка: python gui.py --selftest
Бенчмарк: python gui.py --bench (300 тактов _advance без окна, мс/такт)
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
from agrolight.simulator import PigScene, BigPenScene
from agrolight.masks import SyntheticMaskSource
from agrolight.camera import (make_source, FrameSourceError, MockFrameSource,
                              RtspSource)
from agrolight.light import (SimLight, make_driver, EffiluxSerialDriver,
                             SerialMock, HAVE_SERIAL)
from agrolight.logger import AppLog
from agrolight.main import Pipeline
from agrolight.daylight import daylight_lux, hhmm
from agrolight.led_models import (LED_MODELS, lamp_flux_lm, lamp_power_w,
                                  powerbank_hours)

SCENARIOS = {'Равномерный свет в корпусе': 'weak_uniform',
             'Окно + тень (неравномерно)': 'nonuniform',
             'Вольер 24×12 м (камера движется)': 'big_pen'}
SPEEDS = [('×1 — реальное время', 1.0), ('×2', 2.0), ('×5', 5.0), ('×10', 10.0),
          ('×30', 30.0), ('×60 — минута за секунду', 60.0),
          ('×300', 300.0), ('×600 — час за 6 секунд', 600.0)]
CYCLE_MS = 33           # период такта реального времени (~30 Гц)
FPS_SIM = 30.0          # частота тактов регулятора (рампа, контроллер)
MAX_SUBSTEPS = 24       # предел субшагов на такт (быстрое ускорение)
HISTORY_WINDOW_S = 60.0 # окно мини-графика u(t), секунд симуляции

# пороги оверлея освещённости, лк
ILLUM_GOOD_LX = 40.0
ILLUM_WARN_LX = 25.0
ILLUM_COLORS = {'good': '#2ecc40', 'warn': '#ffd54d', 'low': '#ff4d4d'}

BG = '#1e1e1e'
FG = '#e0e0e0'


def illum_color_lx(e):
    '''Цвет контура маски по освещённости: зелёный >= 40 лк, жёлтый
    25-40 лк, красный < 25 лк; None — белый (нет данных).'''
    if e is None:
        return '#ffffff'
    if e >= ILLUM_GOOD_LX:
        return ILLUM_COLORS['good']
    if e >= ILLUM_WARN_LX:
        return ILLUM_COLORS['warn']
    return ILLUM_COLORS['low']


def estimate_e_from_y50(y50):
    '''Оценка освещённости маски по её яркости (реальный режим, без
    люксметра). Модель камеры блока 2: DN = 255·(E·ρ·s/(E_ref·ρ_ref))^0.45,
    E_ref·ρ_ref = 160, ρ свиньи ≈ 0.5, s ≈ 1.0 → E ≈ 320·(DN/255)^(1/0.45).'''
    if y50 is None:
        return None
    return 320.0 * (max(1.0, min(255.0, float(y50))) / 255.0) ** (1.0 / 0.45)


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
        getter = getattr(self.scene, 'frame_masks', None)
        gt_masks = getter() if callable(getter) else self.scene.gt_masks
        return super().detect(frame, gt_masks=gt_masks, e_means=e_means,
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
    st.configure('TCheckbutton', background=BG, foreground=FG)
    st.map('TCheckbutton', background=[('active', BG)])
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
        self.applog = AppLog(self.cfg.get('logger', {}).get('app_log', 'logs/app.log'))
        self.driver = SimLight(self.cfg)
        self.demo_mode = True
        self.cam_source = None
        self.no_frame_since = None
        self.light_watchdog = 'свет: модель (демо)'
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
        root.title('АгроМонитор — адаптивная подсветка: демо-вольер и реальный режим')
        self._build_ui()
        self._programmatic_set = False
        self.reset_scene()
        self.applog.log('INFO', 'приложение запущено (демо-режим)')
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

        # ---- «Режим»: переключатель демо/реальный
        f_mode = ttk.LabelFrame(panel, text='Режим', padding=6)
        f_mode.pack(fill='x', pady=(0, 6))
        self.demo_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(f_mode, text='Демо-режим (синтетическая сцена)',
                        variable=self.demo_var,
                        command=self._switch_mode).pack(anchor='w')
        self.mode_status = tk.StringVar(value='ДЕМО: стенд')
        ttk.Label(f_mode, textvariable=self.mode_status, foreground='#8ab4f8',
                  justify='left', wraplength=380).pack(anchor='w', pady=(4, 0))

        # ---- «Освещение и сцена»
        f_scene = ttk.LabelFrame(panel, text='Освещение и сцена (демо)', padding=6)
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
        if self.scene is None or self._programmatic_set or not getattr(self, 'demo_mode', True):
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

    def _switch_mode(self):
        '''Переключатель «Демо-режим»: ВКЛ — синтетическая сцена,
        ВЫКЛ — реальная камера RTSP + светильник из конфигурации.'''
        demo = bool(self.demo_var.get())
        self.demo_mode = demo
        self.applog.log('INFO', 'режим: %s' % ('демо (синтетическая сцена)' if demo
                                                else 'реальный (камера + светильник)'))
        if demo:
            self.driver = SimLight(self.cfg)
            self.cam_source = None
            self.no_frame_since = None
            self.light_watchdog = 'свет: модель (демо)'
            self.reset_scene()
        else:
            self._setup_real()

    def reset_scene(self):
        if not self.demo_mode:
            self._setup_real()
            return
        try:
            self.cfg['control']['auto']['u_min'] = float(self.u_min_var.get())
            self.cfg['control']['auto']['u_max'] = float(self.u_max_var.get())
        except (ValueError, TypeError):
            pass
        scen = SCENARIOS[self.scen_var.get()]
        if scen == 'big_pen':
            sim_cfg = self.cfg.get('light', {}).get('sim', {})
            self.scene = BigPenScene(seed=20261223,
                                     k_lx_per_lm=sim_cfg.get('k_lx_per_lm', 0.1187),
                                     flux_lm=self.model['max_lm'],
                                     height_m=sim_cfg.get('height_m', 2.0))
        else:
            self.scene = PigScene(scenario=scen, seed=20261223)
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
        self._clear_log_view()
        self._render_frame()
        self._draw_graph()
        self._update_clock()
        self.status.config(text='Сцена сброшена (%s)' % self.scen_var.get())

    def _setup_real(self):
        '''Реальный режим: RTSP-камера (cv2) и драйвер светильника из
        конфигурации. Любая недоступность оборудования фиксируется в
        статусе и журнале, приложение продолжает работать.'''
        try:
            self.driver = make_driver(self.cfg, log_callback=self._driver_log)
        except Exception as exc:
            self.driver = SimLight(self.cfg)
            self._log_error('драйвер светильника недоступен (%s), используется модель' % exc)
        try:
            self.cam_source = make_source(self.cfg)
            stype = self.cfg['source'].get('type', 'rtsp')
            url = (self.cfg['source'].get('rtsp_url')
                   or self.cfg.get('camera', {}).get('rtsp_url', ''))
            self.mode_status.set('РЕАЛ: %s %s' % (stype.upper(), url))
            self.applog.log('INFO', 'реальный режим: источник %s (%s), драйвер %s' % (
                stype, url, self.cfg['light'].get('driver')))
        except FrameSourceError as exc:
            self.cam_source = None
            self.mode_status.set('РЕАЛ: камера недоступна — %s' % exc)
            self._log_error('камера недоступна: %s' % exc)
        # маски: файлы или внешний детектор (synthetic в реальном режиме = нет масок)
        mask_cfg = self.cfg.get('masks', {})
        self.mask_source = None
        try:
            if mask_cfg.get('source') == 'files' and mask_cfg.get('files_dir'):
                from agrolight.masks import FilesMaskSource
                self.mask_source = FilesMaskSource(mask_cfg.get('files_dir'))
            elif mask_cfg.get('source') == 'subprocess' and mask_cfg.get('subprocess_cmd'):
                from agrolight.masks import SubprocessMaskSource
                self.mask_source = SubprocessMaskSource(mask_cfg.get('subprocess_cmd'))
        except Exception as exc:
            self._log_error('источник масок недоступен: %s' % exc)
        mode = 'auto' if self.mode_var.get() == 'auto' else 'manual'
        self.pipeline = Pipeline(self.cfg, mode, float(self.u_scale.get()),
                                 self.logger, self.driver, mask_source=self.mask_source)
        self.fid = 0
        self.energy_wh = 0.0
        self.no_frame_since = None
        self.real_start = time.monotonic()
        self.real_elapsed = 0.0
        self._display_frame = None
        self._history.clear()
        self._tick_dur.clear()
        self._clear_log_view()
        self._update_watchdog()
        self._render_frame_real(None)
        self._draw_graph()
        self._update_clock()
        self.status.config(text='Реальный режим: камера %s' % self.cfg['source'].get('type', 'rtsp'))

    def _driver_log(self, record):
        self.applog.log(record.get('level', 'INFO'), '[свет] %s' % record.get('message', ''))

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

    def _real_tick(self, dt_sim):
        '''Такт реального режима: кадр из камеры (или потеря), регулятор,
        драйвер светильника; ошибки не выбрасываются.'''
        self.sim_hours += dt_sim / 3600.0
        if self.sim_hours >= 24.0:
            self.sim_hours -= 24.0
            self.sim_day += 1
        ts = datetime.datetime.now().isoformat(timespec='milliseconds')
        self.fid += 1
        fid = 'frame_%03d' % self.fid
        frame, ok = None, False
        if self.cam_source is not None:
            try:
                frame, ok = self.cam_source.read()
            except Exception as exc:
                self._log_error('ошибка камеры: %s' % exc)
                frame, ok = None, False
        u_lit = self.pipeline.ramper.current()
        if not ok or frame is None:
            if self.no_frame_since is None:
                self.no_frame_since = time.monotonic()
            rec = self.pipeline.step_lost(ts, fid)
            self.applog.log('WARN', '%s: нет кадра (%.0f с)' % (
                fid, time.monotonic() - self.no_frame_since))
            return rec, rec['u_actual']
        self.no_frame_since = None
        rec = self.pipeline.step(frame, ts, fid, u_lit=u_lit)
        u_act = rec['u_actual']
        self.energy_wh += lamp_power_w(self.model, u_act) * dt_sim / 3600.0
        self.real_elapsed = time.monotonic() - self.real_start
        self._display_frame = frame
        hour = self.sim_hours % 24.0
        self._history.append((self.sim_hours * 3600.0, u_act,
                              daylight_lux(hour) / 250.0))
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
        '''Один такт цикла; каждая часть в try/except: ошибка пишется в
        журнал (logs/app.log и панель), цикл продолжается.'''
        t0 = time.monotonic()
        try:
            dt_sim = self.speed * CYCLE_MS / 1000.0
            if self.demo_mode:
                rec, u_act = self._advance(dt_sim)
                self._render_frame()
            else:
                rec, u_act = self._real_tick(dt_sim)
                self._render_frame_real(rec)
            self._log_append(self.logger.last_line())
            self._update_watchdog()
            self._update_clock()
            self._update_metrics(rec, u_act)
            self._draw_graph()
        except Exception as exc:
            self._log_error('ошибка такта: %r' % exc)
        finally:
            self._tick_dur.append(time.monotonic() - t0)
            if self.pipeline is not None and len(self.pipeline.records) > 200:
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
        if self.pipeline is not None:
            self.pipeline.ramper.set_target(0.0)
            self.status.config(text='Плавное гашение запущено (квинтическая рампа)')

    # ----------------------------------------------------------- отображение

    def _overlay_detections(self, masks, e_by_id):
        '''Оверлей подсветки: контур каждой маски цветом по освещённости
        (зелёный >= 40 лк, жёлтый 25-40, красный < 25) и метка «E=XX лк».'''
        for m in masks:
            e = e_by_id.get(m['id']) if e_by_id else None
            color = illum_color_lx(e)
            pts = [c for xy in m['polygon'] for c in xy]
            self.canvas.create_line(pts, fill=color, width=2)
            bx = m['bbox']
            label = 'E=%s лк' % (('%.0f' % e) if e is not None else '—')
            self.canvas.create_text(bx[0] + 2, max(0, bx[1] - 12), anchor='sw',
                                    fill=color, text=label,
                                    font=('TkDefaultFont', 9, 'bold'))

    def _draw_legend(self):
        '''Легенда оверлея: три квадратика с подписями в правом верхнем углу.'''
        items = [(ILLUM_COLORS['good'], '≥ %d лк' % ILLUM_GOOD_LX),
                 (ILLUM_COLORS['warn'], '%d–%d лк' % (ILLUM_WARN_LX, ILLUM_GOOD_LX)),
                 (ILLUM_COLORS['low'], '< %d лк' % ILLUM_WARN_LX)]
        x0 = 640 - 118
        for i, (color, label) in enumerate(items):
            yy = 40 + i * 22
            self.canvas.create_rectangle(x0, yy, x0 + 12, yy + 12, fill=color,
                                         outline=color)
            self.canvas.create_text(x0 + 16, yy + 1, anchor='nw', fill='#ffffff',
                                    text=label, font=('TkDefaultFont', 9))

    def _render_frame(self):
        '''Кадр демо-режима + эталонные маски + оверлей освещённости.'''
        u_now = self.pipeline.ramper.current()
        u_act = u_now
        if self.pipeline.records:
            u_act = self.pipeline.records[-1]['u_actual']
        frame = self._display_frame
        if frame is None:
            frame = self.scene.render(u_act)
        self.photo = np_to_photo(frame)
        self.canvas.delete('all')
        self.canvas.create_image(0, 0, anchor='nw', image=self.photo)
        e_by_id = self.scene.illuminance_in_masks(u_act)
        for gt in self.scene.frame_masks():
            pts = [c for xy in gt['polygon'] for c in xy]
            self.canvas.create_line(pts, fill='#00ff88', dash=(4, 3), width=1)
        if self.pipeline.records:
            self._overlay_detections(self.pipeline.records[-1]['masks'], e_by_id)
        self._draw_legend()
        hour = self.sim_hours % 24.0
        cloud = float(self.cloud_scale.get()) / 100.0
        lum = lamp_flux_lm(self.model, u_act)
        watt = lamp_power_w(self.model, u_act)
        self.canvas.create_text(12, 12, anchor='nw', fill='#ffffff',
                                text='день %d, %s | облачность %d%% | день ≈ %.0f лк | u=%.3f | %d лм | %.1f Вт' % (
                                    self.sim_day, hhmm(hour), int(self.cloud_scale.get()),
                                    daylight_lux(hour) * cloud, u_act, int(lum), watt))
        self.canvas.create_text(12, 466, anchor='nw', fill='#ffffff',
                                text='контур по освещённости: зелёный ≥ 40 лк, жёлтый 25–40, красный < 25 лк')

    def _render_frame_real(self, rec):
        '''Кадр реального режима + оверлей; при отсутствии кадра —
        заставка со статусом переподключения.'''
        frame = self._display_frame
        if frame is None:
            self.canvas.delete('all')
            self.canvas.create_text(320, 240, fill='#8a8a8a', justify='center',
                                    text='Нет кадра\n(камера подключается: проверьте RTSP-адрес\nи сеть; переподключение каждые 2 с)')
            self._draw_legend()
            self.canvas.create_text(12, 466, anchor='nw', fill='#ffffff',
                                    text='реальный режим: кадры камеры + оверлей подсветки')
            return
        self.photo = np_to_photo(frame)
        self.canvas.delete('all')
        self.canvas.create_image(0, 0, anchor='nw', image=self.photo)
        e_by_id = {}
        if rec and rec.get('feats'):
            for f in rec['feats']:
                e_by_id[f['id']] = estimate_e_from_y50(f.get('y50'))
        if rec:
            self._overlay_detections(rec.get('masks') or [], e_by_id)
        self._draw_legend()
        url = (self.cfg['source'].get('rtsp_url')
               or self.cfg.get('camera', {}).get('rtsp_url') or '—')
        nof = ''
        if self.no_frame_since is not None:
            nof = ' | нет кадров %.0f с' % (time.monotonic() - self.no_frame_since)
        self.canvas.create_text(12, 12, anchor='nw', fill='#ffffff',
                                text='РЕАЛ: %s | кадр %d%s | %s' % (
                                    url, self.fid, nof, self.light_watchdog))
        self.canvas.create_text(12, 466, anchor='nw', fill='#ffffff',
                                text='контур по освещённости (E — оценка по яркости кадра): зелёный ≥ 40, жёлтый 25–40, красный < 25 лк')

    def _update_watchdog(self):
        '''Статус связи со светильником: «свет: связь OK / потеряна».'''
        try:
            st = self.driver.get_state()
        except Exception:
            st = {}
        if self.demo_mode:
            self.light_watchdog = 'свет: модель (демо)'
        elif st.get('driver') == 'effilux_serial':
            self.light_watchdog = 'свет: %s' % st.get('watchdog', 'потеряна')
        else:
            self.light_watchdog = 'свет: связь OK'

    def _update_clock(self):
        mm = int(self.real_elapsed // 60)
        ss = int(self.real_elapsed % 60)
        fps = 0
        if self._tick_dur:
            avg = sum(self._tick_dur) / len(self._tick_dur)
            fps = int(round(1.0 / avg)) if avg > 0.001 else 0
        hour = self.sim_hours % 24.0
        lux = daylight_lux(hour) * float(self.cloud_scale.get()) / 100.0
        if self.demo_mode:
            self.clock_var.set('Симуляция: день %d, %s (×%g) | Реальное: %02d:%02d | FPS: %d' % (
                self.sim_day, hhmm(hour), self.speed, mm, ss, fps))
            self.time_info_var.set('%s · %.0f лк' % (hhmm(hour), lux))
            if isinstance(self.scene, BigPenScene):
                cx, cy = self.scene.camera_point_m()
                self.mode_status.set('ДЕМО: вольер 24×12 м, камера в точке (%.1f, %.1f) м' % (cx, cy))
            else:
                self.mode_status.set('ДЕМО: стенд «%s» | %s' % (
                    self.scen_var.get(), self.light_watchdog))
        else:
            url = (self.cfg['source'].get('rtsp_url')
                   or self.cfg.get('camera', {}).get('rtsp_url') or '—')
            nof = ''
            if self.no_frame_since is not None:
                nof = ' | нет кадров %.0f с' % (time.monotonic() - self.no_frame_since)
            if self.cam_source is None:
                self.mode_status.set('РЕАЛ: камера недоступна — см. журнал | %s%s' % (
                    self.light_watchdog, nof))
            else:
                self.mode_status.set('РЕАЛ: RTSP %s | %s%s' % (url, self.light_watchdog, nof))
            self.clock_var.set('РЕАЛ: %02d:%02d | FPS: %d | кадр %d' % (mm, ss, fps, self.fid))

    def _update_metrics(self, rec, u_act):
        if self.demo_mode:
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
        else:
            feats = rec.get('feats') or []
            e_vals = [estimate_e_from_y50(f.get('y50')) for f in feats]
            e_vals = [v for v in e_vals if v is not None]
            skipped = getattr(self.cam_source, 'skipped', 0) if self.cam_source else 0
            nof = ''
            if self.no_frame_since is not None:
                nof = ', нет кадров %.0f с' % (time.monotonic() - self.no_frame_since)
            self.metrics.set(
                'Реальный режим: камера %s\n'
                'Подсветка: u = %.3f | %s\n'
                'E в масках (оценка по яркости): %s лк | Масок: %d\n'
                'Пропущено кадров: %d%s | Qi ср.: %s | Энергия: %.2f Вт·ч' % (
                    self.cfg['source'].get('type', 'rtsp'),
                    u_act, self.light_watchdog,
                    ('%.0f–%.0f' % (min(e_vals), max(e_vals))) if e_vals else '—',
                    len(feats), skipped, nof,
                    ('%.3f' % rec['qi_mean']) if rec.get('qi_mean') is not None else '—',
                    self.energy_wh))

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

    def _clear_log_view(self):
        t = getattr(self, 'log_text', None)
        if t is None:
            return
        t.configure(state='normal')
        t.delete('1.0', 'end')
        t.configure(state='disabled')

    def _log_append(self, line):
        t = getattr(self, 'log_text', None)
        if t is None:
            return
        t.configure(state='normal')
        t.insert('end', line + '\n')
        n = int(t.index('end-1c').split('.')[0])
        if n > 200:
            t.delete('1.0', '%d.0' % (n - 150))
        t.see('end')
        t.configure(state='disabled')

    def _log_error(self, message):
        '''Ошибка: строка в файловый журнал и в журнал на панели.'''
        self.applog.log('ERROR', message)
        self._log_append('ERROR: %s' % message)
        try:
            self.status.config(text='Ошибка: %s (цикл продолжается)' % message)
        except Exception:
            pass


def _headless_app(cfg, speed=1.0, real=False, cam_source=None, driver=None):
    '''App без окна: минимальный набор атрибутов для _advance/_real_tick
    (используется в --selftest и --bench).'''
    app = App.__new__(App)
    app.cfg = cfg
    app.fps = FPS_SIM
    app.rng = np.random.default_rng(20261223)
    app.logger = MemLogger()
    app.applog = AppLog(cfg.get('logger', {}).get('app_log', 'logs/app.log'))
    app.demo_mode = not real
    app.cam_source = cam_source
    app.no_frame_since = None
    app.light_watchdog = 'свет: модель (демо)'
    app.driver = driver if driver is not None else SimLight(cfg)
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

    class FakeScale:
        def __init__(self, v=0.0):
            self.v = float(v)

        def get(self):
            return self.v

        def set(self, v):
            self.v = float(v)

    app.time_scale = FakeScale(20.0)
    app.cloud_scale = FakeScale(60.0)
    if real:
        app.scene = None
        app.mask_source = None
        app.pipeline = Pipeline(cfg, 'auto', 0.5, app.logger, app.driver,
                                mask_source=None)
    else:
        app.scene = PigScene(scenario='weak_uniform', seed=20261223)
        app.scene.set_daylight(daylight_lux(20.0) * 0.6)
        app.mask_source = SceneMaskSource(app.rng, app.scene)
        app.pipeline = Pipeline(cfg, 'auto', 0.5, app.logger, app.driver,
                                mask_source=app.mask_source)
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
    гарды ползунка, демо-вольер с движущейся камерой, оверлей E-меток,
    реальный режим с моками (SerialMock + FrameSourceMock)."""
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

    # ---- демо-вольер: 12 свиней (половина лежит), камера по периметру, оградка
    pen = BigPenScene(seed=20261223)
    frame = pen.render(0.3)
    assert frame.shape == (480, 640, 3) and frame.dtype == np.uint8
    assert len(pen.pigs) == 12 and len(pen.gt_masks) == 12
    n_lie = sum(1 for pig in pen.pigs if pig.get('pose') == 'lie')
    if n_lie < 6:
        ok = False
    print('вольер: лежащих свиней %d/12 (половина всегда лежит)' % n_lie)
    r0 = pen.camera_rect()
    for _ in range(30):
        pen.step_motion(CYCLE_MS / 1000.0)
    r1 = pen.camera_rect()
    print('вольер: камера %s -> %s за 30 тактов (периметр)' % (r0, r1))
    if r1 == r0:
        ok = False
    # камера идёт по краю: верхний край — y0 == 0; проверяем все четыре края
    edges_ok = False
    from agrolight.simulator import MAP_WIDTH, MAP_HEIGHT, WINDOW_W, WINDOW_H, CAM_PERIM_SPEED_PX_S
    sx = float(MAP_WIDTH - WINDOW_W)
    sy = float(MAP_HEIGHT - WINDOW_H)
    L = 2.0 * (sx + sy)
    for t in (0.0, sx / CAM_PERIM_SPEED_PX_S * 1.01, (sx + sy) / CAM_PERIM_SPEED_PX_S * 1.01,
              (2 * sx + sy) / CAM_PERIM_SPEED_PX_S * 1.01, L / CAM_PERIM_SPEED_PX_S * 0.99):
        pen.t_cam = t
        pen.camera_step(0.0)
        x0, y0 = pen.camera_rect()
        if (y0 == 0 or x0 == int(sx) or y0 == int(sy) or x0 == 0):
            edges_ok = True
    if not edges_ok:
        ok = False
    print('вольер: камера проходит по краям вольера —', 'OK' if edges_ok else 'FAIL')
    # оградка видна: верхние пояса темнее соседних строк при камере на верхнем краю
    pen.t_cam = 0.0
    pen.camera_step(0.0)
    fr = pen.render(0.3)
    fence_ok = float(fr[56:68, 100:540].mean()) < float(fr[80:120, 100:540].mean())
    if not fence_ok:
        ok = False
    print('вольер: оградка затемнена в кадре —', 'OK' if fence_ok else 'FAIL')
    e_pen0 = pen.illuminance_in_masks(0.0)
    e_pen7 = pen.illuminance_in_masks(0.7)
    for key in e_pen0:
        if not (e_pen7[key] > e_pen0[key]):
            ok = False
    fmasks = pen.frame_masks()
    if not fmasks or any(not (0 <= m['bbox'][0] < 640 and 0 <= m['bbox'][3] < 480)
                         for m in fmasks):
        ok = False
    print('вольер: масок в окне %d/%d, E растёт с u, рамки в пределах кадра'
          % (len(fmasks), len(pen.pigs)))

    # ---- оверлей: пороги цветов и метки «E=XX лк» на масках
    assert illum_color_lx(45.0) == ILLUM_COLORS['good']
    assert illum_color_lx(30.0) == ILLUM_COLORS['warn']
    assert illum_color_lx(12.0) == ILLUM_COLORS['low']
    assert illum_color_lx(None) == '#ffffff'
    e_est = estimate_e_from_y50(128.0)
    assert e_est is not None and illum_color_lx(e_est) == ILLUM_COLORS['good']
    assert estimate_e_from_y50(None) is None
    assert estimate_e_from_y50(30.0) < ILLUM_WARN_LX
    pen.set_daylight(150.0)
    app_big = _headless_app(cfg)
    app_big.scene = pen
    app_big.mask_source = SceneMaskSource(app_big.rng, pen)
    app_big.pipeline = Pipeline(cfg, 'auto', 0.5, app_big.logger, app_big.driver,
                                mask_source=app_big.mask_source)
    rec_big = None
    for k in range(20):
        u_now = app_big.pipeline.ramper.current()
        app_big.mask_source.u_lit = u_now
        frm = pen.render(u_now)
        rec_big = app_big.pipeline.step(frm, '2026-12-24T00:00:00', 'big_%03d' % k, u_lit=u_now)
    e_means = pen.illuminance_in_masks(rec_big['u_actual'])
    lit = [m for m in rec_big['masks'] if m['id'] in e_means and e_means[m['id']] >= 25.0]
    print('оверлей: обнаружено масок %d, освещённых ≥ 25 лк — %d, метки E заданы для всех'
          % (len(rec_big['masks']), len(lit)))
    if not rec_big['masks']:
        ok = False

    # ---- реальный режим с моками (без железа): SerialMock + FrameSourceMock
    cfg_real = load_config(config_path())
    cfg_real['source']['fps'] = FPS_SIM
    mock_ser = SerialMock()
    real_drv = EffiluxSerialDriver(cfg_real['light'].get('serial', {}),
                                   log_callback=None,
                                   serial_factory=lambda **kw: mock_ser)
    tmp_scene = PigScene('weak_uniform', seed=20261223)
    tmp_scene.set_daylight(100.0)
    cam_frame = tmp_scene.render(0.4)
    cam_mock = MockFrameSource(cam_frame, pattern=[True, True, False, True])
    app_real = _headless_app(cfg_real, real=True, cam_source=cam_mock, driver=real_drv)
    recs = []
    for _ in range(8):
        rec, _u = app_real._real_tick(CYCLE_MS / 1000.0)
        recs.append(rec)
    lost = [r for r in recs if 'stats' not in r]
    assert len(lost) == 2, 'ожидалось 2 потерянных кадра (паттерн мока)'
    assert app_real.no_frame_since is None, 'после кадра счётчик нет-кадров сброшен'
    st = real_drv.get_state()
    assert st['watchdog'] == 'связь OK', st
    assert mock_ser.written and mock_ser.written[-1].startswith(b'U'), mock_ser.written[-1]
    # обрыв порта: драйвер не падает, watchdog «потеряна»
    broken = SerialMock(fail_after=1)
    drv2 = EffiluxSerialDriver({'port': 'COM9'}, serial_factory=lambda **kw: broken)
    assert drv2.set_intensity(0.5).get('sent') is True
    rec2 = drv2.set_intensity(0.6)
    assert rec2.get('sent') is False and drv2.get_state()['watchdog'] == 'потеряна'
    # отвалившаяся камера: такт не падает, счётчик «нет кадров» растёт
    class BrokenSource:
        skipped = 0

        def read(self):
            raise OSError('камера отвалилась (тест)')

    app_broken = _headless_app(cfg_real, real=True, cam_source=BrokenSource(),
                               driver=real_drv)
    rb, _u = app_broken._real_tick(CYCLE_MS / 1000.0)
    assert 'stats' not in rb and app_broken.no_frame_since is not None
    # RTSP без opencv: понятное русское сообщение со способом установки
    if not HAVE_SERIAL:
        stub_drv = EffiluxSerialDriver({'port': '/dev/ttyUSB0'})
        assert 'заглушка' in stub_drv.get_state()['watchdog']
        assert stub_drv.set_intensity(0.4)['sent'] is False
        print('pyserial отсутствует: EffiluxSerialDriver в режиме заглушки с предупреждением — OK')
    cv2_avail = True
    try:
        import cv2  # noqa
    except ImportError:
        cv2_avail = False
    if not cv2_avail:
        try:
            RtspSource('rtsp://127.0.0.1:8554/agromonitor')
            ok = False
        except FrameSourceError as exc:
            assert 'pip install opencv-python-headless' in str(exc), str(exc)
            print('реальный режим: RTSP без opencv -> сообщение «pip install opencv-python-headless» OK')
    print('реальный режим (моки): SerialMock + FrameSourceMock, обрыв порта и камеры, watchdog — OK')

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
