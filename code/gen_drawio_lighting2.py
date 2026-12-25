# -*- coding: utf-8 -*-
"""
Генерация рисунков 2.1-2.3 отчёта по подсветке АгроМонитор
(EFFI-RING + ESP32 + Raspberry Pi) в формате draw.io XML и PNG (ЧБ).

Выход (gost_report/figures/):
  Рис_2_1_Кадр_команды.drawio/.png  - кадр команды U+4 цифры+CR LF и примеры U0000/U0500/U1000
  Рис_2_2_Обмен_подсветкой.drawio/.png - временная диаграмма с осью t, мс; приём команды и потеря связи
  Рис_2_3_Структура_узла.drawio/.png   - структурная схема узла (ортогональные линии, без GND)

Техническая концепция:
  - TRIG EFFI-RING (M12) - дискретный вход включения: 0-3 В выкл, 3-5 В нестабильно, 10-24 В вкл;
  - яркость - ШИМ линии +24 В через P-MOSFET (коэфф. заполнения 0-1, ESP32 GPIO PWM);
  - ESP32 <-> Raspberry Pi 4: USB-Serial 115200, кадр 'U'+4 десятичные цифры (U0000..U1000)+CR+LF,
    ответ 'OK u=NNNN' - подтверждение ПРИЁМА команды и начала перехода;
  - переход яркости - полином пятой степени, длительность 3 с;
  - watchdog: нет команд > 2 с -> плавное гашение;
  - питание: АКБ -> предохранитель 2 А* -> DC-DC Mean Well DDR-30G-24 (24 В, 30 Вт, вход 9-36 В)
    -> P-MOSFET (ШИМ) -> EFFI-RING +24 В; отдельный GPIO ESP32 -> ключ уровня -> вход TRIG.

Стиль: Times New Roman, чёрные линии, без заливки. PNG: matplotlib, dpi=200,
ширина 1600 px; все подписи >= 12 pt в масштабе 100 % печати.
Скрипт также проверяет: PIL открывает PNG, drawio - валидный XML,
в PNG нет пересечений подписей (текст-текст, текст-линия, текст-граница блока).

Запуск: python3 code/gen_drawio_lighting2.py
"""
import html
import os
import sys
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIG = os.path.join(ROOT, 'gost_report', 'figures')
FONT = 'fontFamily=Times New Roman;fontColor=#000000;'
PX_W = 1600
DPI = 200


