# -*- coding: utf-8 -*-
'''Источники масок сегментации (подключаемый модуль масок).

В системе «АгроМонитор» маски животных выделяет нейросетевая модель
YOLO11 (сегментация экземпляров) в модуле analytics-cam. Наш модуль
получает маски через один из подключаемых источников:

  synthetic   — модель детектора стенда: эталонные маски с шумом
                пропусков (в темноте пропуски растут) и редкими
                ложными срабатываниями у ограждений;
  files       — чтение JSON-разметки/обнаружений из каталога
                (стенд без YOLO: маски подготовлены заранее);
  subprocess  — вызов внешнего процесса (напр., YOLO11) и чтение его
                JSON-вывода (требует установленного детектора).

Формат маски: словарь {id, label, mask, bbox, polygon, conf},
где mask — логический массив HxW, bbox — [x0, y0, x1, y1],
polygon — список точек [[x, y], ...], conf — уверенность детектора.
'''

import json
import os
import pathlib
import subprocess

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.path as mpath


def polygon_mask(polygon, height, width):
    '''Строит логическую маску по многоугольнику.'''
    poly = np.asarray(polygon, dtype=float)
    x0 = max(0, int(np.floor(poly[:, 0].min())))
    x1 = min(width, int(np.ceil(poly[:, 0].max())) + 1)
    y0 = max(0, int(np.floor(poly[:, 1].min())))
    y1 = min(height, int(np.ceil(poly[:, 1].max())) + 1)
    if x0 >= x1 or y0 >= y1:
        return np.zeros((height, width), dtype=bool)
    # contains_points считается только в рамке многоугольника, затем
    # локальная маска вставляется в полную через срезы (та же математика,
    # вне рамки contains_points всё равно даёт False)
    yy, xx = np.mgrid[y0:y1, x0:x1]
    pts = np.vstack([xx.ravel(), yy.ravel()]).T
    path = mpath.Path(poly)
    inside = path.contains_points(pts)
    mask = np.zeros((height, width), dtype=bool)
    mask[y0:y1, x0:x1] = inside.reshape(y1 - y0, x1 - x0)
    return mask


def bbox_of(mask):
    '''Ограничивающая рамка маски [x0, y0, x1, y1] (целые).'''
    ys, xs = np.nonzero(mask)
    if xs.size == 0:
        return [0, 0, 0, 0]
    return [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]


class MaskSource:
    '''Базовый класс источника масок.'''

    def detect(self, frame, frame_id='', **kw):
        '''Возвращает список масок для кадра.'''
        raise NotImplementedError


class SyntheticMaskSource(MaskSource):
    '''Синтетический «детектор» стенда.

    Поведение (сценарная модель, не реальная нейросеть):
      - эталонные маски симулятора сцены;
      - пропуск маски с вероятностью p_miss = clip(0.05 + 0.9*exp(-E/25),
        0, 0.95), где E — средняя освещённость в маске, лк: в темноте
        детектор пропускает объекты чаще;
      - небольшая дрожание рамки (шум локализации);
      - редкие ложные срабатывания у ограждений (блики), вероятность
        растёт с интенсивностью подсветки: p_fp = clip(0.08 + 0.20*u, 0, 0.30).
    '''

    def __init__(self, rng):
        self.rng = rng

    def detect(self, frame, gt_masks=None, e_means=None, u=0.0, fence_positions=None, frame_id=''):
        if gt_masks is None:
            return []
        dets = []
        for gt in gt_masks:
            e_val = float(e_means.get(gt['id'], 50.0)) if e_means else 50.0
            p_miss = float(np.clip(0.05 + 0.9 * np.exp(-e_val / 25.0), 0.0, 0.95))
            if self.rng.random() < p_miss:
                continue  # пропуск (в темноте — чаще)
            bbox = [float(v) for v in gt['bbox']]
            dx, dy = (int(v) for v in self.rng.integers(-3, 4, size=2))
            scale = float(1.0 + self.rng.normal(0.0, 0.02))
            cx = (bbox[0] + bbox[2]) / 2.0 + dx
            cy = (bbox[1] + bbox[3]) / 2.0 + dy
            hw = (bbox[2] - bbox[0]) / 2.0 * scale
            hh = (bbox[3] - bbox[1]) / 2.0 * scale
            h, w = gt['mask'].shape
            nb = [max(0, int(cx - hw)), max(0, int(cy - hh)),
                  min(w - 1, int(cx + hw)), min(h - 1, int(cy + hh))]
            conf = float(np.clip(0.55 + 0.35 * (1.0 - p_miss) + self.rng.normal(0.0, 0.04), 0.15, 0.99))
            poly = [[x + dx, y + dy] for x, y in gt['polygon']]
            mask = polygon_mask(poly, h, w)
            dets.append({'id': gt['id'], 'label': gt['label'], 'mask': mask,
                         'bbox': nb, 'polygon': poly, 'conf': conf})
        # редкое ложное срабатывание у ограждения
        p_fp = float(np.clip(0.08 + 0.20 * u, 0.0, 0.30))
        if fence_positions and self.rng.random() < p_fp:
            px, py = fence_positions[int(self.rng.integers(len(fence_positions)))]
            dx = int(self.rng.integers(-6, 7))
            dy = int(self.rng.integers(-6, 7))
            cx, cy = px + dx, py + dy
            h, w = frame.shape[:2]
            half = 13
            nb = [max(0, cx - half), max(0, cy - half),
                  min(w - 1, cx + half), min(h - 1, cy + half)]
            poly = [[cx - half, cy], [cx, cy - half], [cx + half, cy], [cx, cy + half]]
            mask = polygon_mask(poly, h, w)
            conf = float(np.clip(0.5 + self.rng.normal(0.0, 0.06), 0.15, 0.8))
            dets.append({'id': 'fp_%s' % frame_id, 'label': 'pig', 'mask': mask,
                         'bbox': nb, 'polygon': poly, 'conf': conf})
        return dets


