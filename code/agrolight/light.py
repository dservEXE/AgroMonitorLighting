# -*- coding: utf-8 -*-
'''Драйверы контроллера подсветки (заглушки без реального порта).

Контроллер подсветки в системе ещё не существует — интерфейс
проектируется по договору. Основной вариант: Modbus RTU через RS-485,
альтернативы: последовательный UART, USB. Реализованы:

  SimLight   — модель кольцевого светильника (используется стендом):
               E(x,y) = ambient(x,y) + u * E_led_max * falloff(x,y);
  ModbusStub — формирует кадр Modbus RTU (slave 0x10, функция 0x06,
               регистр 40001, значение uint16 = round(u*1000)) с CRC16
               и записывает его в журнал, реальный порт НЕ открывается;
  SerialStub — текстовый кадр U<value>\r\n для последовательного UART.
'''

import time

import numpy as np

try:
    import serial  # type: ignore
    HAVE_SERIAL = True
except ImportError:
    serial = None
    HAVE_SERIAL = False


class LightDriver:
    '''Абстрактный драйвер контроллера подсветки.'''

    def set_intensity(self, u):
        raise NotImplementedError

    def get_state(self):
        raise NotImplementedError


class SimLight(LightDriver):
    '''Модель кольцевого светильника: освещённость точки = ambient +
    u * E_led_max * falloff, где E_led_max = k * Ф (k = 0.1187 лк/лм,
    блок 4), falloff — нормированный cos^4-профиль (1 в центре).'''

    def __init__(self, cfg):
        self.k_lx_per_lm = float(cfg.get('k_lx_per_lm', 0.1187))
        self.flux_lm = float(cfg.get('luminous_flux_lm', 1000))
        self.height_m = float(cfg.get('height_m', 2.0))
        self.e_led_max = self.k_lx_per_lm * self.flux_lm
        self.u = 0.0
        self.commands = 0

    def set_intensity(self, u):
        self.u = float(np.clip(u, 0.0, 1.0))
        self.commands += 1
        return {'driver': 'sim', 'u': self.u}

    def get_state(self):
        return {'driver': 'sim', 'u': self.u, 'e_led_max_lx': self.e_led_max,
                'commands': self.commands, 'note': 'модель светильника, реального контроллера нет'}

    def illuminance(self, ambient, falloff):
        '''E(x,y) = ambient(x,y) + u * E_led_max * falloff(x,y).'''
        return np.asarray(ambient, dtype=np.float64) + self.u * self.e_led_max * np.asarray(falloff, dtype=np.float64)


def modbus_crc16(data):
    '''CRC16 Modbus (полином 0xA001, начальное значение 0xFFFF).'''
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x0001:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc


def _crc16_table():
    '''Табличная реализация CRC16 для перекрёстной проверки.'''
    table = []
    for i in range(256):
        crc = i
        for _ in range(8):
            if crc & 0x0001:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
        table.append(crc)
    return table


class ModbusStub(LightDriver):
    '''Заглушка контроллера по Modbus RTU: кадр формируется и журналируется,
    физический порт RS-485 не открывается (реального контроллера нет).

    Кадр запроса: [slave=0x10, func=0x06, addr_hi, addr_lo, val_hi, val_lo,
    crc_lo, crc_hi], адрес регистра = register - 40001, значение
    uint16 = round(u * scale).'''

    def __init__(self, cfg, log_callback=None):
        self.port = cfg.get('port', '/dev/ttyUSB0')
        self.baudrate = int(cfg.get('baudrate', 9600))
        self.slave = int(cfg.get('slave', 16))
        self.func = int(cfg.get('function_code', 6))
        self.register = int(cfg.get('register', 40001))
        self.scale = int(cfg.get('scale', 1000))
        self.log_callback = log_callback
        self.sent = []
        self.u = 0.0

    def set_intensity(self, u):
        self.u = float(np.clip(u, 0.0, 1.0))
        addr = self.register - 40001
        value = int(np.clip(round(self.u * self.scale), 0, 65535))
        payload = bytes([self.slave & 0xFF, self.func & 0xFF,
                         (addr >> 8) & 0xFF, addr & 0xFF,
                         (value >> 8) & 0xFF, value & 0xFF])
        crc = modbus_crc16(payload)
        frame = payload + bytes([crc & 0xFF, (crc >> 8) & 0xFF])
        record = {'u': self.u, 'value': value, 'frame_hex': frame.hex(' '),
                  'note': 'заглушка: кадр сформирован, порт %s не открывался' % self.port}
        self.sent.append(record)
        if self.log_callback:
            self.log_callback(record)
        return record

    def get_state(self):
        last = self.sent[-1] if self.sent else None
        return {'driver': 'modbus_stub', 'u': self.u, 'sent': len(self.sent),
                'last_frame': last['frame_hex'] if last else None,
                'note': 'заглушка без реального порта'}


