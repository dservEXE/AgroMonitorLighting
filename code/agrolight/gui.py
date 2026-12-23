# -*- coding: utf-8 -*-
"""Демо-стенд адаптивной подсветки (tkinter): время суток, автоматика,
люмены, ватты, оценка работы от повербанка, сравнение моделей LED.

Синтетическая сцена. Запуск: python gui.py | самопроверка: python gui.py --selftest
"""

import datetime
import os
import pathlib
import sys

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
                                  powerbank_hours, POWERBANK_WH)

SCENARIOS = {'Равномерный свет в корпусе': 'weak_uniform', 'Окно + тень (неравномерно)': 'nonuniform'}


class MemLogger:
    def __init__(self):
        self.rows = []

    def write_row(self, row):
        self.rows.append(row)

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


class App:
    def __init__(self, root, seed=20261223):
        self.root = root
        self.rng = np.random.default_rng(seed)
        self.cfg = load_config(config_path())
        self.fps = float(self.cfg['source'].get('fps', 15))
        self.dt_h = 1.0 / self.fps / 3600.0   # один такт в часах
        self.logger = MemLogger()
        self.driver = SimLight(self.cfg)
        self.fid = 0
        self.cycle_job = None
        self.energy_wh = 0.0
        self.scene = None
        self.pipeline = None
        self.model = LED_MODELS[0]
        root.title('АгроМонитор — адаптивная подсветка: время суток, люмены, энергия')
        self._build_ui()
        self.reset_scene()

    def _build_ui(self):
        top = ttk.Frame(self.root, padding=6)
        top.pack(fill='both', expand=True)
        self.canvas = tk.Canvas(top, width=640, height=480, bg='#202020')
        self.canvas.pack(side='left', padx=(0, 8))
        panel = ttk.Frame(top)
        panel.pack(side='left', fill='both', expand=True)

        ttk.Label(panel, text='Сцена корпуса').pack(anchor='w')
        self.scen_var = tk.StringVar(value='Равномерный свет в корпусе')
        ttk.OptionMenu(panel, self.scen_var, self.scen_var.get(), *SCENARIOS.keys(),
                       command=lambda _e: self.reset_scene()).pack(fill='x')

        ttk.Label(panel, text='Время суток (ч)').pack(anchor='w', pady=(8, 0))
        self.time_scale = tk.Scale(panel, from_=0, to=24, resolution=0.5, orient='horizontal',
                                   command=lambda _v: self._apply_daylight())
        self.time_scale.set(20.0)
        self.time_scale.pack(fill='x')

        ttk.Label(panel, text='Облачность (%)').pack(anchor='w')
        self.cloud_scale = tk.Scale(panel, from_=30, to=100, resolution=5, orient='horizontal',
                                   command=lambda _v: self._apply_daylight())
        self.cloud_scale.set(60)
        self.cloud_scale.pack(fill='x')

        ttk.Label(panel, text='Модель светильника').pack(anchor='w', pady=(8, 0))
        self.model_var = tk.StringVar(value=LED_MODELS[0]['name'])
        names = [m['name'] for m in LED_MODELS]
        ttk.OptionMenu(panel, self.model_var, self.model_var.get(), *names,
                       command=lambda _e: self._apply_model()).pack(fill='x')

        ttk.Label(panel, text='Режим').pack(anchor='w', pady=(8, 0))
        self.mode_var = tk.StringVar(value='auto')
        ttk.Radiobutton(panel, text='Автоматический (камера сама решает)', variable=self.mode_var, value='auto',
                        command=self.reset_scene).pack(anchor='w')
        ttk.Radiobutton(panel, text='Ручной', variable=self.mode_var, value='manual',
                        command=self.reset_scene).pack(anchor='w')

        ttk.Label(panel, text='Интенсивность (ручной режим)').pack(anchor='w', pady=(8, 0))
        self.u_scale = tk.Scale(panel, from_=0, to=1, resolution=0.01, orient='horizontal',
                               command=lambda _v: self._sync_manual())
        self.u_scale.set(0.5)
        self.u_scale.pack(fill='x')

        ttk.Label(panel, text='Пределы авторегулирования u_min / u_max').pack(anchor='w', pady=(8, 0))
        lim = ttk.Frame(panel)
        lim.pack(fill='x')
        self.u_min_var = tk.StringVar(value='0')
        self.u_max_var = tk.StringVar(value='0.8')
        ttk.Entry(lim, textvariable=self.u_min_var, width=6).pack(side='left')
        ttk.Entry(lim, textvariable=self.u_max_var, width=6).pack(side='left', padx=6)

        btns = ttk.Frame(panel)
        btns.pack(fill='x', pady=10)
        ttk.Button(btns, text='Шаг', command=self.step_once).pack(side='left')
        self.cycle_btn = ttk.Button(btns, text='Цикл (пуск)', command=self.toggle_cycle)
        self.cycle_btn.pack(side='left', padx=4)
        ttk.Button(btns, text='Плавно погасить', command=self.fade_off).pack(side='left')
        ttk.Button(btns, text='Сброс', command=self.reset_scene).pack(side='left', padx=4)

        self.metrics = tk.StringVar(value='—')
        ttk.Label(panel, textvariable=self.metrics, justify='left').pack(anchor='w', pady=6)

        ttk.Label(panel, text='Журнал').pack(anchor='w')
        self.log_text = tk.Text(panel, height=9, width=60, font=('Courier New', 9))
        self.log_text.pack(fill='both', expand=True)
        self.status = ttk.Label(panel, text='Готово')
        self.status.pack(anchor='w', pady=(4, 0))

    def _apply_daylight(self):
        if self.scene is None:
            return
        hour = float(self.time_scale.get())
        cloud = float(self.cloud_scale.get()) / 100.0
        lux = daylight_lux(hour) * cloud
        self.scene.set_daylight(lux)
        self.status.config(text='Естественный свет изменён: %s, ≈ %.0f лк' % (hhmm(hour), lux))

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
        self._apply_model()
        self._apply_daylight()
        self.mask_source = SceneMaskSource(self.rng, self.scene)
        mode = 'auto' if self.mode_var.get() == 'auto' else 'manual'
        self.pipeline = Pipeline(self.cfg, mode, float(self.u_scale.get()),
                                 self.logger, self.driver, mask_source=self.mask_source)
        self.fid = 0
        self.energy_wh = 0.0
        self.log_text.delete('1.0', 'end')
        self._render_frame()
        self.status.config(text='Сцена сброшена')

    def _sync_manual(self):
        if self.pipeline and self.pipeline.mode == 'manual':
            self.pipeline.manual_u = float(self.u_scale.get())

    def step_once(self):
        u_now = self.pipeline.ramper.current()
        self.mask_source.u_lit = u_now
        frame = self.scene.render(u_now)
        self.fid += 1
        ts = datetime.datetime.now().isoformat(timespec='milliseconds')
        rec = self.pipeline.step(frame, ts, 'frame_%03d' % self.fid, u_lit=u_now)
        u_act = rec['u_actual']
        self.energy_wh += lamp_power_w(self.model, u_act) * self.dt_h
        self._render_frame()
        self.log_text.insert('end', self.logger.last_line() + chr(10))
        self.log_text.see('end')
        self._update_metrics(rec, u_act)

    def toggle_cycle(self):
        if self.cycle_job:
            self.root.after_cancel(self.cycle_job)
            self.cycle_job = None
            self.cycle_btn.config(text='Цикл (пуск)')
        else:
            self.cycle_btn.config(text='Цикл (стоп)')
            self._cycle()

    def _cycle(self):
        self.step_once()
        self.cycle_job = self.root.after(120, self._cycle)

    def fade_off(self):
        self.pipeline.ramper.set_target(0.0)
        self.status.config(text='Плавное гашение запущено (квинтическая рампа)')

    def _render_frame(self):
        u_now = self.pipeline.ramper.current()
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
        hour = float(self.time_scale.get())
        cloud = float(self.cloud_scale.get()) / 100.0
        lum = lamp_flux_lm(self.model, u_now)
        watt = lamp_power_w(self.model, u_now)
        self.canvas.create_text(12, 12, anchor='nw', fill='#ffffff',
                               text='%s | облачность %d%% | день ≈ %.0f лк | u = %.3f | %d лм | %.1f Вт' % (
                                   hhmm(hour), int(self.cloud_scale.get()),
                                   daylight_lux(hour) * cloud, u_now, int(lum), watt))
        self.canvas.create_text(12, 466, anchor='nw', fill='#ffffff',
                               text='зелёный — эталон, красный — обнаружения (синтетическая иллюстрация)')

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


