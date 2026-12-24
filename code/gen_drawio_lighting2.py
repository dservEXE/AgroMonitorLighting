# -*- coding: utf-8 -*-
"""
Генерация рисунков 2.1-2.3 отчёта по подсветке АгроМонитор
(EFFI-RING + ESP32 + Raspberry Pi) в формате draw.io XML и PNG (ЧБ).

Выход (gost_report/figures/):
  Рис_2_1_Кадр_команды.drawio/.png    - структура байтового кадра команды
  Рис_2_2_Обмен_подсветкой.drawio/.png - временная диаграмма обмена и watchdog
  Рис_2_3_Структура_узла.drawio/.png   - структурная схема узла управления подсветкой

Стиль - по образцу gen_drawio.py: Times New Roman, чёрные линии, без заливки.
drawio: класс D (rect/text/bracket/dot/line). PNG: matplotlib, только чёрные
линии, шрифт serif, dpi=200, ширина 1600 px.

Запуск: python3 code/gen_drawio_lighting2.py
(нужен matplotlib; проверенный venv: ~/.dsh/venvs/agro-mpl13; без matplotlib
работает запасной рендер на Pillow)
"""
import html
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIG = os.path.join(ROOT, 'gost_report', 'figures')
FONT = 'fontFamily=Times New Roman;fontColor=#000000;'


class D:
    """Мини-движок: те же примитивы, что в образце gen_drawio.py
    (rect/text/bracket/dot/line), плюс рендер PNG в matplotlib."""

    def __init__(s, name, w, h):
        s.name = name
        s.w = w
        s.h = h
        s.ops = []  # семантические примитивы (для PNG)
        s.n = 2

    def id(s):
        s.n += 1
        return 'c%d' % s.n

    def rect(s, x, y, w, h, t='', fs=12, extra=''):
        s.ops.append(('rect', x, y, w, h, t, fs, extra))

    def text(s, x, y, w, h, t, fs=12, align='center', extra=''):
        s.ops.append(('text', x, y, w, h, t, fs, align, extra))

    def bracket(s, x, y, w, h=8):
        # скобка-подчёркивание: левая, нижняя, правая стороны
        s.ops.append(('bracket', x, y, w, h))

    def dot(s, x, y, r=3):
        s.ops.append(('dot', x, y, r))

    def line(s, pts, start='none', end='none', dashed=False, label='', fs=12):
        s.ops.append(('line', list(pts), start, end, dashed, label, fs))

    # ---------- draw.io XML (формат и стиль - как в образце) ----------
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


def render_png(d, px_w=1600, dpi=200):
    """Отрисовка страницы d в ЧБ PNG. Основной рендер - matplotlib
    (ЧБ, serif, dpi=200); при его отсутствии - встроенный рендер на Pillow
    (тот же стиль: чёрные линии, без заливки, serif)."""
    try:
        import matplotlib  # noqa: F401
        return render_png_mpl(d, px_w, dpi)
    except ImportError:
        return render_png_pil(d, px_w, dpi)