class SerialStub(LightDriver):
    '''Заглушка последовательного интерфейса (UART): текстовый кадр
    U<value>\r\n, где value = round(u * 1000). Порт не открывается.'''

    def __init__(self, cfg, log_callback=None):
        self.port = cfg.get('port', '/dev/ttyUSB0')
        self.baudrate = int(cfg.get('baudrate', 9600))
        self.log_callback = log_callback
        self.sent = []
        self.u = 0.0

    def set_intensity(self, u):
        self.u = float(np.clip(u, 0.0, 1.0))
        value = int(np.clip(round(self.u * 1000), 0, 65535))
        frame = ('U%04d\r\n' % value).encode('ascii')
        record = {'u': self.u, 'value': value, 'frame_hex': frame.hex(' '),
                  'note': 'заглушка: кадр UART сформирован, порт %s не открывался' % self.port}
        self.sent.append(record)
        if self.log_callback:
            self.log_callback(record)
        return record

    def get_state(self):
        last = self.sent[-1] if self.sent else None
        return {'driver': 'serial_stub', 'u': self.u, 'sent': len(self.sent),
                'last_frame': last['frame_hex'] if last else None,
                'note': 'заглушка без реального порта'}


class SerialMock:
    '''Фальшивый последовательный порт для тестов драйвера без железа.

    На кадр U<value>\r\n отвечает 'OK u=<value>\r\n'; после fail_after
    записей начинает выбрасывать OSError (имитация обрыва USB).'''

    def __init__(self, fail_after=None):
        self.written = []
        self.fail_after = fail_after
        self.writes = 0
        self.closed = False

    def write(self, data):
        self.writes += 1
        if self.fail_after is not None and self.writes > self.fail_after:
            raise OSError('порт потерян (mock)')
        self.written.append(bytes(data))

    def flush(self):
        pass

    def readline(self):
        if self.fail_after is not None and self.writes > self.fail_after:
            raise OSError('порт потерян (mock)')
        last = self.written[-1].decode('ascii', 'ignore') if self.written else ''
        val = last.strip().lstrip('U') or '0'
        return ('OK u=%s\r\n' % val).encode('ascii')

    def close(self):
        self.closed = True

    @property
    def in_waiting(self):
        return 0