class D:
    """Мини-движок: rect/text/bracket/dot/line + рендер PNG (matplotlib)."""

    def __init__(s, name, w, h):
        s.name = name
        s.w = w
        s.h = h
        s.ops = []
        s.n = 2

    def id(s):
        s.n += 1
        return 'c%d' % s.n

    def rect(s, x, y, w, h, t='', fs=14, extra=''):
        s.ops.append(('rect', x, y, w, h, t, fs, extra))

    def text(s, x, y, w, h, t, fs=14, align='center', extra=''):
        s.ops.append(('text', x, y, w, h, t, fs, align, extra))

    def bracket(s, x, y, w, h=8):
        s.ops.append(('bracket', x, y, w, h))

    def dot(s, x, y, r=3):
        s.ops.append(('dot', x, y, r))

    def line(s, pts, start='none', end='none', dashed=False, label='', fs=12):
        s.ops.append(('line', list(pts), start, end, dashed, label, fs))

    # ---------- draw.io XML ----------
    def to_drawio(s):
        cells = []
        for op in s.ops:
            k = op[0]
            if k == 'rect':
                _, x, y, w, h, t, fs, extra = op
                st = ('rounded=0;whiteSpace=wrap;html=1;strokeColor=#000000;strokeWidth=1;'
                      'fillColor=none;align=center;verticalAlign=middle;' + FONT +
                      'fontSize=%d;' % fs + extra)
                cells.append(('v', s.id(), t, st, (x, y, w, h)))
            elif k == 'text':
                _, x, y, w, h, t, fs, align, extra = op
                st = ('text;html=1;strokeColor=none;fillColor=none;whiteSpace=wrap;'
                      'verticalAlign=middle;align=%s;' % align + FONT +
                      'fontSize=%d;' % fs + extra)
                cells.append(('v', s.id(), t, st, (x, y, w, h)))
            elif k == 'bracket':
                _, x, y, w, h = op
                st = 'shape=partialRectangle;whiteSpace=wrap;html=1;top=0;fillColor=none;strokeColor=#000000;'
                cells.append(('v', s.id(), '', st, (x, y, w, h)))
            elif k == 'dot':
                _, x, y, r = op
                st = 'ellipse;html=1;fillColor=#000000;strokeColor=#000000;'
                cells.append(('v', s.id(), '', st, (x - r, y - r, 2 * r, 2 * r)))
            else:  # line
                _, pts, start, end, dashed, label, fs = op
                st = ('endArrow=%s;startArrow=%s;html=1;rounded=0;strokeColor=#000000;'
                      'strokeWidth=1;endFill=1;startFill=1;' % (end, start) + FONT +
                      'fontSize=%d;' % fs + ('dashed=1;' if dashed else ''))
                cells.append(('e', s.id(), label, st, pts))
        x = ['<mxfile host="app.diagrams.net"><diagram name="%s" id="%s">'
             '<mxGraphModel dx="1000" dy="600" grid="1" gridSize="5" guides="1" '
             'tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" '
             'pageWidth="%d" pageHeight="%d" math="0" shadow="0"><root>'
             '<mxCell id="0"/><mxCell id="1" parent="0"/>' % (s.name, s.name, s.w, s.h)]
        for k, i, t, st, g in cells:
            t = html.escape(t, quote=True).replace('\n', '&lt;br&gt;')
            if k == 'v':
                x.append('<mxCell id="%s" value="%s" style="%s" vertex="1" parent="1">'
                         '<mxGeometry x="%g" y="%g" width="%g" height="%g" as="geometry"/>'
                         '</mxCell>' % (i, t, st, *g))
            else:
                p = g
                mid = ''.join('<mxPoint x="%g" y="%g"/>' % q for q in p[1:-1])
                x.append('<mxCell id="%s" value="%s" style="%s" edge="1" parent="1">'
                         '<mxGeometry relative="1" as="geometry">'
                         '<mxPoint x="%g" y="%g" as="sourcePoint"/>'
                         '<mxPoint x="%g" y="%g" as="targetPoint"/>%s'
                         '</mxGeometry></mxCell>' %
                         (i, t, st, p[0][0], p[0][1], p[-1][0], p[-1][1],
                          ('<Array as="points">' + mid + '</Array>') if mid else ''))
        x.append('</root></mxGraphModel></diagram></mxfile>')
        return ''.join(x)

    def save(s):
        path = os.path.join(FIG, s.name + '.drawio')
        with open(path, 'w', encoding='utf-8') as f:
            f.write(s.to_drawio())
        return path


def quintic(x0, y0, x1, y1, n=28):
    """Полином пятой степени (smoothstep 10t^3-15t^4+6t^5) как полилиния."""
    pts = []
    for i in range(n + 1):
        t = i / float(n)
        ss = 10 * t ** 3 - 15 * t ** 4 + 6 * t ** 5
        pts.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * ss))
    return pts


