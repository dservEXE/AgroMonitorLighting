# -*- coding: utf-8 -*-
'''Генератор синтетических сцен стенда (имитация, не реальные кадры).

Сцена: пол станка (бетон, ро = 0.3) + 5 свиней-эллипсов (светлая кожа
ро = 0.5) + ограждения (металл, блики) + окно (боковой свет).

Два варианта фоновой освещённости:
  weak_uniform — слабое равномерное: 20 лк по всей сцене;
  nonuniform   — неравномерное: яркое пятно у окна до 150 лк,
                 тень 5 лк.

Модель освещённости кольцевого светильника (блок 4):
  E(x,y) = ambient(x,y) + u * E_led_max * falloff(x,y),
  E_led_max = k * Ф, k = 0.1187 лк/лм, Ф = 1000 лм (сценарно);
  falloff — нормированный cos^4-профиль (1 в центре кадра).

Синтез RGB-кадра: DN = clip(255 * (E * ро * s / (E_ref*ро_ref))^0.45 + шум),
по каналам с тёплым спектром s = (1.0, 0.84, 0.70) — R > G > B;
гамма 0.45 (блок 2), E_ref * ро_ref = 160 (сценарная точка экспозиции).
'''

import json
import pathlib

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.image as mpimg
import matplotlib.path as mpath

from agrolight.masks import polygon_mask, bbox_of


WIDTH = 640
HEIGHT = 480
PIXEL_SCALE_M = 0.01        # 1 пиксель = 1 см
GAMMA = 0.45
EXPOSURE_REF = 160.0        # E_ref * ро_ref (сценарная точка экспозиции)
SPECTRUM = np.array([1.0, 0.84, 0.70])   # тёплый спектр: R > G > B
RHO_FLOOR = np.array([0.31, 0.30, 0.28])  # бетон
RHO_PIG = np.array([0.55, 0.47, 0.40])    # светлая кожа свиньи
RHO_FENCE = np.array([0.34, 0.33, 0.30])  # металл ограждения
RHO_WALL = np.array([0.22, 0.22, 0.20])   # стены
RHO_WINDOW = np.array([0.75, 0.78, 0.80]) # проём окна

PIGS = [
    {'id': 'pig_1', 'cx': 150, 'cy': 190, 'rx': 55, 'ry': 27, 'angle': 0.35},
    {'id': 'pig_2', 'cx': 330, 'cy': 150, 'rx': 56, 'ry': 28, 'angle': -0.20},
    {'id': 'pig_3', 'cx': 520, 'cy': 210, 'rx': 54, 'ry': 26, 'angle': 0.15},
    {'id': 'pig_4', 'cx': 200, 'cy': 360, 'rx': 55, 'ry': 27, 'angle': -0.30},
    {'id': 'pig_5', 'cx': 430, 'cy': 370, 'rx': 56, 'ry': 28, 'angle': 0.25},
]

FENCE_POSTS = [(80, 62), (220, 62), (360, 62), (500, 62),
               (618, 130), (618, 230), (618, 330), (618, 418)]
GLINT_POINTS = FENCE_POSTS + [(200, 52), (360, 52), (618, 180), (618, 280), (618, 380)]


