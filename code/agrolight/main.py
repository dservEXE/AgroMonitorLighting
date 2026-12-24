# -*- coding: utf-8 -*-
'''Точка входа модуля адаптивного управления подсветкой (CLI).

Цикл: кадр -> анализ -> решение -> команда (через рампу) -> журнал.
Примеры:
  python -m agrolight.main --mode manual --intensity 0.5 --source frames
  python -m agrolight.main --mode auto --source rtsp --rtsp-url rtsp://...
  python -m agrolight.main --self-test
'''

import argparse
import datetime
import pathlib
import sys

import numpy as np
import matplotlib
matplotlib.use('Agg')

_HERE = pathlib.Path(__file__).resolve()
if str(_HERE.parents[1]) not in sys.path:
    sys.path.insert(0, str(_HERE.parents[1]))

from agrolight import __version__
from agrolight.config import load_config, ConfigError
from agrolight.camera import make_source, FrameSourceError
from agrolight.analyzer import frame_stats, mask_stats, qi
from agrolight.masks import FilesMaskSource, SubprocessMaskSource
from agrolight.controller import LightingController
from agrolight.transition import Ramper
from agrolight.light import make_driver
from agrolight.logger import CsvLogger


class Pipeline:
    '''Контур управления: анализ -> регулятор -> рампа -> драйвер -> журнал.'''

    def __init__(self, cfg, mode, manual_intensity, logger, driver, mask_source=None):
        self.cfg = cfg
        self.mode = mode
        self.manual_u = float(np.clip(manual_intensity, 0.0, 1.0))
        self.fps = float(cfg['source'].get('fps', 15))
        self.qi_params = cfg['analysis'].get('qi', {})
        self.auto_cfg = cfg['control'].get('auto', {})
        self.controller = LightingController(self.auto_cfg, self.fps) if mode == 'auto' else None
        tr = cfg.get('transition', {})
        self.ramper = Ramper(tr.get('profile', 'quintic'),
                             float(tr.get('t_ramp_s', 1.0)), 1.0 / self.fps)
        self.logger = logger
        self.driver = driver
        self.mask_source = mask_source
        self.frame_counter = 0
        self.records = []

    def analyze(self, frame):
        stats = frame_stats(frame,
                            f_sat_threshold=self.cfg['analysis'].get('f_sat_threshold', 250),
                            f_dark_threshold=self.cfg['analysis'].get('f_dark_threshold', 10))
        if self.mask_source is not None:
            masks = self.mask_source.detect(frame)
        else:
            masks = []
        feats = []
        for m in masks:
            st = mask_stats(frame, m['mask'], conf=m.get('conf'),
                            f_sat_threshold=self.cfg['analysis'].get('f_sat_threshold', 250),
                            f_dark_threshold=self.cfg['analysis'].get('f_dark_threshold', 10))
            if st is None:
                continue
            st['id'] = m.get('id', '')
            st['qi'] = qi(st, self.qi_params)
            feats.append(st)
        return stats, feats, masks

    def step(self, frame, timestamp_iso, frame_id, u_lit=None):
        '''Один такт цикла управления. u_lit — интенсивность, которой
        освещён текущий кадр (для оценки модели).'''
        self.frame_counter += 1
        stats, feats, masks = self.analyze(frame)
        u_lit = self.ramper.current() if u_lit is None else float(u_lit)
        if self.mode == 'auto':
            dec = self.controller.update(stats, feats, frame_ok=True, u_lit=u_lit)
            u_command = dec['u_command']
            status = dec['status']
            n_good = dec['n_good']
            note = dec['note']
        else:
            u_command = self.manual_u
            status = 'manual'
            n_good = ''
            note = 'ручной режим: интенсивность задана оператором'
        self.ramper.set_target(u_command)
        u_actual = self.ramper.step()
        self.driver.set_intensity(u_actual)
        qi_vals = [f['qi']['q_bn'] for f in feats]
        row = {
            'timestamp_iso': timestamp_iso,
            'mode': self.mode,
            'frame_id': frame_id,
            'u_command': float(u_command),
            'u_actual': float(u_actual),
            'y50_frame': float(stats['y50']),
            'contrast_frame': float(stats['contrast']),
            'f_sat_frame': float(stats['f_sat']),
            'n_masks': len(feats),
            'n_good': n_good,
            'qi_min': float(min(qi_vals)) if qi_vals else None,
            'qi_mean': float(np.mean(qi_vals)) if qi_vals else None,
            'status': status,
            'note': note,
        }
        self.logger.write_row(row)
        rec = {'frame_id': frame_id, 'u_command': float(u_command),
               'u_actual': float(u_actual), 'stats': stats, 'feats': feats,
               'masks': masks, 'status': status, 'n_good': n_good,
               'timestamp_iso': timestamp_iso}
        self.records.append(rec)
        return rec

    def step_lost(self, timestamp_iso, frame_id):
        '''Такт при потере кадра (только авторежим): удержание/гашение.'''
        self.frame_counter += 1
        if self.mode == 'auto':
            dec = self.controller.update(None, [], frame_ok=False, u_lit=self.ramper.current())
            u_command = dec['u_command']
            status = dec['status']
            note = dec['note']
        else:
            u_command = self.manual_u
            status = 'manual_no_frame'
            note = 'ручной режим: команда не меняется при потере кадра'
        self.ramper.set_target(u_command)
        u_actual = self.ramper.step()
        self.driver.set_intensity(u_actual)
        self.logger.write_row({
            'timestamp_iso': timestamp_iso, 'mode': self.mode, 'frame_id': frame_id,
            'u_command': float(u_command), 'u_actual': float(u_actual),
            'y50_frame': None, 'contrast_frame': None, 'f_sat_frame': None,
            'n_masks': None, 'n_good': '', 'qi_min': None, 'qi_mean': None,
            'status': status, 'note': note,
        })
        return {'frame_id': frame_id, 'u_command': float(u_command),
                'u_actual': float(u_actual), 'status': status}


