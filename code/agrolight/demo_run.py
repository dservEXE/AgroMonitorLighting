# -*- coding: utf-8 -*-
'''Демонстрационный прогон: 4 серии (2 сценария x 2 режима) по 60 кадров.

Сценарии фонового освещения: слабое равномерное (20 лк) и неравномерное
(пятно у окна до 150 лк, тень 5 лк). Режимы: постоянный u = 0.5 и
адаптивный (регулятор). Для каждой серии: кадры PNG, разметка JSON,
обнаружения JSON, журнал CSV; покадровая таблица frame_data.csv в
формате шаблона 04_Покадровые_данные_шаблон.csv; сводка summary.csv;
рисунок report/figures/fig_control_series.png.

Запуск:  cd AgroMonitor_lighting_study/code && ../../.venv/bin/python -m agrolight.demo_run
'''

import csv
import datetime
import pathlib
import sys

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.image as mpimg
import matplotlib.pyplot as plt

_HERE = pathlib.Path(__file__).resolve()
if str(_HERE.parents[1]) not in sys.path:
    sys.path.insert(0, str(_HERE.parents[1]))

from agrolight import __version__
from agrolight.config import load_config
from agrolight.simulator import PigScene, write_annotation, match_detections, FENCE_POSTS
from agrolight.masks import SyntheticMaskSource
from agrolight.analyzer import frame_stats, mask_stats, qi
from agrolight.controller import LightingController
from agrolight.transition import Ramper
from agrolight.light import SimLight
from agrolight.logger import CsvLogger

ROOT = _HERE.parents[2]

SERIES = [
    {'pair': 'P1', 'series': 's1_weak_const', 'scenario': 'weak_uniform',
     'light': 'слабое равномерное', 'mode_name': 'постоянный', 'mode': 'constant',
     'seed_off': 1000, 'u_const': 0.5},
    {'pair': 'P1', 'series': 's2_weak_auto', 'scenario': 'weak_uniform',
     'light': 'слабое равномерное', 'mode_name': 'адаптивный', 'mode': 'adaptive',
     'seed_off': 2000, 'u_const': 0.5},
    {'pair': 'P2', 'series': 's3_nonuni_const', 'scenario': 'nonuniform',
     'light': 'неравномерное', 'mode_name': 'постоянный', 'mode': 'constant',
     'seed_off': 3000, 'u_const': 0.5},
    {'pair': 'P2', 'series': 's4_nonuni_auto', 'scenario': 'nonuniform',
     'light': 'неравномерное', 'mode_name': 'адаптивный', 'mode': 'adaptive',
     'seed_off': 4000, 'u_const': 0.5},
]

FRAME_DATA_COLUMNS = [
    'ID пары', 'ID серии', 'Освещение', 'Режим', 'ID кадра', 'Метка времени',
    'Кадр или видео', 'Файл разметки', 'Файл обнаружений', 'Размечено объектов',
    'Обнаружено объектов', 'TP', 'FP', 'FN', 'Интенсивность', 'Запись журнала',
    'Примечание',
]

SUMMARY_COLUMNS = [
    'ID пары', 'ID серии', 'Освещение', 'Режим', 'Кадры', 'TP', 'FP', 'FN',
    'Точность', 'Полнота', 'F1', 'Средняя интенсивность u', 'Средняя Y50 кадра',
    'Средняя доля пересвета f_sat', 'Энергия, Дж (сценарно, P_max=100 Вт)',
]