class PigScene:
    '''Синтетическая сцена стенда: геометрия, освещение, рендер кадра,
    эталонные маски.'''

    def __init__(self, scenario='weak_uniform', seed=20261223,
                 k_lx_per_lm=0.1187, flux_lm=1000.0, height_m=2.0):
        if scenario not in ('weak_uniform', 'nonuniform'):
            raise ValueError('неизвестный сценарий: %s' % scenario)
        self.scenario = scenario
        self.seed = seed
        self.k_lx_per_lm = float(k_lx_per_lm)
        self.flux_lm = float(flux_lm)
        self.height_m = float(height_m)
        self.e_led_max = self.k_lx_per_lm * self.flux_lm  # 118.7 лк
        self.base_rng = np.random.default_rng(seed)
        self.noise_rng = np.random.default_rng(seed + 7)
        self.tex_rng = np.random.default_rng(seed + 3)
        self.tex = 1.0 + 0.04 * self.tex_rng.normal(0.0, 1.0, (HEIGHT, WIDTH))
        self.pigs = [dict(p) for p in PIGS]
        self._build_reflectance()
        self._build_daylight_profiles()
        self._build_falloff()
        self._build_gt()
        # уровни по умолчанию воспроизводят прежние сценарии стенда
        self.set_daylight(20.0 if scenario == 'weak_uniform' else 150.0)

    # ---------------------------------------------------------- геометрия

    def _pig_mask(self, pig):
        yy, xx = np.mgrid[0:HEIGHT, 0:WIDTH]
        ca = np.cos(pig['angle'])
        sa = np.sin(pig['angle'])
        xr = (xx - pig['cx']) * ca + (yy - pig['cy']) * sa
        yr = -(xx - pig['cx']) * sa + (yy - pig['cy']) * ca
        return (xr / pig['rx']) ** 2 + (yr / pig['ry']) ** 2 <= 1.0

    def pig_polygon(self, pig):
        t = np.linspace(0.0, 2.0 * np.pi, 25, endpoint=False)
        ca = np.cos(pig['angle'])
        sa = np.sin(pig['angle'])
        xs = pig['cx'] + pig['rx'] * np.cos(t) * ca - pig['ry'] * np.sin(t) * sa
        ys = pig['cy'] + pig['rx'] * np.cos(t) * sa + pig['ry'] * np.sin(t) * ca
        return [[float(x), float(y)] for x, y in zip(xs, ys)]

    def _build_reflectance(self):
        '''Карта коэффициентов отражения по каналам (H, W, 3).'''
        tex = self.tex
        rho = np.repeat(RHO_FLOOR[None, None, :], HEIGHT, axis=0)
        rho = np.repeat(rho, WIDTH, axis=1) * tex[:, :, None]
        for pig in self.pigs:
            m = self._pig_mask(pig)[:, :, None]
            rho = np.where(m, RHO_PIG[None, None, :], rho)
        # стены по периметру
        rho[:22, :, :] = RHO_WALL[None, None, :]
        rho[-22:, :, :] = RHO_WALL[None, None, :]
        rho[:, :22, :] = RHO_WALL[None, None, :]
        rho[:, -22:, :] = RHO_WALL[None, None, :]
        # окно в левой стене (яркое в неравномерном сценарии)
        rho[62:182, 8:22, :] = RHO_WINDOW[None, None, :]
        # ограждения: верхняя перекладина и правая перекладина
        rho[46:58, 40:604, :] = RHO_FENCE[None, None, :]
        rho[110:434, 610:620, :] = RHO_FENCE[None, None, :]
        for px, py in FENCE_POSTS:
            rho[py - 20:py + 8, px - 4:px + 4, :] = RHO_FENCE[None, None, :]
        self.rho = np.clip(rho, 0.05, 1.0)

    def _build_daylight_profiles(self):
        '''Пространственные профили естественного света (максимум = 1).'''
        yy, xx = np.mgrid[0:HEIGHT, 0:WIDTH]
        self.profile_weak = np.ones((HEIGHT, WIDTH), dtype=np.float64)
        spot = np.exp(-((xx - 150.0) ** 2) / (2.0 * 85.0 ** 2)
                      - ((yy - 140.0) ** 2) / (2.0 * 130.0 ** 2))
        self.profile_nonuni = 0.03 + 0.97 * spot / float(spot.max())

    def set_daylight(self, lux):
        '''Задать уровень естественного света, лк (время суток/облачность).'''
        self.daylight_lux = float(lux)
        prof = self.profile_weak if self.scenario == 'weak_uniform' else self.profile_nonuni
        self.ambient = float(lux) * prof

    def set_flux(self, lumens):
        '''Задать максимальный световой поток светильника, лм (модель LED).'''
        self.flux_lm = float(lumens)
        self.e_led_max = self.k_lx_per_lm * self.flux_lm

    def _build_falloff(self):
        '''Нормированный cos^4-профиль кольцевого светильника (1 в центре).'''
        yy, xx = np.mgrid[0:HEIGHT, 0:WIDTH]
        r_m = np.sqrt((xx - WIDTH / 2.0) ** 2 + (yy - HEIGHT / 2.0) ** 2) * PIXEL_SCALE_M
        h = self.height_m
        cos_theta = h / np.sqrt(h * h + r_m * r_m)
        self.falloff = cos_theta ** 4

    def _build_gt(self):
        '''Эталонные маски, полигоны, рамки.'''
        self.gt_masks = []
        for pig in self.pigs:
            mask = self._pig_mask(pig)
            self.gt_masks.append({
                'id': pig['id'], 'label': 'pig', 'mask': mask,
                'bbox': bbox_of(mask), 'polygon': self.pig_polygon(pig),
            })

    # --------------------------------------------------- движение свиней

    def step_motion(self, dt):
        '''Перемещение свиней по станку, секунды (сценарная модель движения).'''
        if not hasattr(self, 'pig_headings'):
            self.pig_headings = [float(self.base_rng.uniform(0.0, 2.0 * np.pi)) for _ in self.pigs]
            self.pig_speeds = [float(self.base_rng.uniform(20.0, 55.0)) for _ in self.pigs]  # px/с
            self.pig_pause = [0 for _ in self.pigs]
        for i, pig in enumerate(self.pigs):
            if self.pig_pause[i] > 0:
                self.pig_pause[i] -= 1
                continue
            if self.base_rng.random() < 0.02:
                self.pig_pause[i] = int(self.base_rng.integers(3, 10))
                continue
            self.pig_headings[i] += float(self.base_rng.normal(0.0, 0.25))
            v = self.pig_speeds[i]
            pig['cx'] += v * np.cos(self.pig_headings[i]) * dt
            pig['cy'] += v * np.sin(self.pig_headings[i]) * dt
            if pig['cx'] < 55.0 or pig['cx'] > 585.0:
                self.pig_headings[i] = np.pi - self.pig_headings[i]
                pig['cx'] = float(np.clip(pig['cx'], 55.0, 585.0))
            if pig['cy'] < 60.0 or pig['cy'] > 400.0:
                self.pig_headings[i] = -self.pig_headings[i]
                pig['cy'] = float(np.clip(pig['cy'], 60.0, 400.0))
        self._build_reflectance()
        self._build_gt()

    # ------------------------------------------------------------ физика

    def illuminance(self, u):
        '''E(x,y) = ambient(x,y) + u * E_led_max * falloff(x,y), лк.'''
        return self.ambient + float(u) * self.e_led_max * self.falloff

    def illuminance_in_masks(self, u):
        '''Средняя освещённость в каждой эталонной маске, лк.'''
        e_map = self.illuminance(u)
        return {m['id']: float(e_map[m['mask']].mean()) for m in self.gt_masks}

    def render(self, u):
        '''Синтез RGB-кадра uint8 (H, W, 3) при интенсивности u.'''
        e_map = self.illuminance(u)
        img = np.zeros((HEIGHT, WIDTH, 3), dtype=np.float64)
        for c in range(3):
            lin = e_map * self.rho[:, :, c] * SPECTRUM[c] / EXPOSURE_REF
            lin = np.clip(lin, 0.0, 2.0)
            dn = 255.0 * lin ** GAMMA
            dn = dn + self.noise_rng.normal(0.0, 2.5 + 0.02 * dn)
            img[:, :, c] = dn
        # блики на ограждениях при включённой подсветке
        if u > 0.05:
            yy, xx = np.mgrid[0:HEIGHT, 0:WIDTH]
            for px, py in GLINT_POINTS:
                g = 150.0 * u * np.exp(-((xx - px) ** 2 + (yy - py) ** 2) / (2.0 * 5.0 ** 2))
                img += g[:, :, None]
        return np.clip(img, 0.0, 255.0).astype(np.uint8)

    # --------------------------------------------------- сохранение файлов

    def gt_objects(self):
        return [{'id': m['id'], 'label': m['label'], 'bbox': m['bbox'],
                 'polygon': m['polygon']} for m in self.gt_masks]

    def save_frame(self, path):
        path = pathlib.Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        mpimg.imsave(str(path), self.render(self._last_u if hasattr(self, '_last_u') else 0.0))