# ================= построение фигуры в matplotlib + сбор геометрии ==================
def build_figure(d, px_w=PX_W, dpi=DPI):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.font_manager as fm
    from matplotlib.patches import Rectangle, Circle

    tnr = '/System/Library/Fonts/Supplemental/Times New Roman.ttf'
    if os.path.exists(tnr):
        for p in (tnr, tnr.replace('.ttf', ' Italic.ttf'), tnr.replace('.ttf', ' Bold.ttf')):
            if os.path.exists(p):
                try:
                    fm.fontManager.addfont(p)
                except Exception:
                    pass

    w, h = d.w, d.h
    fig_w = px_w / float(dpi)
    fig_h = fig_w * h / float(w)
    fig = plt.figure(figsize=(fig_w, fig_h), dpi=dpi, facecolor='white')
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w)
    ax.set_ylim(h, 0)
    ax.axis('off')

    names = {f.name for f in fm.fontManager.ttflist}
    fam = 'serif'
    for cand in ('Times New Roman', 'Liberation Serif', 'Georgia', 'DejaVu Serif'):
        if cand in names:
            fam = cand
            break
    font_kw = dict(family=fam)

    def pt(fs):  # fontSize drawio -> pt при текущем масштабе печати
        return fs * (fig_w / w) * 72.0

    texts, rects, segs = [], [], []

    for op in d.ops:
        k = op[0]
        if k == 'rect':
            _, x, y, rw, rh, t, fs, extra = op
            ax.add_patch(Rectangle((x, y), rw, rh, fill=False, edgecolor='black',
                                   lw=1.0, linestyle='--' if 'dashed' in extra else '-'))
            rects.append((op, [(x, y), (x + rw, y), (x + rw, y + rh), (x, y + rh)]))
            if t:
                a = ax.text(x + rw / 2, y + rh / 2, t, ha='center', va='center',
                            fontsize=pt(fs), color='black', **font_kw)
                texts.append((op, a))
        elif k == 'text':
            _, x, y, tw, th, t, fs, align, extra = op
            ha = {'center': 'center', 'left': 'left', 'right': 'right'}.get(align, 'center')
            hx = x + tw / 2 if ha == 'center' else (x if ha == 'left' else x + tw)
            a = ax.text(hx, y + th / 2, t, ha=ha, va='center', fontsize=pt(fs),
                        color='black', **font_kw)
            texts.append((op, a))
        elif k == 'bracket':
            _, x, y, bw, bh = op
            for s_ in (((x, y), (x, y + bh)), ((x, y + bh), (x + bw, y + bh)),
                        ((x + bw, y + bh), (x + bw, y))):
                segs.append(s_)
            ax.plot([x, x], [y, y + bh], color='black', lw=1.0)
            ax.plot([x, x + bw], [y + bh, y + bh], color='black', lw=1.0)
            ax.plot([x + bw, x + bw], [y + bh, y], color='black', lw=1.0)
        elif k == 'dot':
            _, x, y, r = op
            ax.add_patch(Circle((x, y), r, facecolor='black', edgecolor='black'))
        else:  # line
            _, pts, start, end, dashed, label, fs = op
            ls = (0, (6, 4)) if dashed else '-'
            ax.plot([p[0] for p in pts], [p[1] for p in pts], color='black',
                    lw=1.0, linestyle=ls)
            for i in range(len(pts) - 1):
                segs.append((tuple(pts[i]), tuple(pts[i + 1])))
            def arrow(a, b):
                ax.annotate('', xy=(a[0], a[1]), xytext=(b[0], b[1]),
                            arrowprops=dict(arrowstyle='-|>', color='black', lw=1.0,
                                            linestyle=ls, shrinkA=0, shrinkB=0,
                                            mutation_scale=10))
            if end == 'block':
                arrow(pts[-1], pts[-2])
            if start == 'block':
                arrow(pts[0], pts[1])
    return fig, ax, texts, rects, segs


def render_png(d, px_w=PX_W, dpi=DPI):
    fig, ax, texts, rects, segs = build_figure(d, px_w, dpi)
    path = os.path.join(FIG, d.name + '.png')
    fig.savefig(path, dpi=dpi, facecolor='white')
    import matplotlib.pyplot as plt
    plt.close(fig)
    return path, (fig, ax, texts, rects, segs)