def run_series(cfg, spec, out_dir, t0):
    '''Прогон одной серии. Возвращает (frame_rows, series_rec, сводные числа).'''
    series = spec['series']
    fps = float(cfg['source'].get('fps', 15))
    dt = 1.0 / fps
    n_frames = int(cfg['demo'].get('n_frames', 60))
    n_warmup = int(cfg['demo'].get('n_warmup', 20))
    p_max = float(cfg['demo'].get('p_max_w', 100))
    tr = cfg.get('transition', {})
    profile = tr.get('profile', 'quintic')
    t_ramp = float(tr.get('t_ramp_s', 1.0))

    frames_dir = out_dir / 'frames' / series
    ann_dir = out_dir / 'ann' / series
    det_dir = out_dir / 'det' / series
    log_path = out_dir / 'logs' / ('%s.csv' % series)
    for d in (frames_dir, ann_dir, det_dir):
        d.mkdir(parents=True, exist_ok=True)

    scene = PigScene(spec['scenario'], seed=int(cfg.get('seed', 20261223)))
    rng = np.random.default_rng(int(cfg.get('seed', 20261223)) + spec['seed_off'])
    detector = SyntheticMaskSource(rng)
    controller = None
    if spec['mode'] == 'adaptive':
        controller = LightingController(cfg['control']['auto'], fps)
    ramper = Ramper(profile, t_ramp, dt)
    light = SimLight(cfg['light']['sim'])
    logger = CsvLogger(str(log_path), separator=cfg['logger'].get('separator', ';'))
    qi_params = cfg['analysis']['qi']

    u_command = 0.0
    u_actual = 0.0
    frame_rows = []
    series_rec = []
    for k in range(n_warmup + n_frames):
        is_warmup = k < n_warmup
        idx = k - n_warmup
        timestamp = t0 + datetime.timedelta(seconds=k / fps)
        frame_id = ('warmup_%02d' % (idx + 1)) if is_warmup else ('frame_%03d' % (idx + 1))
        # 1) кадр, освещённый текущей интенсивностью (физическая причинность)
        frame = scene.render(u_actual)
        u_lit = u_actual
        # 2) маски «детектора» (эталон + пропуски в темноте + ложные у ограждений)
        e_means = scene.illuminance_in_masks(u_lit)
        masks = detector.detect(frame, gt_masks=scene.gt_masks, e_means=e_means,
                                u=u_lit, fence_positions=FENCE_POSTS, frame_id=frame_id)
        # 3) анализ кадра и масок
        stats = frame_stats(frame)
        feats = []
        for m in masks:
            st = mask_stats(frame, m['mask'], conf=m.get('conf'))
            if st is None:
                continue
            st['id'] = m['id']
            st['qi'] = qi(st, qi_params)
            feats.append(st)
        # 4) решение (регулятор или постоянная интенсивность)
        if spec['mode'] == 'adaptive':
            dec = controller.update(stats, feats, frame_ok=True, u_lit=u_lit)
            u_command = dec['u_command']
            status = dec['status']
            n_good = dec['n_good']
            note = dec['note']
            mode_col = 'auto'
        else:
            u_command = spec['u_const']
            status = 'manual'
            n_good = ''
            note = 'постоянный режим: u = %.2f (серия сравнения)' % spec['u_const']
            mode_col = 'manual'
        # 5) рампа и команда свету
        ramper.set_target(u_command)
        u_actual = ramper.step()
        light.set_intensity(u_actual)
        # 6) журнал (все кадры, включая прогрев)
        qi_vals = [f['qi']['q_bn'] for f in feats]
        logger.write_row({
            'timestamp_iso': timestamp.isoformat(timespec='milliseconds'),
            'mode': mode_col, 'frame_id': frame_id,
            'u_command': float(u_command), 'u_actual': float(u_actual),
            'y50_frame': float(stats['y50']), 'contrast_frame': float(stats['contrast']),
            'f_sat_frame': float(stats['f_sat']), 'n_masks': len(feats),
            'n_good': n_good,
            'qi_min': float(min(qi_vals)) if qi_vals else None,
            'qi_mean': float(np.mean(qi_vals)) if qi_vals else None,
            'status': status, 'note': note,
        })
        if is_warmup:
            continue
        # 7) расчётные кадры: артефакты, TP/FP/FN, таблица
        gt_boxes = [m['bbox'] for m in scene.gt_masks]
        det_boxes = [m['bbox'] for m in masks]
        tp, fp, fn, matched = match_detections(gt_boxes, det_boxes, 0.5)
        fname = 'frame_%03d' % (idx + 1)
        mpimg.imsave(str(frames_dir / (fname + '.png')), frame)
        write_annotation(ann_dir / (fname + '.json'), fname, series, scene.gt_objects())
        det_objs = [{'id': m['id'], 'label': m['label'], 'bbox': m['bbox'],
                     'polygon': m['polygon'], 'conf': round(float(m['conf']), 4)} for m in masks]
        write_annotation(det_dir / (fname + '.json'), fname, series, det_objs)
        note_col = note + '; ' + status
        frame_rows.append({
            'ID пары': spec['pair'], 'ID серии': series, 'Освещение': spec['light'],
            'Режим': spec['mode_name'], 'ID кадра': fname,
            'Метка времени': timestamp.isoformat(timespec='milliseconds'),
            'Кадр или видео': 'Кадр',
            'Файл разметки': 'ann/%s/%s.json' % (series, fname),
            'Файл обнаружений': 'det/%s/%s.json' % (series, fname),
            'Размечено объектов': len(gt_boxes), 'Обнаружено объектов': len(det_boxes),
            'TP': tp, 'FP': fp, 'FN': fn,
            'Интенсивность': '%.4f' % u_command,
            'Запись журнала': 'logs/%s.csv' % series,
            'Примечание': note_col,
        })
        series_rec.append({'i': idx + 1, 'u_command': float(u_command),
                           'u_actual': float(u_actual), 'y50': float(stats['y50']),
                           'f_sat': float(stats['f_sat']), 'n_masks': len(feats),
                           'tp': tp, 'fp': fp, 'fn': fn, 'status': status})
    logger.close()
    tp_sum = sum(r['tp'] for r in series_rec)
    fp_sum = sum(r['fp'] for r in series_rec)
    fn_sum = sum(r['fn'] for r in series_rec)
    precision = tp_sum / (tp_sum + fp_sum) if (tp_sum + fp_sum) else None
    recall = tp_sum / (tp_sum + fn_sum) if (tp_sum + fn_sum) else None
    f1 = (2.0 * precision * recall / (precision + recall)) if precision and recall else None
    mean_u = float(np.mean([r['u_actual'] for r in series_rec]))
    mean_y50 = float(np.mean([r['y50'] for r in series_rec]))
    mean_fsat = float(np.mean([r['f_sat'] for r in series_rec]))
    energy = p_max * float(np.sum([r['u_actual'] for r in series_rec]) * dt)
    summary = {
        'ID пары': spec['pair'], 'ID серии': series, 'Освещение': spec['light'],
        'Режим': spec['mode_name'], 'Кадры': len(series_rec),
        'TP': tp_sum, 'FP': fp_sum, 'FN': fn_sum,
        'Точность': ('%.4f' % precision) if precision is not None else '',
        'Полнота': ('%.4f' % recall) if recall is not None else '',
        'F1': ('%.4f' % f1) if f1 is not None else '',
        'Средняя интенсивность u': '%.4f' % mean_u,
        'Средняя Y50 кадра': '%.1f' % mean_y50,
        'Средняя доля пересвета f_sat': '%.4f' % mean_fsat,
        'Энергия, Дж (сценарно, P_max=100 Вт)': '%.1f' % energy,
    }
    return frame_rows, series_rec, summary