def write_annotation(path, frame_id, series_id, objects, extra=None):
    '''Запись JSON разметки или обнаружений.'''
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {'frame_id': frame_id, 'series': series_id, 'objects': objects}
    if extra:
        data.update(extra)
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)


def match_detections(gt_boxes, det_boxes, iou_threshold=0.5):
    '''Сопоставление разметки и обнаружений: попарный IoU рамок, порог
    0.5, соответствие взаимно однозначное (жадное по убыванию IoU).
    Возвращает (tp, fp, fn, пары).'''
    def iou(a, b):
        ax0, ay0, ax1, ay1 = a
        bx0, by0, bx1, by1 = b
        ix0, iy0 = max(ax0, bx0), max(ay0, by0)
        ix1, iy1 = min(ax1, bx1), min(ay1, by1)
        inter = max(0, ix1 - ix0) * max(0, iy1 - iy0)
        area_a = max(0, ax1 - ax0) * max(0, ay1 - ay0)
        area_b = max(0, bx1 - bx0) * max(0, by1 - by0)
        union = area_a + area_b - inter
        return inter / union if union > 0 else 0.0
    pairs = []
    for gi, gb in enumerate(gt_boxes):
        for di, db in enumerate(det_boxes):
            v = iou(gb, db)
            if v >= iou_threshold:
                pairs.append((v, gi, di))
    pairs.sort(reverse=True, key=lambda p: p[0])
    used_g = set()
    used_d = set()
    matched = []
    for v, gi, di in pairs:
        if gi in used_g or di in used_d:
            continue
        used_g.add(gi)
        used_d.add(di)
        matched.append((gi, di, v))
    tp = len(matched)
    fp = len(det_boxes) - len(used_d)
    fn = len(gt_boxes) - len(used_g)
    return tp, fp, fn, matched


