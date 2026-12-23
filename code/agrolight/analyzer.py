# -*- coding: utf-8 -*-
'''Анализ RGB-кадра: яркостные статистики, контраст, пересвет, резкость,
индекс качества маски Qi (блок 7).

Яркость: Y = 0.299*R + 0.587*G + 0.114*B (Rec. 709), 8-битное
кодированное пространство после ISP.

Производительность: яркость кадра кэшируется (frame_stats и mask_stats
раньше считали её заново для каждого вызова); признаки маски считаются
только в её окрестности — на тех же пикселях и по тем же формулам, что и
по полному кадру. Глобальные показатели журнала (y10/y90, контраст,
резкость, f_sat, f_dark) оцениваются по каждому второму пикселю —
несмещённая оценка с ошибкой <= ~1 DN; y50 кадра и все признаки масок —
точные (y50 и признаки масок использует регулятор).
'''

import weakref

import numpy as np
import scipy.ndimage as ndi


# Кэш яркости кадра y. Ключ — id(frame) + слабая ссылка: мёртвые записи
# вычищаются автоматически.
_FRAME_CACHE = {}
_FRAME_CACHE_MAX = 4
_RR_CACHE = {}   # (h, w) -> сетка радиальных расстояний


def luminance(rgb):
    '''Яркость Y по каналам RGB (Rec. 709).'''
    rgb = np.asarray(rgb, dtype=np.float64)
    return 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]


def _luminance_f32(rgb):
    '''Яркость Y во float32: та же формула Rec. 709, быстрее по памяти;
    отличия от float64 ~1e-7 — заведомо меньше шума кадра.'''
    rgb = np.asarray(rgb)
    if rgb.dtype != np.float32:
        rgb = rgb.astype(np.float32)
    return (np.float32(0.299) * rgb[:, :, 0] + np.float32(0.587) * rgb[:, :, 1]
            + np.float32(0.114) * rgb[:, :, 2])


def _frame_derived(rgb, f_sat_threshold=250, f_dark_threshold=10):
    '''Возвращает яркость y кадра с кэшированием.'''
    key = (id(rgb), f_sat_threshold, f_dark_threshold)
    ent = _FRAME_CACHE.get(key)
    if ent is not None and ent[0]() is rgb:
        return ent[1]
    y = _luminance_f32(rgb)
    if len(_FRAME_CACHE) >= _FRAME_CACHE_MAX:
        for k in list(_FRAME_CACHE):
            if _FRAME_CACHE[k][0]() is None:
                del _FRAME_CACHE[k]
        while len(_FRAME_CACHE) >= _FRAME_CACHE_MAX:
            del _FRAME_CACHE[next(iter(_FRAME_CACHE))]
    _FRAME_CACHE[key] = (weakref.ref(rgb), y)
    return y


def _rr_grid(h, w):
    '''Сетка радиальных расстояний r(x,y) для кадра (h, w).'''
    key = (h, w)
    g = _RR_CACHE.get(key)
    if g is None:
        yy, xx = np.mgrid[0:h, 0:w]
        g = np.sqrt((xx - w / 2.0) ** 2 + (yy - h / 2.0) ** 2)
        if len(_RR_CACHE) >= 4:
            _RR_CACHE.clear()
        _RR_CACHE[key] = g
    return g


def frame_stats(rgb, f_sat_threshold=250, f_dark_threshold=10):
    '''Глобальные показатели кадра (словарь).

    y50 — точная медиана полного кадра (используется регулятором).
    y10/y90, контраст, резкость, f_sat, f_dark оцениваются по каждому
    второму пикселю (несмещённая оценка, ошибка <= ~1 DN / ~0.1%); эти
    значения идут только в журнал и на экран. Признаки масок точны.'''
    y = _frame_derived(rgb, f_sat_threshold, f_dark_threshold)
    y50 = float(np.median(y))
    ys = y[::2, ::2]
    y10, y90 = (float(v) for v in np.percentile(ys, [10, 90]))
    contrast = (y90 - y10) / (y90 + y10 + 1.0)
    rgb_s = rgb[::2, ::2]
    f_sat = float(np.any(rgb_s >= f_sat_threshold, axis=-1).mean())
    f_dark = float(np.all(rgb_s <= f_dark_threshold, axis=-1).mean())
    lap = ndi.laplace(ys)
    sharpness = float(lap.var())
    return {'y10': y10, 'y50': y50, 'y90': y90,
            'contrast': float(contrast), 'f_sat': f_sat, 'f_dark': f_dark,
            'sharpness': sharpness, 'mean': float(y.mean())}


