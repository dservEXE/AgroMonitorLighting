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


WIDTH = 640
HEIGHT = 480
PIXEL_SCALE_M = 0.01        # 1 пиксель = 1 см
GAMMA = 0.45
EXPOSURE_REF = 160.0        # E_ref * ро_ref (сценарная точка экспозиции)
SPECTRUM = np.array([1.0, 0.84, 0.70])   # тёплый спектр: R > G > B
SPECTRUM32 = SPECTRUM.astype(np.float32)
EXPOSURE_REF32 = np.float32(EXPOSURE_REF)
SPECTRUM_REF32 = SPECTRUM32 / EXPOSURE_REF32   # спектр / экспозиция (сложено)
RHO_FLOOR = np.array([0.31, 0.30, 0.28])  # бетон
RHO_PIG = np.array([0.55, 0.47, 0.40])    # светлая кожа свиньи
RHO_FENCE = np.array([0.34, 0.33, 0.30])  # металл ограждения
RHO_WALL = np.array([0.22, 0.22, 0.20])   # стены
RHO_WINDOW = np.array([0.75, 0.78, 0.80]) # проём окна
RHO_FLOOR32 = RHO_FLOOR.astype(np.float32)

# Табличная гамма-кривая (та же функция DN = 255*lin^0.45, дискретизированная
# с шагом 2.5/16383 по lin): срезы/поиск по таблице быстрее pow на 921к точек,
# ошибка <= 0.05 DN (много меньше шума камеры sigma = 2.5 DN).
_GAMMA_LUT_N = 16384
_GAMMA_LUT_SPAN = 2.5                       # lin в [0, 2.5] (физика: <= 2.31)
_GAMMA_LUT_STEP = np.float32((_GAMMA_LUT_N - 1) / _GAMMA_LUT_SPAN)
_GAMMA_LUT = (255.0 * (np.linspace(0.0, _GAMMA_LUT_SPAN, _GAMMA_LUT_N,
                                   dtype=np.float64) ** GAMMA)).astype(np.float32)
