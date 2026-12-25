# -*- coding: utf-8 -*-
p = 'code/agrolight/light.py'
s = open(p, encoding='utf-8').read()
old = "    Протокол: команда 'U<value>\\r\\n' (value = round(u*scale), scale по\n    умолчанию 1000), ответ 'OK u=<value>' с таймаутом 0,1 с. Порт\n    открывается через pyserial; при обрыве связи — автоматическое\n    переподключение каждые 2 с; каждая команда и ответ журналируются.\n    При отсутствии pyserial драйвер работает заглушкой с предупреждением.\n    Ошибки порта не выбрасываются — фиксируются в состоянии (watchdog).'''"
new = "    Протокол: команда 'U' + 4 десятичные цифры (U0000…U1000, scale 1000)\n    + CR LF; ответ 'OK u=NNNN' с таймаутом 0,1 с подтверждает приём команды\n    и начало перехода (полином пятой степени, 3 с). В светильнике яркость\n    регулируется ШИМ линии +24 В, вход TRIG — дискретный. Порт открывается\n    через pyserial; при обрыве связи — автоматическое переподключение\n    каждые 2 с; каждая команда и ответ журналируются. При отсутствии\n    pyserial драйвер работает заглушкой с предупреждением. Ошибки порта\n    не выбрасываются — фиксируются в состоянии (watchdog).'''"
assert old in s, 'docstring'
s = s.replace(old, new)
s = s.replace("frame = ('U%d\\r\\n' % value).encode('ascii')", "frame = ('U%04d\\r\\n' % value).encode('ascii')")
s = s.replace("assert mock.written[-1] == b'U500\\r\\n', mock.written[-1]", "assert mock.written[-1] == b'U0500\\r\\n', mock.written[-1]")
s = s.replace("'serial': 'U500 OK'", "'serial': 'U0500 OK'")
s = s.replace("'effilux': 'U500 -> OK u=500", "'effilux': 'U0500 -> OK u=0500")
open(p, 'w', encoding='utf-8').write(s)
print('light.py: U%04d, OK u=NNNN, assert U0500')
# конфиги
for cp in ('config.yaml', 'config.py'):
    c = open(cp, encoding='utf-8').read()
    if 't_ramp_s: 1.0' in c:
        c = c.replace('t_ramp_s: 1.0', 't_ramp_s: 3.0')
        open(cp, 'w', encoding='utf-8').write(c)
        print(cp, ': t_ramp_s = 3.0')