class FilesMaskSource(MaskSource):
    '''Читает маски из JSON-файлов разметки/обнаружений (стенд без YOLO).

    Файл масок кадра frame_001.png — frame_001.json в каталоге масок.
    Формат JSON совпадает с форматом записи симулятора.
    '''

    def __init__(self, masks_dir, height=None, width=None):
        self.masks_dir = pathlib.Path(masks_dir)
        self.height = height
        self.width = width

    def detect(self, frame, frame_id='', **kw):
        h, w = frame.shape[:2]
        path = self.masks_dir / ('%s.json' % frame_id)
        if not path.exists():
            return []
        with open(path, 'r', encoding='utf-8') as fh:
            data = json.load(fh)
        dets = []
        for obj in data.get('objects', []):
            mask = polygon_mask(obj['polygon'], h, w)
            dets.append({'id': obj.get('id', ''), 'label': obj.get('label', ''),
                         'mask': mask, 'bbox': obj.get('bbox', bbox_of(mask)),
                         'polygon': obj['polygon'], 'conf': obj.get('conf', 0.8)})
        return dets


class SubprocessMaskSource(MaskSource):
    '''Вызывает внешний процесс детекции (напр., YOLO11) и читает его JSON.

    Команда задаётся шаблоном с подстановками {image} и {out}; процесс
    должен записать JSON со списком масок (тот же формат). В стенде без
    установленного детектора вызов завершается понятной ошибкой.
    '''

    def __init__(self, cmd_template, workdir=None):
        self.cmd_template = cmd_template
        self.workdir = workdir

    def detect(self, frame, frame_id='', **kw):
        if not self.cmd_template:
            raise RuntimeError(
                'subprocess-источник масок не настроен: задайте masks.subprocess_cmd в config.yaml')
        import tempfile
        out = tempfile.mktemp(suffix='.json', prefix='agrolight_masks_')
        cmd = self.cmd_template.replace('{image}', kw.get('image_path', 'frame.png'))
        cmd = cmd.replace('{out}', out)
        try:
            subprocess.run(cmd, shell=True, check=True, cwd=self.workdir,
                           capture_output=True, text=True, timeout=120)
        except FileNotFoundError as exc:
            raise RuntimeError('внешний детектор не найден (команда: %s). Установите YOLO11/analytics-cam или переключите masks.source на files/synthetic' % cmd) from exc
        if not os.path.exists(out):
            return []
        with open(out, 'r', encoding='utf-8') as fh:
            data = json.load(fh)
        os.remove(out)
        h, w = frame.shape[:2]
        dets = []
        for obj in data.get('objects', []):
            mask = polygon_mask(obj['polygon'], h, w)
            dets.append({'id': obj.get('id', ''), 'label': obj.get('label', ''),
                         'mask': mask, 'bbox': obj.get('bbox', bbox_of(mask)),
                         'polygon': obj['polygon'], 'conf': obj.get('conf', 0.8)})
        return dets