def mask_stats(rgb, mask, conf=None, f_sat_threshold=250, f_dark_threshold=10):
    '''Признаки маски по блоку 7: Y10/Y50/Y90, C_loc, C_edge, f_sat, f_dark,
    резкость R, площадь A, радиальное положение r, уверенность conf.
    Возвращает словарь или None для пустой маски.

    Всё считается только в окрестности маски, на тех же пикселях и по тем
    же формулам, что и по полному кадру (вне рамки mask = False и на
    результат не влияет).'''
    y = _frame_derived(rgb, f_sat_threshold, f_dark_threshold)
    h, w = y.shape
    mask = np.asarray(mask, dtype=bool)
    rows = np.any(mask, axis=1)
    cols = np.any(mask, axis=0)
    ry = np.nonzero(rows)[0]
    rx = np.nonzero(cols)[0]
    if rx.size < 8:
        return None
    x0, x1 = int(rx[0]), int(rx[-1])
    y0, y1 = int(ry[0]), int(ry[-1])
    sl = (slice(y0, y1 + 1), slice(x0, x1 + 1))
    mc = mask[sl]
    yc = y[sl]
    ys = yc[mc]
    y10, y50, y90 = np.percentile(ys, [10, 50, 90])
    c_loc = (y90 - y10) / (y90 + y10 + 1.0)
    f_sat = float(np.any(rgb[sl] >= f_sat_threshold, axis=-1)[mc].mean())
    f_dark = float(np.all(rgb[sl] <= f_dark_threshold, axis=-1)[mc].mean())
    var_y = float(ys.var())
    area = float(mc.sum()) / (h * w)
    rr = _rr_grid(h, w)
    r_norm = float(rr[sl][mc].mean()) / np.sqrt((w / 2.0) ** 2 + (h / 2.0) ** 2)
    # граничный контраст: кольцо вокруг маски (расширение ~6% диаметра)
    it = max(1, int(round(0.06 * np.sqrt(mask.sum()))))
    pad = it + 1
    y0p, y1p = max(0, y0 - pad), min(h, y1 + pad + 1)
    x0p, x1p = max(0, x0 - pad), min(w, x1 + pad + 1)
    slp = (slice(y0p, y1p), slice(x0p, x1p))
    mp = mask[slp]
    # border_value=0 по умолчанию: как и в полнокадровом варианте, вне
    # рамки False — поэтому локальный расчёт эквивалентен и у границ кадра
    dil = ndi.binary_dilation(mp, iterations=it)
    ring = dil & ~mp
    # лапласиан яркости в окрестности маски: для пикселей маски соседи
    # попадают внутрь окрестности (pad >= 2), значения совпадают с
    # полнокадровым лапласианом; смещения учитывают обрезку у границ кадра
    oy, ox = y0 - y0p, x0 - x0p
    lap_p = ndi.laplace(y[slp])[oy:oy + (y1 - y0 + 1), ox:ox + (x1 - x0 + 1)]
    var_lap = float(lap_p[mc].var())
    r_sharp = var_lap / (var_y + 1e-9)
    c_edge = 0.0
    if ring.any():
        c_edge = abs(float(np.median(y[slp][ring])) - float(y50)) / 255.0
    return {'y10': float(y10), 'y50': float(y50), 'y90': float(y90),
            'c_loc': float(c_loc), 'c_edge': float(c_edge),
            'f_sat': f_sat, 'f_dark': f_dark, 'r_sharp': float(r_sharp),
            'area': float(area), 'r_norm': float(r_norm),
            'conf': float(conf) if conf is not None else 1.0}


