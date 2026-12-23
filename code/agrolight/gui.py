# -*- coding: utf-8 -*-
"""Графический интерфейс демо-стенда адаптивной подсветки (tkinter).

Синтетическая сцена: слабое равномерное или неравномерное освещение,
ручной/автоматический режим, плавные рампы, метрики и журнал.
Запуск: python gui.py   |   самопроверка: python gui.py --selftest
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

SCENARIOS = {'Слабое равномерное': 'weak_uniform', 'Неравномерное': 'nonuniform'}


class MemLogger:
    """Журнал в памяти (вместо CSV-файла)."""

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
    """Адаптер: синтетический детектор, знающий сцену и текущую подсветку."""

    def __init__(self, rng, scene):
        super().__init__(rng)
        self.scene = scene
        self.u_lit = 0.0

    def detect(self, frame, frame_id='', **kw):
        e_means = self.scene.illuminance_in_masks(self.u_lit)
        return super().detect(frame, gt_masks=self.scene.gt_masks, e_means=e_means,
                              u=self.u_lit, fence_positions=None, frame_id=frame_id)


def np_to_photo(arr):
    """numpy RGB-массив -> tk.PhotoImage (через PPM)."""
    h, w = arr.shape[:2]
    ppm = b'P6 %d %d 255 ' % (w, h) + arr.tobytes()
    return tk.PhotoImage(width=w, height=h, data=ppm, format='PPM')


def config_path():
    if getattr(sys, 'frozen', False):
        p = os.path.join(getattr(sys, '_MEIPASS', os.getcwd()), 'config.yaml')
        return p if os.path.exists(p) else None
    return str(_HERE.parent / 'config.yaml')


class App:
    """Главное окно демо-стенда."""

    def __init__(self, root, seed=20261223):
        self.root = root
        self.rng = np.random.default_rng(seed)
        self.cfg = load_config(config_path())
        self.fps = float(self.cfg['source'].get('fps', 15))
        self.logger = MemLogger()
        self.driver = SimLight(self.cfg)
        self.fid = 0
        self.cycle_job = None
        self.scene = None
        self.pipeline = None
        root.title('АгроМонитор — адаптивная подсветка (демо-стенд, синтетическая сцена)')
        self._build_ui()
        self.reset_scene()

    def _build_ui(self):
        top = ttk.Frame(self.root, padding=6)
        top.pack(fill='both', expand=True)
        self.canvas = tk.Canvas(top, width=640, height=480, bg='#202020')
        self.canvas.pack(side='left', padx=(0, 8))
        panel = ttk.Frame(top)
        panel.pack(side='left', fill='both', expand=True)

        ttk.Label(panel, text='Сценарий').pack(anchor='w')
        self.scen_var = tk.StringVar(value='Слабое равномерное')
        ttk.OptionMenu(panel, self.scen_var, self.scen_var.get(), *SCENARIOS.keys(),
                       command=lambda _e: self.reset_scene()).pack(fill='x')

        ttk.Label(panel, text='Режим').pack(anchor='w', pady=(8, 0))
        self.mode_var = tk.StringVar(value='auto')
        ttk.Radiobutton(panel, text='Автоматический', variable=self.mode_var, value='auto',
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
        self.log_text = tk.Text(panel, height=10, width=52, font=('Courier New', 9))
        self.log_text.pack(fill='both', expand=True)
        self.status = ttk.Label(panel, text='Готово')
        self.status.pack(anchor='w', pady=(4, 0))

    def reset_scene(self):
        try:
            self.cfg['control']['auto']['u_min'] = float(self.u_min_var.get())
            self.cfg['control']['auto']['u_max'] = float(self.u_max_var.get())
        except (ValueError, TypeError):
            pass
        self.scene = PigScene(scenario=SCENARIOS[self.scen_var.get()], seed=20261223)
        self.mask_source = SceneMaskSource(self.rng, self.scene)
        mode = 'auto' if self.mode_var.get() == 'auto' else 'manual'
        self.pipeline = Pipeline(self.cfg, mode, float(self.u_scale.get()),
                                 self.logger, self.driver, mask_source=self.mask_source)
        self.fid = 0
        self.log_text.delete('1.0', 'end')
        self._render_frame()
        self.status.config(text='Сцена сброшена, u = %.2f' % self.pipeline.ramper.current())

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
        self._render_frame()
        self.log_text.insert('end', self.logger.last_line() + chr(10))
        self.log_text.see('end')
        self._update_metrics(rec)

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
        self.canvas.create_text(12, 12, anchor='nw', fill='#ffffff',
                               text='u = %.3f | режим: %s | кадр %03d' % (u_now, self.mode_var.get(), self.fid))
        self.canvas.create_text(12, 466, anchor='nw', fill='#ffffff',
                               text='зелёный — эталон (разметка), красный — обнаружения (синтетическая иллюстрация)')

    def _update_metrics(self, rec):
        st = rec['stats']
        self.metrics.set(
            'Y50 кадра: %s  |  контраст: %s  |  f_sat: %.3f\n'
            'масок: %d  |  Qi_средн: %s  |  u: %.3f (команда %.3f)\n'
            'статус: %s  |  n_good: %s' % (
                st['y50'], st['contrast'], st['f_sat'],
                len(rec['feats']),
                ('%.3f' % rec['qi_mean']) if rec.get('qi_mean') is not None else '—',
                rec['u_actual'], rec['u_command'], rec['status'], rec.get('n_good', '')))


def run_selftest():
    """Прогон без окна: 30 тактов авторежима на обеих сценах."""
    import argparse
    cfg = load_config(config_path())
    ok = True
    for scen in ('weak_uniform', 'nonuniform'):
        scene = PigScene(scenario=scen, seed=20261223)
        ms = SceneMaskSource(np.random.default_rng(20261223), scene)
        logger = MemLogger()
        driver = SimLight(cfg)
        pipe = Pipeline(cfg, 'auto', 0.0, logger, driver, mask_source=ms)
        seen_u = []
        for k in range(30):
            u_now = pipe.ramper.current()
            ms.u_lit = u_now
            frame = scene.render(u_now)
            rec = pipe.step(frame, '2026-12-24T00:00:00', 'selftest_%03d' % k, u_lit=u_now)
            seen_u.append(rec['u_actual'])
        if max(seen_u) <= 0.0 or len(logger.rows) != 30:
            ok = False
        print('сцена %s: u_actual 0..%.3f, строк журнала %d' % (scen, max(seen_u), len(logger.rows)))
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