_SIGMA_LUT = (2.5 + 0.02 * _GAMMA_LUT).astype(np.float32)   # те же sigma(dn)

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
        self._yy, self._xx = np.mgrid[0:HEIGHT, 0:WIDTH]
        self.pigs = [dict(p) for p in PIGS]
        self._build_static_rho()
        self._build_reflectance()
        self._build_daylight_profiles()
        self._build_falloff()
        self._build_gt()
        # уровни по умолчанию воспроизводят прежние сценарии стенда
        self.set_daylight(20.0 if scenario == 'weak_uniform' else 150.0)

    # ---------------------------------------------------------- геометрия

    @staticmethod
    def _pig_box(pig, margin=2):
        '''Квадратная окрестность свиньи для локального расчёта маски:
        cx±(rx+ry+2), cy±(rx+ry+2), обрезанная по границам кадра.'''
        r = float(pig['rx']) + float(pig['ry']) + margin
        x0 = int(np.floor(pig['cx'] - r))
        x1 = int(np.ceil(pig['cx'] + r)) + 1
        y0 = int(np.floor(pig['cy'] - r))
        y1 = int(np.ceil(pig['cy'] + r)) + 1
        return (max(0, x0), max(0, y0), min(WIDTH, x1), min(HEIGHT, y1))

    def _pig_region(self, pig):
        '''Маска эллипса только в окрестности свиньи: (local, x0, y0, x1, y1).

        То же уравнение повёрнутого эллипса, что и раньше, но вычисляется
        на локальной сетке вместо полного кадра и во float32 вместо
        float64 (ускорение ~10-20x, точность границы — субликсельная).'''
        x0, y0, x1, y1 = self._pig_box(pig)
        xs = np.arange(x0, x1, dtype=np.float32)
        ys = np.arange(y0, y1, dtype=np.float32)
        ca = np.float32(np.cos(pig['angle']))
        sa = np.float32(np.sin(pig['angle']))
        cx = np.float32(pig['cx'])
        cy = np.float32(pig['cy'])
        rx = np.float32(pig['rx'])
        ry = np.float32(pig['ry'])
        dx = xs - cx
        dy = ys - cy
        xr = dx[None, :] * ca + dy[:, None] * sa
        yr = -dx[None, :] * sa + dy[:, None] * ca
        local = (xr / rx) ** 2 + (yr / ry) ** 2 <= np.float32(1.0)
        return local, x0, y0, x1, y1

    def _pig_mask(self, pig):
        '''Полная маска эллипса HxW (вставляется в нули через срезы).'''
        local, x0, y0, x1, y1 = self._pig_region(pig)
        mask = np.zeros((HEIGHT, WIDTH), dtype=bool)
        mask[y0:y1, x0:x1] = local
        return mask

    def pig_polygon(self, pig):
        t = np.linspace(0.0, 2.0 * np.pi, 25, endpoint=False)
        ca = np.cos(pig['angle'])
        sa = np.sin(pig['angle'])
        xs = pig['cx'] + pig['rx'] * np.cos(t) * ca - pig['ry'] * np.sin(t) * sa
        ys = pig['cy'] + pig['rx'] * np.cos(t) * sa + pig['ry'] * np.sin(t) * ca
        return [[float(x), float(y)] for x, y in zip(xs, ys)]

    def frame_masks(self):
        '''Эталонные маски в координатах кадра (для детектора и оверлея).'''
        return self.gt_masks


    def _build_static_rho(self):
        '''Статическая часть карты отражения: пол, текстура, стены, окно,
        ограждения. Считается один раз; свиньи накладываются поверх в
        _build_reflectance (они единственное, что меняется при движении).'''
        tex = self.tex.astype(np.float32)
        rho = np.repeat(RHO_FLOOR32[None, None, :], HEIGHT, axis=0)
        rho = np.repeat(rho, WIDTH, axis=1) * tex[:, :, None]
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
        self.rho_static = np.clip(rho, 0.05, 1.0)

    def _build_reflectance(self):
        '''Карта коэффициентов отражения по каналам (H, W, 3):
        статическая основа + эллипсы свиней только в их окрестностях.'''
        rho = self.rho_static.copy()
        for pig in self.pigs:
            local, x0, y0, x1, y1 = self._pig_region(pig)
            sub = rho[y0:y1, x0:x1]
            sub[local] = RHO_PIG
        self.rho = rho
        self.rho32 = rho

    def _build_daylight_profiles(self):
        '''Пространственные профили естественного света (максимум = 1).'''
        yy, xx = np.mgrid[0:HEIGHT, 0:WIDTH]
        self.profile_weak = np.ones((HEIGHT, WIDTH), dtype=np.float32)
        spot = np.exp(-((xx - 150.0) ** 2) / (2.0 * 85.0 ** 2)
                      - ((yy - 140.0) ** 2) / (2.0 * 130.0 ** 2))
        # тень 5 лк при максимуме 150 лк (см. шапку модуля): floor = 5/150
        floor = 5.0 / 150.0
        self.profile_nonuni = ((floor + (1.0 - floor) * spot / float(spot.max()))
                               .astype(np.float32))

    def set_daylight(self, lux):
        '''Задать уровень естественного света, лк (время суток/облачность).'''
        self.daylight_lux = float(lux)
        prof = self.profile_weak if self.scenario == 'weak_uniform' else self.profile_nonuni
        self.ambient = np.float32(lux) * prof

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
        self.falloff = (cos_theta ** 4).astype(np.float32)

    def _build_gt(self):
        '''Эталонные маски, полигоны, рамки.'''
        if not hasattr(self, '_gt_storage'):
            self._gt_storage = [np.zeros((HEIGHT, WIDTH), dtype=bool)
                                for _ in self.pigs]
            self.gt_masks = []
            for pig, store in zip(self.pigs, self._gt_storage):
                self.gt_masks.append({'id': pig['id'], 'label': 'pig',
                                      'mask': store, 'bbox': [0, 0, 0, 0],
                                      'polygon': self.pig_polygon(pig)})
        for pig, m in zip(self.pigs, self.gt_masks):
            local, x0, y0, x1, y1 = self._pig_region(pig)
            mask = m['mask']
            mask.fill(False)
            mask[y0:y1, x0:x1] = local
            ys, xs = np.nonzero(local)
            if xs.size:
                m['bbox'] = [int(x0 + xs.min()), int(y0 + ys.min()),
                             int(x0 + xs.max()), int(y0 + ys.max())]
            else:
                m['bbox'] = [0, 0, 0, 0]
            m['polygon'] = self.pig_polygon(pig)

    # --------------------------------------------------- движение свиней

    def step_motion(self, dt):
        '''Перемещение свиней по станку, секунды (сценарная модель движения).'''
        if not hasattr(self, 'pig_headings'):
            self.pig_headings = [float(self.base_rng.uniform(0.0, 2.0 * np.pi)) for _ in self.pigs]
            self.pig_speeds = [float(self.base_rng.uniform(20.0, 55.0)) for _ in self.pigs]  # px/с
            self.pig_pause = [0 for _ in self.pigs]
        for i, pig in enumerate(self.pigs):
            if pig.get('pose') == 'lie':
                continue   # лежачие свиньи не двигаются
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
        return self.ambient + np.float32(u) * np.float32(self.e_led_max) * self.falloff

    def illuminance_in_masks(self, u):
        '''Средняя освещённость в каждой эталонной маске, лк.'''
        e_map = self.illuminance(u)
        out = {}
        for m in self.gt_masks:
            x0, y0, x1, y1 = m['bbox']
            local = e_map[y0:y1 + 1, x0:x1 + 1][m['mask'][y0:y1 + 1, x0:x1 + 1]]
            out[m['id']] = float(local.mean())
        return out

    def render(self, u):
        '''Синтез RGB-кадра uint8 (H, W, 3) при интенсивности u.'''
        e_map = self.illuminance(u)
        e32 = e_map
        lin = e32[:, :, None] * self.rho32 * SPECTRUM_REF32[None, None, :]
        # DN = 255 * lin^0.45 через таблицу (lin >= 0 всегда, сверху физически
        # ограничена ~2.31 < 2.5); ошибка <= 0.05 DN — много меньше шума
        idx = (lin * _GAMMA_LUT_STEP + np.float32(0.5)).astype(np.uint32)
        idx = np.minimum(idx, _GAMMA_LUT_N - 1)
        dn = _GAMMA_LUT[idx]
        sigma = _SIGMA_LUT[idx]
        # шум камеры: гауссов, блоками 2x2 (неотличимо от попиксельного при
        # sigma ~ 3-7 DN, но генерация в 4 раза дешевле)
        n_blk = self.noise_rng.standard_normal((HEIGHT // 2, WIDTH // 2, 3),
                                               dtype=np.float32)
        noise = np.repeat(np.repeat(n_blk, 2, axis=0), 2, axis=1)
        dn = dn + noise * sigma
        img = dn
        # блики на ограждениях при включённой подсветке (только локальные пятна)
        if u > 0.05:
            for px, py in GLINT_POINTS:
                gx0 = max(0, px - 18)
                gx1 = min(WIDTH, px + 19)
                gy0 = max(0, py - 18)
                gy1 = min(HEIGHT, py + 19)
                g = 150.0 * u * np.exp(-((self._xx[gy0:gy1, gx0:gx1] - px) ** 2
                                         + (self._yy[gy0:gy1, gx0:gx1] - py) ** 2)
                                       / (2.0 * 5.0 ** 2))
                img[gy0:gy1, gx0:gx1] += g[:, :, None].astype(np.float32)
        return np.clip(img, 0.0, 255.0).astype(np.uint8)

    # --------------------------------------------------- сохранение файлов

    def gt_objects(self):
        return [{'id': m['id'], 'label': m['label'], 'bbox': m['bbox'],
                 'polygon': m['polygon']} for m in self.gt_masks]

    def save_frame(self, path):
        path = pathlib.Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        mpimg.imsave(str(path), self.render(self._last_u if hasattr(self, '_last_u') else 0.0))


# ======================================================================
# Большой вольер 24x12 м с движущейся камерой
# ======================================================================

MAP_WIDTH = 2400          # 24 м, масштаб 1 см/пиксель
MAP_HEIGHT = 1200         # 12 м
WINDOW_W = 640
CAM_PERIM_SPEED_PX_S = 8.0   # 8 см/с — медленный обход периметра вольера            # окно камеры
WINDOW_H = 480
CAM_SWEEP_S = 600.0           # полный проход камеры слева направо, с
CAM_WIGGLE_PERIOD_S = 60.0    # период виляния маршрута (змейка), с
CAM_WIGGLE_AMP = 40.0         # амплитуда виляния, px
BIG_PIG_COUNT = 12
RHO_TROUGH = np.array([0.26, 0.25, 0.23])    # кормушки (тёмный металл)

BIG_FENCE_POSTS = (
    [(x, 70) for x in range(60, MAP_WIDTH, 200)] +
    [(x, MAP_HEIGHT - 70) for x in range(60, MAP_WIDTH, 200)] +
    [(60, y) for y in range(70, MAP_HEIGHT, 220)] +
    [(MAP_WIDTH - 60, y) for y in range(70, MAP_HEIGHT, 220)])


class BigPenScene:
    '''Большой вольер 24x12 м (карта 2400x1200 px, 1 см/пикс): 12 свиней,
    движущаяся камера, освещение той же модели, что и стенд:

      E(x,y) = daylight(время суток) + u * E_led_max * falloff(x,y),

    где falloff — нормированный cos^4-профиль кольцевого светильника с
    центром под камерой (середина окна 640x480). Камера скользит по
    маршруту-змейке: продольная скорость <= ~4,4 см/с, поперечное
    виляние с периодом 60 с. render() возвращает вырез текущего окна,
    camera_rect() — левый верхний угол окна на карте.'''

    def __init__(self, seed=20261223, k_lx_per_lm=0.1187, flux_lm=1000.0,
                 height_m=2.0, n_pigs=BIG_PIG_COUNT):
        self.seed = seed
        self.k_lx_per_lm = float(k_lx_per_lm)
        self.flux_lm = float(flux_lm)
        self.height_m = float(height_m)
        self.e_led_max = self.k_lx_per_lm * self.flux_lm  # 118,7 лк
        self.base_rng = np.random.default_rng(seed)
        self.noise_rng = np.random.default_rng(seed + 7)
        self.tex_rng = np.random.default_rng(seed + 3)
        self.tex = 1.0 + 0.04 * self.tex_rng.normal(0.0, 1.0, (MAP_HEIGHT, MAP_WIDTH))
        self.pigs = self._make_pigs(int(n_pigs))
        self._build_static_rho()
        self._build_gt()
        # камера: маршрут-змейка по карте, центр окна — центр пятна света
        self.t_cam = 0.0
        self._cam_x0 = 40.0
        self._cam_y0 = MAP_HEIGHT / 2.0 - WINDOW_H / 2.0
        self._falloff_win = None
        self._falloff_rect = None
        self._falloff_cache = (None, None)
        self.set_daylight(20.0)

    # ---------------------------------------------------------- геометрия

    def _make_pigs(self, n):
        '''12 свиней, разнесённых по карте: шаблон PIGS циклически,
        сетка 4x3 с разбросом позиций.'''
        pigs = []
        for i in range(n):
            tpl = PIGS[i % len(PIGS)]
            col = i % 4
            row = i // 4
            cx = 280.0 + col * 560.0 + float(self.base_rng.uniform(-70.0, 70.0))
            cy = 220.0 + row * 380.0 + float(self.base_rng.uniform(-50.0, 50.0))
            # половина свиней всегда лежит: вытянутый эллипс, стоят на месте
            lie = i >= n // 2
            rx = tpl['rx'] * (1.9 if lie else 1.0)
            ry = tpl['ry'] * (0.55 if lie else 1.0)
            ang = float(self.base_rng.uniform(-0.15, 0.15)) if lie else tpl['angle']
            pigs.append({'id': 'pig_%d' % (i + 1), 'cx': cx, 'cy': cy,
                         'rx': rx, 'ry': ry, 'angle': ang,
                         'pose': 'lie' if lie else 'stand'})
        return pigs

    def _pig_region(self, pig):
        '''Локальная маска эллипса свиньи на карте: (local, x0, y0, x1, y1).'''
        r = float(pig['rx']) + float(pig['ry']) + 2
        x0 = max(0, int(np.floor(pig['cx'] - r)))
        x1 = min(MAP_WIDTH, int(np.ceil(pig['cx'] + r)) + 1)
        y0 = max(0, int(np.floor(pig['cy'] - r)))
        y1 = min(MAP_HEIGHT, int(np.ceil(pig['cy'] + r)) + 1)
        xs = np.arange(x0, x1, dtype=np.float32)
        ys = np.arange(y0, y1, dtype=np.float32)
        ca = np.float32(np.cos(pig['angle']))
        sa = np.float32(np.sin(pig['angle']))
        cx = np.float32(pig['cx'])
        cy = np.float32(pig['cy'])
        rx = np.float32(pig['rx'])
        ry = np.float32(pig['ry'])
        xr = (xs - cx)[None, :] * ca + (ys - cy)[:, None] * sa
        yr = -(xs - cx)[None, :] * sa + (ys - cy)[:, None] * ca
        local = (xr / rx) ** 2 + (yr / ry) ** 2 <= np.float32(1.0)
        return local, x0, y0, x1, y1

    def pig_polygon(self, pig):
        t = np.linspace(0.0, 2.0 * np.pi, 25, endpoint=False)
        ca = np.cos(pig['angle'])
        sa = np.sin(pig['angle'])
        xs = pig['cx'] + pig['rx'] * np.cos(t) * ca - pig['ry'] * np.sin(t) * sa
        ys = pig['cy'] + pig['rx'] * np.cos(t) * sa + pig['ry'] * np.sin(t) * ca
        return [[float(x), float(y)] for x, y in zip(xs, ys)]

    def _build_static_rho(self):
        '''Статическая карта отражения: пол с текстурой, ограждение по
        периметру, столбы, кормушки. Свиньи рисуются поверх в render().'''
        tex = self.tex.astype(np.float32)
        rho = np.repeat(RHO_FLOOR32[None, None, :], MAP_HEIGHT, axis=0)
        rho = np.repeat(rho, MAP_WIDTH, axis=1) * tex[:, :, None]
        rho[:24, :, :] = RHO_WALL[None, None, :]
        rho[-24:, :, :] = RHO_WALL[None, None, :]
        rho[:, :24, :] = RHO_WALL[None, None, :]
        rho[:, -24:, :] = RHO_WALL[None, None, :]
        rho[56:68, 40:MAP_WIDTH - 40, :] = RHO_FENCE[None, None, :]
        rho[MAP_HEIGHT - 68:MAP_HEIGHT - 56, 40:MAP_WIDTH - 40, :] = RHO_FENCE[None, None, :]
        rho[40:MAP_HEIGHT - 40, 56:68, :] = RHO_FENCE[None, None, :]
        rho[40:MAP_HEIGHT - 40, MAP_WIDTH - 68:MAP_WIDTH - 56, :] = RHO_FENCE[None, None, :]
        for px, py in BIG_FENCE_POSTS:
            rho[py - 22:py + 10, px - 5:px + 5, :] = RHO_FENCE[None, None, :]
        for tx, ty in ((600.0, 300.0), (1200.0, 900.0), (1800.0, 600.0)):
            x0, x1 = int(tx - 90), int(tx + 90)
            y0, y1 = int(ty - 40), int(ty + 40)
            yy, xx = np.mgrid[y0:y1, x0:x1]
            inside = ((xx - tx) / 90.0) ** 2 + ((yy - ty) / 40.0) ** 2 <= 1.0
            rho[y0:y1, x0:x1][inside] = RHO_TROUGH
        self.rho_static = np.clip(rho, 0.05, 1.0)

    def _build_gt(self):
        '''Эталонные маски (локальные регионы в координатах карты).'''
        self.gt_masks = []
        for pig in self.pigs:
            local, x0, y0, x1, y1 = self._pig_region(pig)
            self.gt_masks.append({'id': pig['id'], 'label': 'pig', 'mask': local,
                                  'bbox': [x0, y0, x1, y1],
                                  'polygon': self.pig_polygon(pig)})

    def frame_masks(self):
        '''Эталонные маски в координатах текущего окна камеры 640x480.'''
        x0, y0 = self.camera_rect()
        out = []
        for pig in self.pigs:
            r = float(pig['rx']) + float(pig['ry']) + 2
            bx0 = max(x0, int(np.floor(pig['cx'] - r)))
            bx1 = min(x0 + WINDOW_W, int(np.ceil(pig['cx'] + r)) + 1)
            by0 = max(y0, int(np.floor(pig['cy'] - r)))
            by1 = min(y0 + WINDOW_H, int(np.ceil(pig['cy'] + r)) + 1)
            if bx1 <= bx0 or by1 <= by0:
                continue   # свинья вне окна камеры
            xs = np.arange(bx0, bx1, dtype=np.float32)
            ys = np.arange(by0, by1, dtype=np.float32)
            ca = np.float32(np.cos(pig['angle']))
            sa = np.float32(np.sin(pig['angle']))
            cx = np.float32(pig['cx'])
            cy = np.float32(pig['cy'])
            rx = np.float32(pig['rx'])
            ry = np.float32(pig['ry'])
            xr = (xs - cx)[None, :] * ca + (ys - cy)[:, None] * sa
            yr = -(xs - cx)[None, :] * sa + (ys - cy)[:, None] * ca
            local = (xr / rx) ** 2 + (yr / ry) ** 2 <= np.float32(1.0)
            mask = np.zeros((WINDOW_H, WINDOW_W), dtype=bool)
            mask[by0 - y0:by1 - y0, bx0 - x0:bx1 - x0] = local
            out.append({'id': pig['id'], 'label': 'pig', 'mask': mask,
                        'bbox': [bx0 - x0, by0 - y0, bx1 - 1 - x0, by1 - 1 - y0],
                        'polygon': [[px - x0, py - y0] for px, py in self.pig_polygon(pig)]})
        return out

    # --------------------------------------------------- движение и камера

    def camera_step(self, dt):
        '''Маршрут камеры: плавный проход слева направо и обратно (змейка).
        Базовая продольная скорость <= ~4,4 см/с, поперечное виляние с
        периодом 60 с.'''
        self.t_cam += float(dt)
        sx = float(MAP_WIDTH - WINDOW_W)    # размах по x
        sy = float(MAP_HEIGHT - WINDOW_H)   # размах по y
        L = 2.0 * (sx + sy)
        d = (self.t_cam * CAM_PERIM_SPEED_PX_S) % L
        if d < sx:                                   # верхний край, слева направо
            self._cam_x0 = d
            self._cam_y0 = 0.0
        elif d < sx + sy:                            # правый край, вниз
            self._cam_x0 = sx
            self._cam_y0 = d - sx
        elif d < 2.0 * sx + sy:                      # нижний край, справа налево
            self._cam_x0 = sx - (d - sx - sy)
            self._cam_y0 = sy
        else:                                        # левый край, вверх
            self._cam_x0 = 0.0
            self._cam_y0 = sy - (d - 2.0 * sx - sy)

    def camera_rect(self):
        '''Левый верхний угол окна камеры на карте, px: (x0, y0).'''
        x0 = int(np.clip(np.floor(self._cam_x0), 0, MAP_WIDTH - WINDOW_W))
        y0 = int(np.clip(np.floor(self._cam_y0), 0, MAP_HEIGHT - WINDOW_H))
        return x0, y0

    def camera_point_m(self):
        '''Центр окна камеры в метрах на карте вольера.'''
        x0, y0 = self.camera_rect()
        return ((x0 + WINDOW_W / 2.0) * PIXEL_SCALE_M,
                (y0 + WINDOW_H / 2.0) * PIXEL_SCALE_M)

    def step_motion(self, dt):
        '''Движение свиней по карте (границы вольера) и камеры по маршруту.'''
        if not hasattr(self, 'pig_headings'):
            self.pig_headings = [float(self.base_rng.uniform(0.0, 2.0 * np.pi))
                                 for _ in self.pigs]
            self.pig_speeds = [float(self.base_rng.uniform(20.0, 55.0))
                               for _ in self.pigs]
            self.pig_pause = [0 for _ in self.pigs]
        for i, pig in enumerate(self.pigs):
            if pig.get('pose') == 'lie':
                continue   # лежачие свиньи не двигаются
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
            if pig['cx'] < 60.0 or pig['cx'] > MAP_WIDTH - 60.0:
                self.pig_headings[i] = np.pi - self.pig_headings[i]
                pig['cx'] = float(np.clip(pig['cx'], 60.0, MAP_WIDTH - 60.0))
            if pig['cy'] < 60.0 or pig['cy'] > MAP_HEIGHT - 60.0:
                self.pig_headings[i] = -self.pig_headings[i]
                pig['cy'] = float(np.clip(pig['cy'], 60.0, MAP_HEIGHT - 60.0))
        self.camera_step(dt)
        self._build_gt()

    # ------------------------------------------------------------ физика

    def set_daylight(self, lux):
        '''Естественная освещённость по времени суток/облачности, лк
        (равномерная по вольеру).'''
        self.daylight_lux = float(lux)

    def set_flux(self, lumens):
        '''Максимальный световой поток светильника, лм.'''
        self.flux_lm = float(lumens)
        self.e_led_max = self.k_lx_per_lm * self.flux_lm

    def _falloff_region(self, x0, y0, x1, y1):
        '''cos^4-профиль кольцевого светильника (1 в центре окна камеры)
        в регионе [x0:x1) x [y0:y1) карты.'''
        cx = self._cam_x0 + WINDOW_W / 2.0
        cy = self._cam_y0 + WINDOW_H / 2.0
        yy, xx = np.mgrid[y0:y1, x0:x1]
        r_m = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) * PIXEL_SCALE_M
        h = float(self.height_m)
        cos_theta = h / np.sqrt(h * h + r_m * r_m)
        return (cos_theta ** 4).astype(np.float32)

    def _falloff_window(self):
        '''Профиль подсветки в текущем окне камеры (кэш по положению).'''
        rect = self.camera_rect()
        if rect != self._falloff_rect or self._falloff_win is None:
            self._falloff_win = self._falloff_region(
                rect[0], rect[1], rect[0] + WINDOW_W, rect[1] + WINDOW_H)
            self._falloff_rect = rect
        return self._falloff_win

    def _mask_falloff_means(self):
        '''Средний falloff в каждой маске при текущем положении камеры
        (кэш по прямоугольнику окна; E = daylight + u*E_led_max*<falloff>
        считается затем мгновенно для любого u).'''
        rect = self.camera_rect()
        if self._falloff_cache[0] == rect:
            return self._falloff_cache[1]
        means = {}
        for m in self.gt_masks:
            x0, y0, x1, y1 = m['bbox']
            fall = self._falloff_region(x0, y0, x1, y1)
            means[m['id']] = float(fall[m['mask']].mean())
        self._falloff_cache = (rect, means)
        return means

    def illuminance(self, u):
        '''E(x,y) в текущем окне камеры (640x480), лк.'''
        fall = self._falloff_window()
        amb = np.full((WINDOW_H, WINDOW_W), np.float32(self.daylight_lux),
                      dtype=np.float32)
        return amb + np.float32(u) * np.float32(self.e_led_max) * fall

    def illuminance_in_masks(self, u):
        '''Средняя освещённость в каждой из 12 масок, лк.'''
        means = self._mask_falloff_means()
        uu = np.float32(u)
        e_max = np.float32(self.e_led_max)
        d = np.float32(self.daylight_lux)
        return {k: float(d + uu * e_max * np.float32(v)) for k, v in means.items()}

    # -------------------------------------------------------------- рендер

    def render(self, u):
        '''Вырез окна камеры 640x480 из карты, uint8.'''
        x0, y0 = self.camera_rect()
        e_map = self.illuminance(u)
        rho = self.rho_static[y0:y0 + WINDOW_H, x0:x0 + WINDOW_W].copy()
        # свиньи поверх статической карты (только видимые в окне)
        for pig in self.pigs:
            r = float(pig['rx']) + float(pig['ry']) + 2
            bx0 = max(x0, int(np.floor(pig['cx'] - r)))
            bx1 = min(x0 + WINDOW_W, int(np.ceil(pig['cx'] + r)) + 1)
            by0 = max(y0, int(np.floor(pig['cy'] - r)))
            by1 = min(y0 + WINDOW_H, int(np.ceil(pig['cy'] + r)) + 1)
            if bx1 <= bx0 or by1 <= by0:
                continue
            xs = np.arange(bx0, bx1, dtype=np.float32)
            ys = np.arange(by0, by1, dtype=np.float32)
            ca = np.float32(np.cos(pig['angle']))
            sa = np.float32(np.sin(pig['angle']))
            cx = np.float32(pig['cx'])
            cy = np.float32(pig['cy'])
            rx = np.float32(pig['rx'])
            ry = np.float32(pig['ry'])
            xr = (xs - cx)[None, :] * ca + (ys - cy)[:, None] * sa
            yr = -(xs - cx)[None, :] * sa + (ys - cy)[:, None] * ca
            local = (xr / rx) ** 2 + (yr / ry) ** 2 <= np.float32(1.0)
            rho[by0 - y0:by1 - y0, bx0 - x0:bx1 - x0][local] = RHO_PIG
        # оградка: затемнение поясов-рельсов и столбов (видно движение камеры по краю)
        yy_g = np.arange(y0, y0 + WINDOW_H, dtype=np.int32)
        xx_g = np.arange(x0, x0 + WINDOW_W, dtype=np.int32)
        fence = np.zeros((WINDOW_H, WINDOW_W), dtype=bool)
        for band in (56, 60, 64, 68):
            fence |= (yy_g[:, None] == band) | (yy_g[:, None] == MAP_HEIGHT - band - 1)
            fence |= (xx_g[None, :] == band) | (xx_g[None, :] == MAP_WIDTH - band - 1)
        for px in range(60, MAP_WIDTH, 200):
            fence |= ((xx_g[None, :] >= px - 4) & (xx_g[None, :] <= px + 4)
                      & (yy_g[:, None] >= 56) & (yy_g[:, None] <= 68))
            fence |= ((xx_g[None, :] >= px - 4) & (xx_g[None, :] <= px + 4)
                      & (yy_g[:, None] >= MAP_HEIGHT - 68) & (yy_g[:, None] <= MAP_HEIGHT - 56))
        for py in range(70, MAP_HEIGHT, 220):
            fence |= ((yy_g[:, None] >= py - 4) & (yy_g[:, None] <= py + 4)
                      & (xx_g[None, :] >= 56) & (xx_g[None, :] <= 68))
            fence |= ((yy_g[:, None] >= py - 4) & (yy_g[:, None] <= py + 4)
                      & (xx_g[None, :] >= MAP_WIDTH - 68) & (xx_g[None, :] <= MAP_WIDTH - 56))
        rho[fence] *= np.float32(0.55)
        lin = e_map[:, :, None] * rho * SPECTRUM_REF32[None, None, :]
        idx = (lin * _GAMMA_LUT_STEP + np.float32(0.5)).astype(np.uint32)
        idx = np.minimum(idx, _GAMMA_LUT_N - 1)
        dn = _GAMMA_LUT[idx]
        sigma = _SIGMA_LUT[idx]
        n_blk = self.noise_rng.standard_normal((WINDOW_H // 2, WINDOW_W // 2, 3),
                                               dtype=np.float32)
        noise = np.repeat(np.repeat(n_blk, 2, axis=0), 2, axis=1)
        dn = dn + noise * sigma
        img = dn
        if u > 0.05:
            for px, py in BIG_FENCE_POSTS:
                if not (x0 - 40 <= px <= x0 + WINDOW_W + 40 and
                        y0 - 40 <= py <= y0 + WINDOW_H + 40):
                    continue
                gx, gy = px - x0, py - y0
                gx0 = max(0, gx - 18)
                gx1 = max(gx0, min(WINDOW_W, gx + 19))
                gy0 = max(0, gy - 18)
                gy1 = max(gy0, min(WINDOW_H, gy + 19))
                if gx1 <= gx0 or gy1 <= gy0:
                    continue
                yy, xx = np.mgrid[gy0:gy1, gx0:gx1]
                g = 150.0 * u * np.exp(-((xx - gx) ** 2 + (yy - gy) ** 2)
                                       / (2.0 * 5.0 ** 2))
                img[gy0:gy1, gx0:gx1] += g[:, :, None].astype(np.float32)
        return np.clip(img, 0.0, 255.0).astype(np.uint8)

    # --------------------------------------------------- сохранение файлов

    def gt_objects(self):
        return [{'id': m['id'], 'label': m['label'], 'bbox': m['bbox'],
                 'polygon': m['polygon']} for m in self.gt_masks]

    def save_frame(self, path):
        path = pathlib.Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        mpimg.imsave(str(path), self.render(0.0))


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
    # большой вольер: 12 свиней, движущаяся камера, вырез окна 640x480
    pen = BigPenScene(seed=20261223)
    frame = pen.render(0.3)
    assert frame.shape == (480, 640, 3) and frame.dtype == np.uint8
    assert np.isfinite(frame).all()
    assert len(pen.pigs) == 12 and len(pen.gt_masks) == 12
    r0 = pen.camera_rect()
    for _ in range(30):
        pen.step_motion(0.05)
    r1 = pen.camera_rect()
    assert r1 != r0, 'камера вольера не движется: rect не изменился за 30 тактов'
    assert 0 <= r1[0] <= MAP_WIDTH - WINDOW_W and 0 <= r1[1] <= MAP_HEIGHT - WINDOW_H
    e_pen0 = pen.illuminance_in_masks(0.0)
    e_pen7 = pen.illuminance_in_masks(0.7)
    for key in e_pen0:
        assert e_pen7[key] > e_pen0[key], key
    fmasks = pen.frame_masks()
    assert fmasks, 'в окне камеры нет масок'
    for m in fmasks:
        assert 0 <= m['bbox'][0] < WINDOW_W and 0 <= m['bbox'][3] < WINDOW_H
        assert m['mask'].shape == (WINDOW_H, WINDOW_W)
    px, py = pen.camera_point_m()
    assert 0.0 <= px <= 24.0 and 0.0 <= py <= 12.0
    return {'сцены': '2/2 OK', 'falloff': 'нормировка OK',
            'сопоставление IoU': '1-1 OK',
            'вольер 24x12 м': '12 свиней, камера %s->%s за 30 тактов, окно 640x480 OK' % (r0, r1)}