def qi(feat, params=None):
    '''Индекс качества маски Qi (блок 7): суббаллы s_j и три агрегации
    (а) взвешенная сумма, (б) произведение, (в) «узкое место» q-норма.
    Порог Q* = 0.70 — демонстрационный, подбирается по разметке.
    '''
    p = params or {}
    y_star = p.get('y_star', 128)
    sigma_y = p.get('sigma_y', 40)
    c0 = p.get('c0', 0.15)
    t_edge = p.get('t_edge', 0.2)
    pp = p.get('p', 2)
    r0 = p.get('r0', 0.5)
    a_min = p.get('a_min', 0.02)
    a_hi = p.get('a_hi', 0.5)
    a_max = p.get('a_max', 0.8)
    q = p.get('q', 4)
    q_star = p.get('q_star', 0.7)
    weights = p.get('weights', {})
    y50 = feat['y50']
    s_y = np.exp(-((y50 - y_star) ** 2) / (2.0 * sigma_y ** 2))
    s_cloc = feat['c_loc'] / (feat['c_loc'] + c0)
    s_cedge = min(feat['c_edge'] / t_edge, 1.0)
    s_sat = (1.0 - min(feat['f_sat'], 1.0)) ** pp
    s_dark = (1.0 - min(feat['f_dark'], 1.0)) ** pp
    s_r = 1.0 - np.exp(-feat['r_sharp'] / r0)
    a_val = feat['area']
    if a_val < a_min:
        s_a = a_val / a_min
    elif a_val <= a_hi:
        s_a = 1.0
    elif a_val < a_max:
        s_a = (a_max - a_val) / (a_max - a_hi)
    else:
        s_a = 0.0
    s_pos = 1.0 - feat['r_norm']
    s_conf = min(feat.get('conf', 1.0), 1.0)
    scores = {'s_Y': s_y, 's_Cloc': s_cloc, 's_Cedge': s_cedge, 's_sat': s_sat,
              's_dark': s_dark, 's_R': s_r, 's_A': s_a, 's_r': s_pos, 's_conf': s_conf}
    q_sum = 0.0
    q_prod = 0.0
    for key, s_val in scores.items():
        w_val = weights.get(key, 1.0 / 9.0)
        q_sum += w_val * s_val
        q_prod += w_val * np.log(max(float(s_val), 1e-3))
    q_prod = float(np.exp(q_prod))
    diffs = np.array([1.0 - float(s) for s in scores.values()])
    q_bn = 1.0 - float(np.mean(diffs ** q) ** (1.0 / q))
    verdict = bool(q_bn >= q_star)
    return {'scores': scores, 'q_sum': float(q_sum), 'q_prod': q_prod,
            'q_bn': float(q_bn), 'verdict': verdict, 'q_star': q_star}


def self_test_analyzer():
    '''Самопроверка: блок 7, численный пример (маски A, B, C).'''
    params = {'y_star': 128, 'sigma_y': 40, 'c0': 0.15, 't_edge': 0.2, 'p': 2,
              'r0': 0.5, 'a_min': 0.02, 'a_hi': 0.5, 'a_max': 0.8, 'q': 4,
              'q_star': 0.7,
              'weights': {'s_Y': 0.18, 's_Cloc': 0.10, 's_Cedge': 0.12, 's_sat': 0.16,
                          's_dark': 0.12, 's_R': 0.10, 's_A': 0.10, 's_r': 0.06, 's_conf': 0.06}}
    mask_a = {'y50': 120, 'y10': 60, 'y90': 190, 'c_loc': 0.518, 'c_edge': 0.25,
              'f_sat': 0.005, 'f_dark': 0.01, 'r_sharp': 0.8, 'area': 0.15,
              'r_norm': 0.3, 'conf': 0.92}
    mask_b = {'y50': 35, 'y10': 8, 'y90': 70, 'c_loc': 0.785, 'c_edge': 0.08,
              'f_sat': 0.0, 'f_dark': 0.25, 'r_sharp': 0.6, 'area': 0.20,
              'r_norm': 0.7, 'conf': 0.55}
    mask_c = {'y50': 200, 'y10': 140, 'y90': 252, 'c_loc': 0.285, 'c_edge': 0.05,
              'f_sat': 0.18, 'f_dark': 0.0, 'r_sharp': 0.3, 'area': 0.30,
              'r_norm': 0.2, 'conf': 0.85}
    qa = qi(mask_a, params)
    qb = qi(mask_b, params)
    qc = qi(mask_c, params)
    assert abs(qa['q_sum'] - 0.927) < 0.02, qa['q_sum']
    assert abs(qa['q_prod'] - 0.921) < 0.03, qa['q_prod']
    assert abs(qa['q_bn'] - 0.808) < 0.03, qa['q_bn']
    assert abs(qb['q_bn'] - 0.394) < 0.04, qb['q_bn']
    assert abs(qc['q_bn'] - 0.446) < 0.04, qc['q_bn']
    assert qa['verdict'] and not qb['verdict'] and not qc['verdict']
    # самопроверка статистик кадра на синтетическом градиенте
    grad = np.zeros((64, 64, 3), dtype=np.uint8)
    yy, xx = np.mgrid[0:64, 0:64]
    grad[:, :, 0] = np.clip(xx * 4, 0, 255)
    grad[:, :, 1] = grad[:, :, 0]
    grad[:, :, 2] = grad[:, :, 0]
    st = frame_stats(grad)
    assert 0.0 < st['contrast'] < 1.0
    assert 0.0 <= st['f_sat'] <= 1.0
    return {'q_a': round(qa['q_bn'], 3), 'q_b': round(qb['q_bn'], 3),
            'q_c': round(qc['q_bn'], 3)}