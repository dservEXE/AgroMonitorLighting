# -*- coding: utf-8 -*-
# Генерация схемы подключения подсветки (EFFI-RING + ESP32 + Raspberry Pi) в draw.io XML.
# Стиль: Times New Roman, чёрные линии, без заливки (по образцу gen_drawio.py).
import html, os
OUT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT = 'fontFamily=Times New Roman;fontColor=#000000;'
class D:
    def __init__(s, name, w, h):
        s.name = name; s.cells = []; s.n = 2; s.w = w; s.h = h
    def id(s):
        s.n += 1; return 'c%d' % s.n
    def rect(s, x, y, w, h, t='', fs=12, extra=''):
        st = 'rounded=0;whiteSpace=wrap;html=1;strokeColor=#000000;strokeWidth=1;fillColor=none;align=center;verticalAlign=middle;' + FONT + 'fontSize=%d;' % fs + extra
        s.cells.append(('v', s.id(), t, st, (x, y, w, h)))
    def text(s, x, y, w, h, t, fs=12, align='center', extra=''):
        st = 'text;html=1;strokeColor=none;fillColor=none;whiteSpace=wrap;verticalAlign=middle;align=%s;' % align + FONT + 'fontSize=%d;' % fs + extra
        s.cells.append(('v', s.id(), t, st, (x, y, w, h)))
    def line(s, pts, start='none', end='none', dashed=False, label='', fs=12):
        st = 'endArrow=%s;startArrow=%s;html=1;rounded=0;strokeColor=#000000;strokeWidth=1;endFill=1;startFill=1;' % (end, start) + FONT + 'fontSize=%d;' % fs + ('dashed=1;' if dashed else '')
        s.cells.append(('e', s.id(), label, st, pts))
    def save(s):
        x = ['<mxfile host="app.diagrams.net"><diagram name="%s" id="%s"><mxGraphModel dx="1000" dy="700" grid="1" gridSize="5" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="%d" pageHeight="%d" math="0" shadow="0"><root><mxCell id="0"/><mxCell id="1" parent="0"/>' % (s.name, s.name, s.w, s.h)]
        for k, i, t, st, g in s.cells:
            t = html.escape(t, quote=True).replace('\n', '&lt;br&gt;')
            if k == 'v':
                x.append('<mxCell id="%s" value="%s" style="%s" vertex="1" parent="1"><mxGeometry x="%g" y="%g" width="%g" height="%g" as="geometry"/></mxCell>' % (i, t, st, *g))
            else:
                p = g; mid = ''.join('<mxPoint x="%g" y="%g"/>' % q for q in p[1:-1])
                x.append('<mxCell id="%s" value="%s" style="%s" edge="1" parent="1"><mxGeometry relative="1" as="geometry"><mxPoint x="%g" y="%g" as="sourcePoint"/><mxPoint x="%g" y="%g" as="targetPoint"/>%s</mxGeometry></mxCell>' % (i, t, st, p[0][0], p[0][1], p[-1][0], p[-1][1], ('<Array as="points">' + mid + '</Array>') if mid else ''))
        x.append('</root></mxGraphModel></diagram></mxfile>')
        open(os.path.join(OUT, s.name + '.drawio'), 'w', encoding='utf-8').write(''.join(x))

d = D('Схема_подключения_подсветки_EFFI_RING', 1220, 780)
# рамка модуля
d.rect(15, 15, 1190, 750, '', 12, 'dashed=1;')
d.text(25, 20, 400, 20, 'Подвесной сенсорный модуль «АгроМонитор» (тарелка)', 12, 'left')
# силовая цепь
d.rect(50, 120, 190, 60, 'АКБ модуля\n(напряжение — уточнить, сценарно 12 В)')
d.rect(300, 125, 150, 45, 'Предохранитель\n2 А')
d.rect(500, 115, 230, 60, 'DC-DC повышающий до 24 В\n(Mean Well DDR-30G-24, 30 Вт)')
d.rect(900, 110, 230, 80, 'EFFI-RING (Effilux)\n24 В DC, TRIG 0–24 В\nрегулируемый угол луча, M12')
d.rect(780, 118, 90, 45, 'P-MOSFET\nключ +24 В')
d.line([(240, 150), (300, 150)], end='block')
d.line([(450, 147), (500, 147)], end='block')
d.line([(730, 145), (780, 145)], end='block')
d.line([(870, 145), (900, 145)], end='block')
d.text(760, 100, 130, 16, '+24 В', 11)
d.text(265, 120, 130, 16, '12 В', 11)
# управление
d.rect(50, 320, 260, 90, 'Raspberry Pi 4 (вычислитель модуля)\nagrolight: кадр → анализ → u\nжурнал CSV, рампы, пределы')
d.rect(450, 315, 240, 100, 'ESP32 (прошивка esp32_firmware.ino)\nШИМ 20 кГц → RC-фильтр\nсторожевой сход к нулю за 2 с')
d.rect(780, 330, 170, 60, 'RC-фильтр + NPN 2N2222\n(ключ TRIG, подтяжка 10 кОм)')
d.line([(310, 360), (450, 360)], end='block')
d.text(320, 330, 120, 18, 'USB-Serial 115200\nкадр U<0..1000>', 11)
d.line([(690, 360), (780, 360)], end='block')
d.text(700, 330, 70, 16, 'ШИМ', 11)
d.line([(950, 360), (1015, 200)], end='block')
d.text(960, 250, 120, 30, 'TRIG 0–24 В\n(аналоговое диммирование)', 11)
d.line([(570, 315), (820, 175)], end='block', dashed=True)
d.text(640, 235, 150, 16, 'GPIO17 — вкл. ключа +24 В', 11)
# видеопоток
d.rect(50, 500, 230, 55, 'RGB-камера OV5647\nRTSP (MediaMTX)')
d.line([(165, 500), (165, 420)], end='block')
d.text(175, 445, 130, 30, 'RTSP-кадры', 11)
# GND
d.line([(60, 200), (1020, 200)], dashed=True)
d.text(1025, 185, 120, 16, 'общий провод (GND)', 11, 'left')
d.save()
print('схема создана')