def default_config_path():
    return str(pathlib.Path(__file__).resolve().parent / 'config.yaml')


def build_parser():
    p = argparse.ArgumentParser(
        description='АгроМонитор: адаптивное управление подсветкой, %s' % __version__)
    p.add_argument('--config', default=default_config_path(), help='путь к config.yaml')
    p.add_argument('--mode', choices=['manual', 'auto'], default=None,
                   help='режим управления (ТЗ 4.1); по умолчанию из конфигурации')
    p.add_argument('--intensity', type=float, default=None,
                   help='интенсивность в ручном режиме (0..1)')
    p.add_argument('--source', choices=['frames', 'rtsp', 'video'], default=None,
                   help='источник кадров; по умолчанию из конфигурации')
    p.add_argument('--frames-dir', default=None, help='каталог кадров (source: frames)')
    p.add_argument('--rtsp-url', default=None, help='URL RTSP-потока (source: rtsp)')
    p.add_argument('--video', default=None, help='путь к видеофайлу (source: video)')
    p.add_argument('--frames', type=int, default=None, help='число кадров цикла')
    p.add_argument('--u-min', type=float, default=None, help='нижний предел авторегулирования')
    p.add_argument('--u-max', type=float, default=None, help='верхний предел авторегулирования')
    p.add_argument('--log', default=None, help='путь к CSV-журналу')
    p.add_argument('--masks-dir', default=None, help='каталог JSON-масок (маски из файлов)')
    p.add_argument('--self-test', action='store_true', help='запустить самопроверку модулей')
    return p


