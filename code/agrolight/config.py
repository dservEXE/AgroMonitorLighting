# -*- coding: utf-8 -*-
'''Загрузка конфигурации модуля адаптивного управления подсветкой.

PyYAML опционален: если пакет не установлен, используется встроенный
разбор YAML-подмножества, достаточного для config.yaml (вложенные
словари по отступам, списки [a, b], числа, строки, null, true/false,
комментарии). Это позволяет работать стенду без доступа в сеть.
'''

import copy
import os


class ConfigError(RuntimeError):
    '''Ошибка разбора или недопустимое значение конфигурации.'''


def _scalar(value, path, lineno):
    v = value.strip()
    dq = chr(34)  # двойная кавычка
    sq = chr(39)  # одинарная кавычка
    if len(v) >= 2 and v[0] == dq and v[-1] == dq:
        return v[1:-1]
    if len(v) >= 2 and v[0] == sq and v[-1] == sq:
        return v[1:-1]
    if v in ('null', 'None', '~', ''):
        return None
    if v in ('true', 'True'):
        return True
    if v in ('false', 'False'):
        return False
    try:
        if v[:2] in ('0x', '0X'):
            return int(v, 16)
        if v[:2] in ('0b', '0B'):
            return int(v, 2)
        if any(ch in v for ch in '.eE'):
            return float(v)
        return int(v)
    except ValueError:
        return v


def _parse_value(val, path, lineno):
    v = val.strip()
    if v.startswith('[') and v.endswith(']'):
        inner = v[1:-1].strip()
        if not inner:
            return []
        return [_scalar(part, path, lineno) for part in inner.split(',')]
    if v.startswith('{') and v.endswith('}'):
        inner = v[1:-1].strip()
        out = {}
        if inner:
            for part in inner.split(','):
                if ':' not in part:
                    raise ConfigError('%s:%d: неверная запись словаря: %s' % (path, lineno, part))
                k, _, item = part.partition(':')
                out[k.strip()] = _scalar(item, path, lineno)
        return out
    return _scalar(v, path, lineno)


def _parse_mini_yaml(text, path):
    '''Минимальный разбор YAML: вложенность отступами, словари и списки.'''
    root = {}
    stack = [(-1, root)]
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped or stripped.startswith('#'):
            continue
        if '#' in line:
            line = line.split('#', 1)[0].rstrip()
        indent = len(line) - len(line.lstrip(' '))
        if chr(9) in line[:indent]:
            raise ConfigError('%s:%d: табуляция в отступах не поддерживается' % (path, lineno))
        content = line.strip()
        if ':' not in content:
            raise ConfigError('%s:%d: ожидалась запись ключ: значение, получено: %s' % (path, lineno, content))
        key, _, val = content.partition(':')
        key = key.strip()
        val = val.strip()
        while stack and stack[-1][0] >= indent:
            stack.pop()
        if not stack:
            raise ConfigError('%s:%d: неверные отступы' % (path, lineno))
        parent = stack[-1][1]
        if val == '':
            child = {}
            parent[key] = child
            stack.append((indent, child))
        else:
            parent[key] = _parse_value(val, path, lineno)
    return root


def load_yaml_text(text, path='<config>'):
    try:
        import yaml  # type: ignore
        data = yaml.safe_load(text)
        if data is None:
            data = {}
        if not isinstance(data, dict):
            raise ConfigError('%s: корень конфигурации должен быть словарём' % path)
        return data
    except ImportError:
        return _parse_mini_yaml(text, path)


def merge(base, extra):
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            merge(base[key], value)
        else:
            base[key] = value


DEFAULTS = {
    'version': 'v0.1.0-20261223',
    'seed': 20261223,
    'source': {
        'type': 'frames',
        'rtsp_url': 'rtsp://127.0.0.1:8554/agromonitor',
        'frames_dir': 'experiments/demo/frames/s1_weak_const',
        'video_path': None,
        'fps': 15,
        'frame_loss_probability': 0.0,
    },
    'camera': {'ae_lock': True, 'rtsp_url': 'rtsp://127.0.0.1:8554/agromonitor'},
    'analysis': {
        'y_weights': [0.299, 0.587, 0.114],
        'f_sat_threshold': 250,
        'f_dark_threshold': 10,
        'qi': {
            'y_star': 128, 'sigma_y': 40, 'c0': 0.15, 't_edge': 0.2, 'p': 2,
            'r0': 0.5, 'a_min': 0.02, 'a_hi': 0.5, 'a_max': 0.8, 'q': 4,
            'conf_min': 0.3, 'q_star': 0.7,
            'weights': {'s_Y': 0.18, 's_Cloc': 0.10, 's_Cedge': 0.12, 's_sat': 0.16,
                        's_dark': 0.12, 's_R': 0.10, 's_A': 0.10, 's_r': 0.06, 's_conf': 0.06},
        },
    },
    'control': {
        'mode': 'auto',
        'manual': {'intensity': 0.5},
        'auto': {
            'u_min': 0.0, 'u_max': 0.8,
            'target_y50_min': 100, 'target_y50_max': 220,
            'f_sat_hard': 0.03, 'y50_sat_cap': 130,
            'hysteresis_u': 0.025,
            'ewma_u': 0.4,
            'm0': 80,
            'est_alpha_a': 0.15, 'est_alpha_m': 0.5,
            'est_m_min': 10, 'est_m_max': 300, 'est_secant_min_u': 0.05,
            'est_max_age_frames': 15,
            'rate_limit_per_s': 0.5,
            'probe_step': 0.1, 'probe_u_cap': 0.8,
            'dark_frame_y50': 60,
            'probe_max': 30,
            'probe_dark_offset': 5,
            'gentle_down_step': 0.02,
            'loss_hold_s': 2.0,
            'dim_on_loss_per_s': 0.2,
        },
    },
    'transition': {'profile': 'quintic', 't_ramp_s': 1.0, 'dt_s': 0.05},
    'light': {
        'driver': 'effilux',   # sim | modbus | serial | effilux (реальный USB-Serial)
        'sim': {'k_lx_per_lm': 0.1187, 'luminous_flux_lm': 1000, 'height_m': 2.0},
        'modbus': {'port': '/dev/ttyUSB0', 'baudrate': 9600, 'slave': 16,
                   'function_code': 6, 'register': 40001, 'scale': 1000},
        'serial': {'port': '/dev/ttyUSB0', 'baudrate': 115200, 'scale': 1000, 'timeout': 0.1},
    },
    'masks': {'source': 'synthetic', 'files_dir': None, 'subprocess_cmd': None},
    'logger': {'path': 'log_agrolight.csv', 'separator': ';', 'app_log': 'logs/app.log'},
    'demo': {
        'n_frames': 60, 'n_warmup': 20, 'seed': 20261223,
        'out_dir': 'experiments/demo', 'p_max_w': 100,
    },
}


def load_config(path):
    '''Читает config.yaml и накладывает его на DEFAULTS.'''
    if not path or not os.path.exists(path):
        raise ConfigError('файл конфигурации не найден: %s' % path)
    with open(path, 'r', encoding='utf-8') as fh:
        text = fh.read()
    user = load_yaml_text(text, path)
    base = copy.deepcopy(DEFAULTS)
    merge(base, user)
    return base