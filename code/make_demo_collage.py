# -*- coding: utf-8 -*-
'''Коллаж примеров размеченных кадров демонстрационного прогона (приложение к отчёту).

Наносит на синтетические кадры эталонную разметку (зелёные контуры) и контуры
обнаружений синтетического детектора (красные) с подписями TP/FP/FN.
Выход: report/figures/fig_demo_marked.png

Запуск из корня исследования:
    .venv/bin/python code/make_demo_collage.py
'''
import json
import pathlib

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.image as mpimg
from matplotlib.patches import Polygon

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEMO = ROOT / 'experiments' / 'demo'
OUT = ROOT / 'report' / 'figures' / 'fig_demo_marked.png'


def load_objects(path):
    with open(path, encoding='utf-8') as fh:
        data = json.load(fh)
    return data['objects']


def draw_contours(ax, objects, color, label_prefix, alpha=1.0):
    for obj in objects:
        poly = obj['polygon']
        if isinstance(poly[0][0], (int, float)):
            poly = [tuple(p) for p in poly]
        else:
            poly = [tuple(p) for p in poly]
        ax.add_patch(Polygon(poly, closed=True, fill=False, edgecolor=color,
                              linewidth=2.2, alpha=alpha))
        x, y = poly[0]
        ax.text(x - 6, y - 6, '%s_%s' % (label_prefix, obj['id'][:8]),
                color=color, fontsize=9, va='top', ha='left', alpha=alpha)


def panel(ax, series, frame_id, title, annotate=True):
    img = mpimg.imread(DEMO / 'frames' / series / (frame_id + '.png'))
    ax.imshow(img)
    ann = load_objects(DEMO / 'ann' / series / (frame_id + '.json'))
    det = load_objects(DEMO / 'det' / series / (frame_id + '.json'))
    det_ids = {o['id'] for o in det}
    if annotate:
        draw_contours(ax, ann, '#2ca02c', 'разметка')
        draw_contours(ax, det, '#d62728', 'детектор')
    ax.set_title(title, fontsize=10.5, pad=4)
    ax.set_xticks([])
    ax.set_yticks([])


def main():
    fig, axes = plt.subplots(2, 2, figsize=(13.4, 9.6))
    fig.suptitle('Синтетическая иллюстрация: разметка и обнаружения демонстрационных серий',
                 fontsize=12, y=0.995)

    panel(axes[0][0], 's1_weak_const', 'frame_001',
          '(а) P1, слабое равномерное, постоянный u = 0,50, кадр frame_001\n'
          'пропуски pig_1 и pig_4 (FN), ложное срабатывание у ограждения (FP)')
    panel(axes[0][1], 's2_weak_auto', 'frame_010',
          '(б) P1, слабое равномерное, адаптивный u = 0,78, кадр frame_010\n'
          'пропущен только дальний pig_5 (FN), остальные четыре — TP')
    panel(axes[1][0], 's4_nonuni_auto', 'frame_007',
          '(в) P2, неравномерное, адаптивный u = 0,54, кадр frame_007\n'
          'pig_3 в тени недостижим светом (FN), FP у ограждения')
    panel(axes[1][1], 's2_weak_auto', 'frame_003',
          '(г) P1, слабое равномерное, адаптивный u = 0,76, кадр frame_003\n'
          'все пять животных сопоставлены с разметкой (TP = 5)')

    fig.tight_layout(rect=[0, 0, 1, 0.97])
    fig.savefig(OUT, dpi=150, bbox_inches='tight')
    print('сохранено:', OUT)


if __name__ == '__main__':
    main()