def render_png_mpl(d, px_w=1600, dpi=200):
    """Отрисовка страницы d в ЧБ PNG: matplotlib, serif, dpi=200."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.font_manager as fm
    from matplotlib.patches import Rectangle, Circle

    w, h = d.w, d.h
    fig_w = px_w / float(dpi)
    fig_h = fig_w * h / float(w)
    fig = plt.figure(figsize=(fig_w, fig_h), dpi=dpi, facecolor='white')
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w)
    ax.set_ylim(h, 0)
    ax.axis('off')

    # serif-шрифт с кириллицей: Times New Roman, затем Liberation/DejaVu Serif
    names = {f.name for f in fm.fontManager.ttflist}
    fam = 'serif'
    for cand in ('Times New Roman', 'Liberation Serif', 'DejaVu Serif'):
        if cand in names:
            fam = cand
            break
    font_kw = dict(family=fam)

    def pt(fs):  # fontSize drawio -> pt при текущем масштабе
        return fs * (fig_w / w) * 72.0

    for op in d.ops:
        k = op[0]
        if k == 'rect':
            _, x, y, rw, rh, t, fs, extra = op
            ax.add_patch(Rectangle((x, y), rw, rh, fill=False, edgecolor='black',
                                   lw=1.0, linestyle='--' if 'dashed' in extra else '-'))
            if t:
                ax.text(x + rw / 2, y + rh / 2, t, ha='center', va='center',
                        fontsize=pt(fs), color='black', **font_kw)
        elif k == 'text':
            _, x, y, tw, th, t, fs, align, extra = op
            style = 'italic' if 'fontStyle=2' in extra else 'normal'
            ha = {'center': 'center', 'left': 'left', 'right': 'right'}.get(align, 'center')
            hx = x + tw / 2 if ha == 'center' else (x if ha == 'left' else x + tw)
            ax.text(hx, y + th / 2, t, ha=ha, va='center', fontsize=pt(fs),
                    color='black', style=style, **font_kw)
        elif k == 'bracket':
            _, x, y, bw, bh = op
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

            def arrow(a, b):
                ax.annotate('', xy=(a[0], a[1]), xytext=(b[0], b[1]),
                            arrowprops=dict(arrowstyle='-|>', color='black', lw=1.0,
                                            linestyle=ls, shrinkA=0, shrinkB=0,
                                            mutation_scale=10))

            if end == 'block':
                arrow(pts[-1], pts[-2])
            if start == 'block':
                arrow(pts[0], pts[1])
            if label:  # метка ребра - посередине полилинии
                n = len(pts)
                tot = 0.0
                for i in range(n - 1):
                    tot += ((pts[i + 1][0] - pts[i][0]) ** 2 +
                            (pts[i + 1][1] - pts[i][1]) ** 2) ** 0.5
                half = tot / 2.0
                acc = 0.0
                mx = my = None
                for i in range(n - 1):
                    seg = ((pts[i + 1][0] - pts[i][0]) ** 2 +
                           (pts[i + 1][1] - pts[i][1]) ** 2) ** 0.5
                    if acc + seg >= half and seg:
                        tt = (half - acc) / seg
                        mx = pts[i][0] + (pts[i + 1][0] - pts[i][0]) * tt
                        my = pts[i][1] + (pts[i + 1][1] - pts[i][1]) * tt
                        break
                    acc += seg
                if mx is not None:
                    ax.text(mx, my - 6, label, ha='center', va='bottom',
                            fontsize=pt(fs), color='black', **font_kw)

    path = os.path.join(FIG, d.name + '.png')
    fig.savefig(path, dpi=dpi, facecolor='white')
    plt.close(fig)
    return path


def render_png_pil(d, px_w=1600, dpi=200):
    """Запасной рендер PNG на Pillow (если matplotlib недоступен).
    Стиль тот же: чёрные линии, без заливки, serif, ширина px_w."""
    from PIL import Image, ImageDraw, ImageFont

    w, h = d.w, d.h
    scale = px_w / float(w)  # px на единицу страницы
    W, H = int(round(w * scale)), int(round(h * scale))
    img = Image.new('L', (W, H), 255)
    dr = ImageDraw.Draw(img)
    lw = max(1, int(round(0.9 * scale)))

    def font(fs, italic=False):
        size = max(8, int(round(fs * scale)))
        cands = [
            '/System/Library/Fonts/Supplemental/Times New Roman.ttf',
            '/Library/Fonts/Times New Roman.ttf',
            '/System/Library/Fonts/Supplemental/Times New Roman Italic.ttf',
            '/System/Library/Fonts/Supplemental/Georgia.ttf',
            '/System/Library/Fonts/Supplemental/Georgia Italic.ttf',
            '/System/Library/Fonts/Supplemental/Arial.ttf',
            '/System/Library/Fonts/Supplemental/Arial Italic.ttf',
        ]
        if italic:
            cands = cands[2:3] + cands[4:5] + cands[6:7] + cands[2:3] + cands[:2]
        for p in cands:
            if os.path.exists(p):
                try:
                    return ImageFont.truetype(p, size)
                except Exception:
                    continue
        return ImageFont.load_default()

    def draw_text(x, y, tw, th, t, fs, align='center', italic=False):
        lines = t.split('\n')
        f = font(fs, italic)
        lh = int(round(fs * scale * 1.25))
        total = lh * len(lines)
        top = y + (th - total) / 2.0
        for i, ln in enumerate(lines):
            bb = dr.textbbox((0, 0), ln, font=f)
            twt = bb[2] - bb[0]
            if align == 'left':
                tx = x + 1
            elif align == 'right':
                tx = x + tw - twt - 1
            else:
                tx = x + (tw - twt) / 2.0
            ty = top + i * lh - bb[1] * 0.35
            dr.text((tx, ty), ln, font=f, fill=0)

    def dline(pts, dashed=False):
        if len(pts) < 2:
            return
        if not dashed:
            dr.line([(p[0] * scale, p[1] * scale) for p in pts], fill=0, width=lw,
                    joint='curve')
            return
        dash, gap = 6.0 * scale, 4.0 * scale
        for i in range(len(pts) - 1):
            x0, y0 = pts[i][0] * scale, pts[i][1] * scale
            x1, y1 = pts[i + 1][0] * scale, pts[i + 1][1] * scale
            seg = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
            if seg <= 0:
                continue
            ux, uy = (x1 - x0) / seg, (y1 - y0) / seg
            pos = 0.0
            while pos < seg:
                e = min(pos + dash, seg)
                dr.line([(x0 + ux * pos, y0 + uy * pos), (x0 + ux * e, y0 + uy * e)],
                        fill=0, width=lw)
                pos = e + gap

    def arrow_head(tip, tail):
        import math
        tx, ty = tip[0] * scale, tip[1] * scale
        bx, by = tail[0] * scale, tail[1] * scale
        seg = ((tx - bx) ** 2 + (ty - by) ** 2) ** 0.5
        if seg <= 0:
            return
        ux, uy = (tx - bx) / seg, (ty - by) / seg
        alen = 9.0 * scale
        awid = 4.5 * scale
        px_, py_ = -uy * awid, ux * awid
        dr.polygon([(tx, ty),
                    (tx - ux * alen + px_, ty - uy * alen + py_),
                    (tx - ux * alen - px_, ty - uy * alen - py_)], fill=0)

    for op in d.ops:
        k = op[0]
        if k == 'rect':
            _, x, y, rw, rh, t, fs, extra = op
            x0, y0 = x * scale, y * scale
            x1, y1 = (x + rw) * scale, (y + rh) * scale
            if 'dashed' in extra:
                dline([(x, y), (x + rw, y), (x + rw, y + rh), (x, y + rh), (x, y)],
                      dashed=True)
            else:
                dr.rectangle([x0, y0, x1, y1], outline=0, width=lw)
            if t:
                draw_text(x0, y0, rw * scale, rh * scale, t, fs)
        elif k == 'text':
            _, x, y, tw, th, t, fs, align, extra = op
            draw_text(x * scale, y * scale, tw * scale, th * scale, t, fs, align,
                      italic='fontStyle=2' in extra)
        elif k == 'bracket':
            _, x, y, bw, bh = op
            dline([(x, y), (x, y + bh)])
            dline([(x, y + bh), (x + bw, y + bh)])
            dline([(x + bw, y + bh), (x + bw, y)])
        elif k == 'dot':
            _, x, y, r = op
            dr.ellipse([(x - r) * scale, (y - r) * scale, (x + r) * scale, (y + r) * scale],
                       fill=0)
        else:  # line
            _, pts, start, end, dashed, label, fs = op
            dline(pts, dashed)
            if end == 'block' and len(pts) >= 2:
                arrow_head(pts[-1], pts[-2])
            if start == 'block' and len(pts) >= 2:
                arrow_head(pts[0], pts[1])
            if label and len(pts) >= 2:
                mx = sum(p[0] for p in pts) / len(pts)
                my = sum(p[1] for p in pts) / len(pts)
                draw_text((mx - 60) * scale, (my - 10) * scale, 120 * scale, 20 * scale,
                          label, fs)

    path = os.path.join(FIG, d.name + '.png')
    img.save(path, 'PNG')
    return path


def quintic(x0, y0, x1, y1, n=24):

    """Квинтическая рампа (smoothstep 10t^3-15t^4+6t^5) как полилиния."""
    pts = []
    for i in range(n + 1):
        t = i / float(n)
        ss = 10 * t ** 3 - 15 * t ** 4 + 6 * t ** 5
        pts.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * ss))
    return pts


# ================= Рисунок 2.1: структура кадра команды ==================
d = D('Рис_2_1_Кадр_команды', 900, 300)
L = ["'U'\n(0x55)", "цифра 1\n('0'…'9')", "цифра 2\n('0'…'9')", "цифра 3\n('0'…'9')",
     "цифра 4\n('0'…'9')", 'CR\n(0x0D)', 'LF\n(0x0A)']
X0, W, Y = 114, 96, 100
d.text(5, Y - 30, 100, 20, 'Байт', 11, 'right')
for i, t in enumerate(L):
    d.text(X0 + i * W, Y - 30, W, 20, str(i), 11)
    d.rect(X0 + i * W, Y, W, 46, t, 12)
# группы байтов (скобки снизу)
d.bracket(X0 + 3, Y + 48, W - 6, 8)
d.text(X0, Y + 60, W, 40, 'Начало кадра\n(команда)', 11)
d.bracket(X0 + W + 3, Y + 48, 4 * W - 6, 8)
d.text(X0 + W, Y + 60, 4 * W, 40, 'Значение u·1000 (0…1000)', 11)
d.bracket(X0 + 5 * W + 3, Y + 48, 2 * W - 6, 8)
d.text(X0 + 5 * W, Y + 60, 2 * W, 40, 'Конец кадра', 11)
d.text(60, 240, 780, 20, 'Байты, входящие в ответ/команду — ASCII, без контрольной суммы (линия USB-Serial)', 11)
d.save()
render_png(d)

# ================= Рисунок 2.2: временная диаграмма обмена ================
d = D('Рис_2_2_Обмен_подсветкой', 900, 540)
XL, XR = 110, 840

d.text(XL, 8, XR - XL, 20, 'а) ответ получен', 12)
for y, t in [(80, 'Raspberry Pi 4,\nпередача'), (160, 'ESP32,\nответ'), (250, 'TRIG,\n0–24 В')]:
    d.text(5, y - 30, 95, 30, t, 12, 'right')
    d.line([(XL, y), (XR, y)])
d.rect(130, 52, 130, 28, 'Команда U0500', 12)
d.line([(260, 105), (275, 105)], start='block', end='block')
d.text(235, 82, 100, 20, 'не более 100 мс', 11)
d.rect(275, 132, 120, 28, 'OK u=500', 12)
d.text(268, 182, 185, 20, 'подтверждение исполнения команды', 11)
d.line(quintic(395, 250, 695, 190))
d.text(405, 168, 150, 18, 'квинтическая рампа 2 с', 11)
d.line([(695, 190), (840, 190)])
d.text(700, 192, 160, 20, 'TRIG достиг уровня (0–24 В)', 11)

d.text(XL, 272, XR - XL, 20, 'б) ответ не получен', 12)
for y, t in [(344, 'Raspberry Pi 4,\nпередача'), (424, 'ESP32,\nответ'), (514, 'TRIG,\n0–24 В')]:
    d.text(5, y - 30, 95, 30, t, 12, 'right')
    d.line([(XL, y), (XR, y)])
d.rect(130, 316, 130, 28, 'Команда U0500', 12)
d.line([(260, 378), (560, 378)], start='block', end='block')
d.text(250, 384, 310, 20, 'время ожидания ответа (2000 мс)', 11)
d.text(250, 402, 310, 20, 'ответа нет — сторожевой таймер гасит свет', 11, extra='fontStyle=2;')
d.line([(110, 494), (560, 494)])
d.line(quintic(560, 494, 840, 514), dashed=True)
d.text(585, 462, 220, 18, 'плавный сход яркости к нулю за 2 с', 11)
d.text(848, 504, 48, 16, 'TRIG 0', 10)
d.save()
render_png(d)

# ================= Рисунок 2.3: структурная схема узла ====================
d = D('Рис_2_3_Структура_узла', 1240, 560)
d.rect(15, 15, 1210, 530, '', 12, 'dashed=1;')
d.text(25, 20, 300, 20, 'Подвесной сенсорный модуль', 12, 'left')
# силовая цепь (верхний ряд)
d.rect(50, 120, 170, 60, 'АКБ модуля')
d.rect(280, 127, 120, 46, 'Предохранитель\n2 А')
d.rect(470, 115, 230, 70, 'DC-DC 24 В\n(Mean Well DDR-30G-24,\n30 Вт)')
d.rect(780, 127, 90, 46, 'P-MOSFET\nключ +24 В')
d.rect(930, 105, 270, 90, 'EFFI-RING (Effilux)\n24 В DC, светильник\nTRIG 0–24 В, M12')
d.line([(220, 150), (280, 150)], end='block')
d.text(224, 128, 52, 16, '+U АКБ', 11)
d.line([(400, 150), (470, 150)], end='block')
d.text(402, 128, 66, 16, '+U (9–36 В)', 11)
d.line([(700, 150), (780, 150)], end='block')
d.text(702, 128, 76, 16, '+24 В', 11)
d.line([(870, 150), (930, 150)], end='block')
d.text(874, 128, 52, 16, '+24 В', 11)
# тракт управления (нижний ряд)
d.rect(50, 330, 250, 70, 'Raspberry Pi 4\n(программа agrolight)')
d.rect(450, 320, 240, 90, 'ESP32\n(прошивка esp32_firmware.ino)\nШИМ 20 кГц, рампа 2 с,\nwatchdog')
d.rect(760, 330, 170, 70, 'RC-фильтр +\nNPN 2N2222\n(подтяжка 10 кОм)')
d.line([(300, 365), (450, 365)], end='block')
d.text(302, 330, 146, 30, 'USB-Serial 115200\nкадр U + 4 цифры + CR LF', 11)
d.line([(690, 365), (760, 365)], end='block')
d.text(692, 330, 66, 30, 'ШИМ\n20 кГц', 11)
d.line([(930, 365), (1065, 195)], end='block')
d.text(933, 368, 80, 32, 'TRIG\n0–24 В', 11)
d.line([(590, 320), (825, 173)], end='block', dashed=True)
d.text(455, 268, 135, 30, 'GPIO17 — включение\nключа +24 В', 11)
# общий провод GND
d.line([(60, 490), (1120, 490)])
d.line([(570, 410), (570, 490)])
d.line([(845, 400), (845, 490)])
d.line([(1100, 195), (1100, 490)])
d.text(1128, 478, 95, 16, 'GND — общий провод', 11, 'left')
d.save()
render_png(d)

print('ok: сгенерированы 3 drawio и 3 PNG в gost_report/figures/')