def run_self_test():
    '''Самопроверка всех модулей (без камеры и контроллера).'''
    from agrolight.analyzer import self_test_analyzer
    from agrolight.controller import self_test_controller
    from agrolight.transition import self_test_transition
    from agrolight.light import self_test_light
    from agrolight.simulator import self_test_simulator
    results = {}
    results['analyzer'] = self_test_analyzer()
    results['controller'] = self_test_controller()
    results['transition'] = self_test_transition()
    results['light'] = self_test_light()
    results['simulator'] = self_test_simulator()
    print('SELF-TEST OK (версия %s)' % __version__)
    for key, val in results.items():
        print('  %-12s %s' % (key, val))
    return results


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.self_test:
        run_self_test()
        return 0
    try:
        cfg = load_config(args.config)
    except ConfigError as exc:
        print('Ошибка конфигурации: %s' % exc, file=sys.stderr)
        return 2
    mode = args.mode or cfg['control'].get('mode', 'auto')
    manual_u = args.intensity if args.intensity is not None else cfg['control']['manual'].get('intensity', 0.5)
    if not (0.0 <= manual_u <= 1.0):
        print('Интенсивность должна быть в пределах 0..1', file=sys.stderr)
        return 2
    if args.u_min is not None:
        cfg['control']['auto']['u_min'] = args.u_min
    if args.u_max is not None:
        cfg['control']['auto']['u_max'] = args.u_max
    try:
        source = make_source(cfg, overrides={
            'type': args.source, 'rtsp_url': args.rtsp_url,
            'frames_dir': args.frames_dir, 'video_path': args.video})
    except FrameSourceError as exc:
        print('Ошибка источника кадров: %s' % exc, file=sys.stderr)
        return 2
    log_path = args.log or cfg['logger'].get('path', 'log_agrolight.csv')
    logger = CsvLogger(log_path, separator=cfg['logger'].get('separator', ';'))
    driver = make_driver(cfg)
    mask_source = None
    if cfg['masks'].get('source') == 'files':
        mask_source = FilesMaskSource(args.masks_dir or cfg['masks'].get('files_dir'))
    elif cfg['masks'].get('source') == 'subprocess':
        mask_source = SubprocessMaskSource(cfg['masks'].get('subprocess_cmd'))
    pipeline = Pipeline(cfg, mode, manual_u, logger, driver, mask_source)
    print('АгроМонитор, адаптивное управление подсветкой, %s' % __version__)
    print('режим: %s; источник: %s; журнал: %s' % (mode, cfg['source'].get('type'), log_path))
    if mode == 'auto':
        print('пределы авторегулирования: [%s, %s]' % (
            cfg['control']['auto']['u_min'], cfg['control']['auto']['u_max']))
    else:
        print('ручная интенсивность: %s' % manual_u)
    count = 0
    n_max = args.frames
    try:
        while n_max is None or count < n_max:
            ts = datetime.datetime.now().isoformat(timespec='milliseconds')
            count += 1
            try:
                frame, ok = source.read()
            except Exception as exc:
                print('[%s] ошибка источника кадров: %s' % (ts, exc), file=sys.stderr)
                frame, ok = None, False
            try:
                if not ok:
                    if mode == 'auto':
                        pipeline.step_lost(ts, 'frame_%03d' % count)
                        print('[%s] потеря кадра, u=%.4f' % (ts, pipeline.ramper.current()))
                    else:
                        print('[%s] потеря кадра' % ts)
                    continue
                rec = pipeline.step(frame, ts, 'frame_%03d' % count)
                print('[%s] кадр %s: u_cmd=%.4f u_act=%.4f Y50=%.1f f_sat=%.4f n_masks=%d status=%s' % (
                    ts, rec['frame_id'], rec['u_command'], rec['u_actual'],
                    rec['stats']['y50'], rec['stats']['f_sat'], len(rec['feats']), rec['status']))
            except Exception as exc:
                print('[%s] ошибка такта: %s (цикл продолжается)' % (ts, exc), file=sys.stderr)
    except KeyboardInterrupt:
        print('остановлено оператором')
    finally:
        source.close()
        logger.close()
        print('журнал записан: %s (%d строк)' % (log_path, logger.rows))
    return 0


if __name__ == '__main__':
    sys.exit(main())