class EffiluxSerialDriver(LightDriver):
    '''Реальный драйвер подсветки Effilux EFFI-RING через ESP32/USB-Serial.

    Протокол: команда 'U' + 4 десятичные цифры (U0000…U1000, scale 1000)
    + CR LF; ответ 'OK u=NNNN' с таймаутом 0,1 с подтверждает приём команды
    и начало перехода (полином пятой степени, 3 с). В светильнике яркость
    регулируется ШИМ линии +24 В, вход TRIG — дискретный. Порт открывается
    через pyserial; при обрыве связи — автоматическое переподключение
    каждые 2 с; каждая команда и ответ журналируются. При отсутствии
    pyserial драйвер работает заглушкой с предупреждением. Ошибки порта
    не выбрасываются — фиксируются в состоянии (watchdog).'''

    RETRY_S = 2.0

    def __init__(self, cfg, log_callback=None, serial_factory=None):
        self.port_name = cfg.get('port', '/dev/ttyUSB0')
        self.baudrate = int(cfg.get('baudrate', 115200))
        self.scale = int(cfg.get('scale', 1000))
        self.timeout = float(cfg.get('timeout', 0.1))
        self.log_callback = log_callback
        self.serial_factory = serial_factory
        self.ser = None
        self.u = 0.0
        self.sent = 0
        self.errors = 0
        self.last_response = None
        self.next_retry = 0.0
        self.stub_mode = not HAVE_SERIAL and serial_factory is None
        if self.stub_mode:
            self._log('WARN', 'pyserial не установлен (pip install pyserial): порт %s не открывается, драйвер в режиме заглушки' % self.port_name)
        else:
            self._connect()

    def _log(self, level, message):
        try:
            if self.log_callback:
                self.log_callback({'level': level, 'message': message})
        except Exception:
            pass

    def _open(self):
        if self.serial_factory is not None:
            return self.serial_factory(port=self.port_name, baudrate=self.baudrate,
                                       timeout=self.timeout)
        return serial.Serial(self.port_name, self.baudrate, timeout=self.timeout,
                             write_timeout=self.timeout)

    def _connect(self):
        if self.stub_mode or self.ser is not None:
            return self.ser is not None
        try:
            self.ser = self._open()
            self._log('INFO', 'порт %s открыт (baudrate %d, timeout %.2f с)' % (
                self.port_name, self.baudrate, self.timeout))
            return True
        except Exception as exc:
            self.ser = None
            self.next_retry = time.monotonic() + self.RETRY_S
            self._log('WARN', 'не удалось открыть порт %s: %s (повтор через %.0f с)' % (
                self.port_name, exc, self.RETRY_S))
            return False

    def _disconnect(self, exc):
        if self.ser is not None:
            try:
                self.ser.close()
            except Exception:
                pass
        self.ser = None
        self.errors += 1
        self.next_retry = time.monotonic() + self.RETRY_S
        self._log('WARN', 'связь с портом %s потеряна: %s (переподключение каждые 2 с)' % (
            self.port_name, exc))

    def set_intensity(self, u):
        self.u = float(np.clip(u, 0.0, 1.0))
        value = int(np.clip(round(self.u * self.scale), 0, 65535))
        if self.stub_mode:
            frame = ('U%04d\r\n' % value).encode('ascii')
            return {'driver': 'effilux_serial', 'u': self.u, 'value': value,
                    'frame_hex': frame.hex(' '), 'sent': False,
                    'note': 'заглушка: pyserial не установлен, порт %s не открывался' % self.port_name}
        if self.ser is None:
            if time.monotonic() >= self.next_retry:
                self._connect()
            if self.ser is None:
                return {'driver': 'effilux_serial', 'u': self.u, 'value': value,
                        'sent': False,
                        'note': 'порт недоступен, команда пропущена (переподключение каждые 2 с)'}
        frame = ('U%04d\r\n' % value).encode('ascii')
        try:
            self.ser.write(frame)
            self.ser.flush()
            reply = self.ser.readline()
            if isinstance(reply, bytes):
                reply = reply.decode('ascii', 'ignore')
            reply = (reply or '').strip()
            self.sent += 1
            self.last_response = reply
            self._log('INFO', '%s -> %s' % (frame.decode('ascii').strip(),
                                             reply or '(нет ответа)'))
            return {'driver': 'effilux_serial', 'u': self.u, 'value': value,
                    'frame_hex': frame.hex(' '), 'response': reply, 'sent': True}
        except Exception as exc:
            self._disconnect(exc)
            return {'driver': 'effilux_serial', 'u': self.u, 'value': value,
                    'sent': False, 'error': str(exc),
                    'note': 'связь потеряна, команда не доставлена'}

    def get_state(self):
        if self.stub_mode:
            return {'driver': 'effilux_serial', 'connected': False, 'u': self.u,
                    'sent': self.sent, 'errors': self.errors,
                    'watchdog': 'заглушка (pyserial не установлен)',
                    'note': 'EFFI-RING через ESP32: U<value>, scale=%d; заглушка без порта' % self.scale}
        ok = self.ser is not None
        return {'driver': 'effilux_serial', 'connected': ok,
                'port': self.port_name, 'u': self.u, 'sent': self.sent,
                'errors': self.errors, 'last_response': self.last_response,
                'watchdog': 'связь OK' if ok else 'потеряна'}

    def close(self):
        if self.ser is not None:
            try:
                self.ser.close()
            except Exception:
                pass
        self.ser = None

