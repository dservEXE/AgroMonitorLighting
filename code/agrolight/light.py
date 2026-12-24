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

import numpy as np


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
        frame = ('U%d\r\n' % value).encode('ascii')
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


class EffiluxSerialDriver(SerialStub):
    '''Драйвер подсветки Effilux EFFI-RING: кадр U<value> (value = round(u*1000))
    по USB-Serial к прошивке ESP32 (code/esp32_firmware/). Прошивка преобразует
    уровень в аналоговое напряжение 0–24 В на входе TRIG светильника и выполняет
    плавный переход (квинтика) и сторожевой сход к нулю при потере связи.
    В стендовом режиме порт не открывается (заглушка), как у SerialStub.'''

    def __init__(self, cfg, log_callback=None):
        super().__init__(cfg, log_callback=log_callback)

    def get_state(self):
        st = super().get_state()
        st['driver'] = 'effilux_serial'
        st['note'] = 'EFFI-RING через ESP32: TRIG 0-24 В = (1-u)*24 В; заглушка без порта'
        return st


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
    assert s.set_intensity(0.5)['frame_hex'].startswith('55 35 30 30'), s.set_intensity(0.5)['frame_hex']
    sim = SimLight({'k_lx_per_lm': 0.1187, 'luminous_flux_lm': 1000, 'height_m': 2.0})
    assert abs(sim.e_led_max - 118.7) < 1e-9
    return {'modbus': '0x10 0x06 40001, u=0.5 -> 500, CRC16 OK',
            'serial': 'U500 OK', 'sim': 'E_led_max = 118.7 лк OK'}