def run_selftest():
    """Прогон без окна: автоматика адаптируется к времени суток."""
    cfg = load_config(config_path())
    ok = True
    for scen in ('weak_uniform', 'nonuniform'):
        scene = PigScene(scenario=scen, seed=20261223)
        ms = SceneMaskSource(np.random.default_rng(20261223), scene)
        logger = MemLogger()
        driver = SimLight(cfg)
        pipe = Pipeline(cfg, 'auto', 0.0, logger, driver, mask_source=ms)

        def run(hour, cloud):
            scene.set_daylight(daylight_lux(hour) * cloud)
            us = []
            for k in range(40):
                u_now = pipe.ramper.current()
                ms.u_lit = u_now
                frame = scene.render(u_now)
                rec = pipe.step(frame, '2026-12-24T00:00:00', 'st_%03d' % k, u_lit=u_now)
                us.append(rec['u_actual'])
            return float(np.mean(us[-10:]))

        u_night = run(1.0, 1.0)     # ночь, ясно: света мало -> подсветка выше
        u_noon = run(13.0, 1.0)     # день, ясно: подсветка должна снизиться
        u_cloudy = run(13.0, 0.3)   # день, пасмурно: снова выше
        print('сцена %s: ночь u=%.3f | день u=%.3f | пасмурный день u=%.3f'
              % (scen, u_night, u_noon, u_cloudy))
        if not (u_night > u_noon):
            ok = False
        m = LED_MODELS[0]
        print('   пример: %s -> при u=0.5: %d лм, %.1f Вт, повербанк ≈ %.1f ч'
              % (m['name'], int(lamp_flux_lm(m, 0.5)), lamp_power_w(m, 0.5),
                 powerbank_hours(m, 0.5)))
    print('GUI SELF-TEST OK' if ok else 'GUI SELF-TEST FAIL')
    return 0 if ok else 1


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if '--selftest' in argv:
        sys.exit(run_selftest())
    root = tk.Tk()
    App(root)
    root.mainloop()
    return 0


if __name__ == '__main__':
    sys.exit(main())