def make_driver(cfg, log_callback=None):
    '''Создаёт драйвер по конфигурации.'''
    light_cfg = cfg.get('light', {})
    driver = light_cfg.get('driver', 'sim')
    if driver == 'modbus':
        return ModbusStub(light_cfg.get('modbus', {}), log_callback=log_callback)
    if driver == 'serial':
        return SerialStub(light_cfg.get('serial', {}), log_callback=log_callback)
    if driver == 'effilux':
        return EffiluxSerialDriver(light_cfg.get('serial', {}), log_callback=log_callback)
    return SimLight(light_cfg.get('sim', {}))


def self_test_light():
    '''Самопроверка: кадр Modbus RTU для u = 0.5, перекрёстная CRC16.'''
    d = ModbusStub({'port': '/dev/ttyUSB0', 'baudrate': 9600, 'slave': 16,
                    'function_code': 6, 'register': 40001, 'scale': 1000})
    rec = d.set_intensity(0.5)
    assert rec['value'] == 500, rec['value']
    assert rec['frame_hex'].startswith('10 06 00 00 01 f4'), rec['frame_hex']
    payload = bytes([0x10, 0x06, 0x00, 0x00, 0x01, 0xF4])
    crc_bit = modbus_crc16(payload)
    table = _crc16_table()
    crc_tab = 0xFFFF
    for byte in payload:
        crc_tab = (crc_tab >> 8) ^ table[(crc_tab ^ byte) & 0xFF]
    assert crc_bit == crc_tab, 'CRC16 не совпадает'
    # u = 1.0 -> 1000 -> 0x03E8; u = 0 -> 0
    assert d.set_intensity(1.0)['value'] == 1000
    assert d.set_intensity(0.0)['value'] == 0
    s = SerialStub({'port': '/dev/ttyUSB0', 'baudrate': 9600})
    assert s.set_intensity(0.5)['frame_hex'].startswith('55 30 35 30 30'), s.set_intensity(0.5)['frame_hex']
    sim = SimLight({'k_lx_per_lm': 0.1187, 'luminous_flux_lm': 1000, 'height_m': 2.0})
    assert abs(sim.e_led_max - 118.7) < 1e-9
    # реальный EffiluxSerialDriver с фальшивым портом (без железа)
    mock = SerialMock()
    drv = EffiluxSerialDriver({'port': 'COM9', 'baudrate': 115200, 'scale': 1000},
                              serial_factory=lambda **kw: mock)
    rec = drv.set_intensity(0.5)
    assert rec['value'] == 500 and rec.get('sent') is True, rec
    assert mock.written[-1] == b'U0500\r\n', mock.written[-1]
    assert 'OK u=0500' in rec['response'], rec
    assert drv.get_state()['watchdog'] == 'связь OK'
    assert drv.set_intensity(1.0)['value'] == 1000
    # обрыв порта: драйвер не падает, watchdog «потеряна»
    broken = SerialMock(fail_after=1)
    drv2 = EffiluxSerialDriver({'port': 'COM9'}, serial_factory=lambda **kw: broken)
    assert drv2.set_intensity(0.3).get('sent') is True
    rec2 = drv2.set_intensity(0.4)
    assert rec2.get('sent') is False, rec2
    assert drv2.get_state()['watchdog'] == 'потеряна'
    return {'modbus': '0x10 0x06 40001, u=0.5 -> 500, CRC16 OK',
            'serial': 'U0500 OK', 'sim': 'E_led_max = 118.7 лк OK',
            'effilux': 'U0500 -> OK u=0500, обрыв порта -> watchdog «потеряна» OK'}