def self_test_simulator():
    '''Самопроверка симулятора.'''
    for scenario in ('weak_uniform', 'nonuniform'):
        scene = PigScene(scenario, seed=20261223)
        frame = scene.render(0.0)
        assert frame.shape == (480, 640, 3) and frame.dtype == np.uint8
        assert np.isfinite(frame).all()
        e0 = scene.illuminance_in_masks(0.0)
        e7 = scene.illuminance_in_masks(0.7)
        for key in e0:
            assert e7[key] > e0[key], key  # лампа добавляет свет
        if scenario == 'weak_uniform':
            assert abs(scene.ambient.mean() - 20.0) < 1e-9
        else:
            assert scene.ambient.min() >= 4.99 and scene.ambient.max() > 140
    # falloff нормирован: максимум в центре = 1
    scene = PigScene('weak_uniform', seed=20261223)
    assert abs(scene.falloff[HEIGHT // 2, WIDTH // 2] - 1.0) < 1e-12
    assert scene.falloff.max() <= 1.0 + 1e-12
    # сопоставление: точные совпадения и явные промахи
    boxes = [[10, 10, 60, 40], [100, 100, 150, 130]]
    tp, fp, fn, _ = match_detections(boxes, [boxes[0], [300, 300, 320, 320]])
    assert (tp, fp, fn) == (1, 1, 1)
    tp2, fp2, fn2, _ = match_detections(boxes, [boxes[0], boxes[1]])
    assert (tp2, fp2, fn2) == (2, 0, 0)
    return {'сцены': '2/2 OK', 'falloff': 'нормировка OK',
            'сопоставление IoU': '1-1 OK'}