# ================= геометрическая проверка PNG ==================
def _seg_dist(p, q, r, s):
    """Минимальное расстояние между отрезками pq и rs."""
    def dpt(a, b):
        return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5
    def cross(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    def on_seg(a, b, c):
        return (min(a[0], b[0]) - 1e-9 <= c[0] <= max(a[0], b[0]) + 1e-9 and
                min(a[1], b[1]) - 1e-9 <= c[1] <= max(a[1], b[1]) + 1e-9)
    def seg_intersect(a, b, c, d):
        d1, d2 = cross(c, d, a), cross(c, d, b)
        d3, d4 = cross(a, b, c), cross(a, b, d)
        if ((d1 > 0 > d2 or d1 < 0 < d2) and (d3 > 0 > d4 or d3 < 0 < d4)):
            return True
        if abs(d1) < 1e-9 and on_seg(c, d, a):
            return True
        if abs(d2) < 1e-9 and on_seg(c, d, b):
            return True
        if abs(d3) < 1e-9 and on_seg(a, b, c):
            return True
        if abs(d4) < 1e-9 and on_seg(a, b, d):
            return True
        return False
    if seg_intersect(p, q, r, s):
        return 0.0
    return min(dpt(p, r), dpt(p, s), dpt(q, r), dpt(q, s))


def _bbox_seg_dist(bb, p, q):
    x0, y0, x1, y1 = bb
    return min(_seg_dist((x0, y0), (x1, y0), p, q), _seg_dist((x1, y0), (x1, y1), p, q),
               _seg_dist((x1, y1), (x0, y1), p, q), _seg_dist((x0, y1), (x0, y0), p, q))


def _bbox_intersect(b1, b2, eps):
    return not (b1[2] + eps <= b2[0] or b2[2] + eps <= b1[0] or
                b1[3] + eps <= b2[1] or b2[3] + eps <= b1[1])


def _point_in_poly(pt, poly):
    x, y = pt
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def check_figure(d, px_w=PX_W, dpi=DPI):
    """Проверка: подписи не пересекаются друг с другом, с линиями и границами блоков.
    Текст внутри блока (метка блока, импульс на дорожке) не проверяется на близость
    к линиям - линия дорожки/провод, входящий в блок, это нормально."""
    fig, ax, texts, rects, segs = build_figure(d, px_w, dpi)
    fig.canvas.draw()
    rend = fig.canvas.get_renderer()
    inv = ax.transData.inverted()
    k_px = px_w / float(d.w)  # px на единицу страницы
    eps = 0.75 / k_px          # ~0.75 px
    th = 1.6 / k_px            # ~1.6 px
    issues = []

    bboxes = []
    for op, a in texts:
        ext = a.get_window_extent(rend)
        c = [inv.transform(p) for p in ext.corners()]
        xs = [p[0] for p in c]
        ys = [p[1] for p in c]
        bb = (min(xs), min(ys), max(xs), max(ys))
        bboxes.append((op, a.get_text(), bb))

    def has_parent(bb):
        cx, cy = (bb[0] + bb[2]) / 2.0, (bb[1] + bb[3]) / 2.0
        return [pl for _, pl in rects if _point_in_poly((cx, cy), pl)]

    for op, txt, bb in bboxes:
        if bb[0] < -eps or bb[1] < -eps or bb[2] > d.w + eps or bb[3] > d.h + eps:
            issues.append('выход за страницу: %r bbox=%s' % (txt, tuple(round(v, 1) for v in bb)))

    for i in range(len(bboxes)):
        for j in range(i + 1, len(bboxes)):
            if _bbox_intersect(bboxes[i][2], bboxes[j][2], eps):
                issues.append('пересечение подписей: %r <-> %r' % (bboxes[i][1], bboxes[j][1]))

    for op, txt, bb in bboxes:
        if has_parent(bb):
            continue  # метка внутри блока/импульса
        for p, q in segs:
            if _bbox_seg_dist(bb, p, q) < th:
                issues.append('подпись у линии: %r (линия %s-%s)' % (txt, p, q))
                break

    for op, txt, bb in bboxes:
        parent = has_parent(bb)
        if parent:
            for pl in parent:
                x0 = min(p[0] for p in pl)
                x1 = max(p[0] for p in pl)
                y0 = min(p[1] for p in pl)
                y1 = max(p[1] for p in pl)
                if bb[0] < x0 - eps or bb[1] < y0 - eps or bb[2] > x1 + eps or bb[3] > y1 + eps:
                    issues.append('подпись не влезает в блок: %r bbox=%s блок=(%g,%g,%g,%g)'
                                  % (txt, tuple(round(v, 1) for v in bb), x0, y0, x1, y1))
        else:
            for _, pl in rects:
                for corner in ((bb[0], bb[1]), (bb[2], bb[1]), (bb[2], bb[3]), (bb[0], bb[3])):
                    if _point_in_poly(corner, pl):
                        issues.append('подпись заходит на блок: %r (блок %s)' % (txt, pl))
                        break

    import matplotlib.pyplot as plt
    plt.close(fig)
    return issues


# ================= Рисунок 2.1: кадр команды ==================
def fig21():
    d = D('Рис_2_1_Кадр_команды', 744, 376)
    labels = ["'U'\n(0x55)", "цифра 1\n('0'…'9')", "цифра 2\n('0'…'9')", "цифра 3\n('0'…'9')",
              "цифра 4\n('0'…'9')", 'CR\n(0x0D)', 'LF\n(0x0A)']
    x0, cw, cy = 60, 92, 84
    for i, t in enumerate(labels):
        d.text(x0 + i * cw, 58, cw, 20, str(i), 16)
        d.rect(x0 + i * cw, cy, cw, 44, t, 16)
    d.bracket(x0, 132, cw, 8)
    d.bracket(x0 + cw, 132, 4 * cw, 8)
    d.bracket(x0 + 5 * cw, 132, 2 * cw, 8)
    d.text(20, 144, 172, 20, 'Начало кадра (команда)', 16)
    d.text(216, 144, 240, 40, 'Значение — 4 десятичные цифры\n(0000…1000)', 16)
    d.text(540, 144, 144, 20, 'Конец кадра (CR LF)', 16)
    d.text(16, 184, 160, 22, 'Примеры кадров:', 16, 'left')
    rows = [['U', '0', '0', '0', '0'], ['U', '0', '5', '0', '0'], ['U', '1', '0', '0', '0']]
    for r, vals in enumerate(rows):
        ry = 214 + r * 34
        for i, v in enumerate(vals + ['CR', 'LF']):
            d.rect(x0 + i * cw, ry, cw, 28, v, 16)
    d.text(16, 322, 712, 40, 'Значение — 4 десятичные цифры 0000…1000, окончание CR LF, ASCII,\n'
           'без контрольной суммы; интерфейс USB-Serial, 115200 бод', 16)
    return d


# ================= Рисунок 2.2: временная диаграмма ==================
def fig22():
    d = D('Рис_2_2_Обмен_подсветкой', 800, 838)
    x0, s_, x1 = 240, 0.106, 770  # x(t) = 240 + 0.106*t (мс), 5000 мс -> 770
    def xt(t):
        return x0 + s_ * t
    t100, t2000, t3100, t5000 = xt(100), xt(2000), xt(3100), xt(5000)
    names = ['Raspberry Pi 4:\nкоманда (USB-Serial)', 'ESP32:\nответ',
             'TRIG, В\n(дискретный вход)', 'ШИМ линии +24 В\n(коэффициент заполнения)']

    def panel(ty, yn, title, title_w):
        d.text(16, ty, title_w, 22, title, 18)
        for i, nm in enumerate(names):
            d.text(16, yn[i] - 22, 220, 44, nm, 17, 'right')
            d.line([(x0, yn[i]), (x1, yn[i])])

    def axis(ay, alab):
        d.line([(x0, ay), (x1, ay)])
        for t in range(0, 5001, 500):
            d.line([(xt(t), ay), (xt(t), ay + 6)])
        for t in range(0, 5001, 1000):
            d.text(xt(t) - 25, alab, 50, 18, str(t), 17)
        d.text(16, alab, 50, 18, 't, мс', 17)

    # ---------- а) приём команды ----------
    ya = [64, 150, 246, 340]
    panel(4, ya, 'а) приём команды — плавное включение', 360)
    d.rect(x0, 51, 90, 26, 'U0500', 17)
    d.text(x0, 30, 112, 20, 'команда U0500', 17)
    d.rect(t100, 137, 110, 26, 'OK u=500', 17)
    d.line([(x0, 178), (t100, 178)], start='block', end='block')
    d.text(t100 + 4, 190, 60, 18, '≤ 100 мс', 17)
    d.text(t100 + 72, 166, 236, 34, 'подтверждение приёма команды\nи начала перехода', 17)
    # TRIG: 0-3 В -> 10-24 В в момент u > 0
    d.line([(x0, 246), (t100, 246)])
    d.line([(t100, 246), (t100, 222)])
    d.line([(t100, 222), (x1, 222)])
    d.text(t100 + 6, 252, 230, 18, 'включён с момента u > 0', 17)
    d.text(706, 198, 70, 18, '10–24 В', 17)
    d.text(706, 252, 52, 18, '0–3 В', 17)
    # ШИМ: 0 -> 0,5 за 3 с (полином пятой степени), далее установившийся
    d.line([(x0, 340), (t100, 340)])
    d.line(quintic(t100, 340, t3100, 312))
    d.line([(t3100, 312), (x1, 312)])
    d.text(t100 + 12, 346, 310, 20, 'переход 3 с (полином пятой степени)', 17)
    d.text(t3100 + 4, 288, 200, 20, 'установившийся ШИМ 50 %', 17)
    d.text(762, 252, 14, 18, '1', 17)
    d.text(762, 318, 20, 18, '0,5', 17)
    d.text(766, 344, 14, 18, '0', 17)
    axis(388, 396)

    # ---------- б) потеря связи ----------
    yb = [486, 578, 668, 740]
    panel(440, yb, 'б) потеря связи — гашение', 220)
    d.rect(x0, 473, 90, 26, 'U0500', 17)
    d.text(334, 446, 140, 20, 'последняя команда', 17)
    d.line([(x0, 508), (t2000, 508)], start='block', end='block')
    d.text(t2000 - 195, 516, 170, 18, 'нет команд 2000 мс', 17)
    d.text(t2000 + 3, 540, 250, 34, 'ответа нет —\nсторожевой таймер гасит свет', 17)
    # TRIG: остаётся включённым на время гашения, выключается в конце
    d.line([(x0, 644), (x1, 644)])
    d.line([(x1, 644), (x1, 668)])
    d.text(654, 598, 100, 18, 'TRIG выкл', 17)
    d.text(700, 618, 70, 18, '10–24 В', 17)
    d.text(700, 672, 52, 18, '0–3 В', 17)
    # ШИМ: 0,5 -> 0 за 3 с после срабатывания watchdog
    d.line([(x0, 712), (t2000, 712)])
    d.line(quintic(t2000, 712, t5000, 740))
    d.text(t2000 + 6, 748, 300, 20, 'гашение 3 с (полином пятой степени)', 17)
    d.text(700, 716, 80, 18, 'ШИМ → 0', 17)
    d.text(762, 672, 14, 18, '1', 17)
    d.text(762, 692, 20, 18, '0,5', 17)
    d.text(766, 744, 14, 18, '0', 17)
    axis(790, 798)
    return d


# ================= Рисунок 2.3: структурная схема узла ==================
def fig23():
    d = D('Рис_2_3_Структура_узла', 800, 390)
    d.rect(8, 20, 784, 336, '', 14, 'dashed=1;')
    d.text(20, 26, 216, 20, 'Подвесной сенсорный модуль', 17, 'left')
    # силовая цепь
    d.rect(16, 60, 100, 44, 'АКБ модуля', 18)
    d.line([(116, 82), (156, 82)], end='block')
    d.rect(156, 60, 180, 44, 'Предохранитель 2 А*', 18)
    d.line([(336, 82), (376, 82)], end='block')
    d.text(336, 112, 110, 18, '+U (9–36 В)', 17)
    d.rect(376, 56, 220, 52, 'DC-DC 24 В\n(Mean Well DDR-30G-24)', 18)
    d.line([(544, 108), (544, 170)], end='block')
    d.text(428, 130, 104, 18, '+24 В', 17)
    d.rect(376, 170, 176, 44, 'P-MOSFET:\nШИМ линии +24 В', 18)
    d.line([(552, 192), (592, 192)], end='block')
    d.text(556, 144, 130, 18, 'ШИМ +24 В', 17)
    d.rect(592, 170, 150, 44, 'EFFI-RING\n(24 В DC, TRIG)', 18)
    # тракт управления
    d.rect(16, 290, 200, 44, 'Raspberry Pi 4\n(agrolight: выбор u)', 18)
    d.line([(216, 312), (356, 312)], end='block')
    d.text(210, 316, 140, 18, 'USB-Serial 115200', 17)
    d.rect(356, 268, 230, 66, 'ESP32\n(рампа, полином\n5-й степени, watchdog 2 с)', 18)
    d.line([(470, 268), (470, 240), (596, 240), (596, 192), (552, 192)], end='block')
    d.text(484, 216, 96, 18, 'GPIO ШИМ', 17)
    d.line([(586, 310), (640, 310)], end='block')
    d.text(594, 274, 40, 32, 'GPIO\nEN', 17)
    d.rect(640, 290, 110, 40, 'Ключ уровня', 18)
    d.line([(695, 290), (695, 214)], end='block')
    d.text(705, 240, 40, 18, 'TRIG', 17)
    d.text(16, 360, 768, 20, '* номинал предохранителя уточняется при минимальном напряжении АКБ', 17, 'left')
    return d


# ================= проверка выходных файлов ==================
def verify_outputs(names):
    """PIL открывает PNG; drawio - валидный XML; PNG ЧБ, 1600 px, без заливки."""
    from PIL import Image
    ok = True
    for n in names:
        png = os.path.join(FIG, n + '.png')
        dxf = os.path.join(FIG, n + '.drawio')
        im = Image.open(png)
        im.load()
        print('PNG %s: %dx%d, формат %s' % (n, im.width, im.height, im.format))
        if abs(im.width - PX_W) > 2:
            print('  !! ширина не ~1600 px:', im.width)
            ok = False
        rgb = im.convert('RGB')
        colors = rgb.getcolors(maxcolors=10 ** 7)
        n_col = len(colors)
        mn = min(c for _, c in colors)
        mx = max(c for _, c in colors)
        black_frac = sum(cnt for cnt, c in colors if c[0] < 128) / float(im.width * im.height)
        gray = all(c[0] == c[1] == c[2] for _, c in colors)
        print('   цветов: %d, мин RGB=%s, макс RGB=%s, только серый: %s, доля чёрного: %.1f%%'
              % (n_col, mn, mx, gray, 100 * black_frac))
        if not (gray and mn[0] < 30 and mx[0] > 240 and 0.1 < black_frac * 100 < 20):
            print('  !! PNG не соответствует стилю (ЧБ, без заливки)')
            ok = False
        try:
            tree = ET.parse(dxf)
            root = tree.getroot()
            cells = len(root.findall('.//mxCell'))
            print('drawio %s: валидный XML, корень <%s>, mxCell: %d'
                  % (n, root.tag, cells))
        except ET.ParseError as e:
            print('  !! XML невалиден:', e)
            ok = False
    return ok


def main():
    figs = [fig21(), fig22(), fig23()]
    all_issues = {}
    for d in figs:
        d.save()
        path, _ = render_png(d)
        issues = check_figure(d)
        all_issues[d.name] = issues
        print('%s: сохранены drawio и PNG (%s)' % (d.name, os.path.basename(path)))
        if issues:
            for i in issues:
                print('  !!', i)
    bad = sum(len(v) for v in all_issues.values())
    ok_files = verify_outputs([d.name for d in figs])
    print('---')
    if bad == 0 and ok_files:
        print('OK: 3 drawio + 3 PNG, геометрия без пересечений, проверки пройдены')
    else:
        print('ЕСТЬ ПРОБЛЕМЫ: пересечений %d, файлы: %s' % (bad, ok_files))
        sys.exit(1)


if __name__ == '__main__':
    main()