def write_csv(path, columns, rows):
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        writer = csv.writer(fh, delimiter=';', quoting=csv.QUOTE_MINIMAL)
        writer.writerow(columns)
        for row in rows:
            writer.writerow([row.get(c, '') for c in columns])


def make_control_figure(all_records, out_path):
    '''Рисунок u(t) и Y50(t) для четырёх серий.'''
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.5))
    order = ['s1_weak_const', 's2_weak_auto', 's3_nonuni_const', 's4_nonuni_auto']
    labels = {
        's1_weak_const': 'постоянный u=0.5',
        's2_weak_auto': 'адаптивный',
        's3_nonuni_const': 'постоянный u=0.5',
        's4_nonuni_auto': 'адаптивный',
    }
    styles = {'s1_weak_const': ('#1f77b4', '-'), 's2_weak_auto': ('#d62728', '-'),
              's3_nonuni_const': ('#1f77b4', '-'), 's4_nonuni_auto': ('#d62728', '-')}
    panels = [(0, 'weak_uniform', 'Слабое равномерное (фон 20 лк)'),
              (1, 'nonuniform', 'Неравномерное (пятно 150 лк / тень 5 лк)')]
    for col, scenario, title in panels:
        ax_u = axes[0, col]
        ax_y = axes[1, col]
        ax_u.set_title('%s: интенсивность u(t)' % title)
        ax_y.set_title('%s: яркость кадра Y50(t)' % title)
        for sid in order:
            spec = next(s for s in SERIES if s['series'] == sid)
            if spec['scenario'] != scenario:
                continue
            rec = all_records[sid]
            x = [r['i'] for r in rec]
            color, ls = styles[sid]
            ax_u.plot(x, [r['u_actual'] for r in rec], color=color, linestyle=ls,
                      label=labels[sid], linewidth=1.8)
            ax_y.plot(x, [r['y50'] for r in rec], color=color, linestyle=ls,
                      label=labels[sid], linewidth=1.8, alpha=0.85)
        ax_u.set_ylim(-0.02, 0.85)
        ax_u.set_xlabel('Номер кадра серии')
        ax_u.set_ylabel('u, отн. ед.')
        ax_u.grid(True, alpha=0.3)
        ax_y.set_xlabel('Номер кадра серии')
        ax_y.set_ylabel('Y50 кадра, DN')
        ax_y.grid(True, alpha=0.3)
        ax_u.legend(loc='lower right', fontsize=8)
        ax_y.legend(loc='lower right', fontsize=8)
    fig.suptitle('Синтетические серии стенда (имитация, SEED=20261223): постоянный и адаптивный режимы', fontsize=11)
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(description='Демонстрационный прогон agrolight')
    p.add_argument('--config', default=str(_HERE.parent / 'config.yaml'))
    p.add_argument('--out', default=None, help='каталог вывода (по умолчанию из конфигурации)')
    args = p.parse_args(argv)
    cfg = load_config(args.config)
    out_dir = ROOT / (args.out or cfg['demo'].get('out_dir', 'experiments/demo'))
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = datetime.datetime(2026, 12, 23, 10, 0, 0)
    all_frame_rows = []
    all_records = {}
    summaries = []
    print('Демонстрационный прогон agrolight %s' % __version__)
    for spec in SERIES:
        print('Серия %s: %s / %s ...' % (spec['series'], spec['light'], spec['mode_name']),
              end=' ', flush=True)
        frame_rows, series_rec, summary = run_series(cfg, spec, out_dir, t0)
        all_frame_rows.extend(frame_rows)
        all_records[spec['series']] = series_rec
        summaries.append(summary)
        tp, fp, fn = summary['TP'], summary['FP'], summary['FN']
        print('TP=%d FP=%d FN=%d точность=%s полнота=%s F1=%s u_cp=%.3f' % (
            tp, fp, fn, summary['Точность'], summary['Полнота'], summary['F1'],
            float(summary['Средняя интенсивность u'])))
    write_csv(out_dir / 'frame_data.csv', FRAME_DATA_COLUMNS, all_frame_rows)
    write_csv(out_dir / 'summary.csv', SUMMARY_COLUMNS, summaries)
    fig_path = ROOT / 'report' / 'figures' / 'fig_control_series.png'
    fig_path.parent.mkdir(parents=True, exist_ok=True)
    make_control_figure(all_records, str(fig_path))
    print('Сводка: %s' % (out_dir / 'summary.csv'))
    print('Покадровая таблица: %s (%d строк)' % (out_dir / 'frame_data.csv', len(all_frame_rows)))
    print('Рисунок: %s' % fig_path)
    return 0


if __name__ == '__main__':
    sys.exit(main())