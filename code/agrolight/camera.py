# -*- coding: utf-8 -*-
'''Источники RGB-кадров: каталог файлов (основной стенд), RTSP, видеофайл.

ВАЖНО: opencv-python (cv2) в виртуальном окружении стенда может
отсутствовать и НЕ устанавливается автоматически (работа без сети).
Классы RtspSource и VideoFileSource при отсутствии cv2 поднимают
понятную ошибку с инструкцией. Каталог кадров PNG/JPG читается без
OpenCV средствами matplotlib/Pillow — это основной режим стенда.
'''

import glob
import pathlib
import time

import numpy as np


class FrameSourceError(RuntimeError):
    '''Ошибка источника кадров.'''


class FrameSource:
    '''Базовый класс источника кадров.'''

    def read(self):
        '''Возвращает (frame: HxWx3 uint8 | None, ok: bool).'''
        raise NotImplementedError

    def close(self):
        pass


class FramesDirSource(FrameSource):
    '''Читает кадры из каталога (png/jpg), кадры сортируются по имени.'''

    def __init__(self, directory, fps=15.0, loss_probability=0.0, rng=None, loop=True):
        self.directory = pathlib.Path(directory)
        if not self.directory.is_dir():
            raise FrameSourceError('каталог кадров не найден: %s' % self.directory)
        self.files = []
        for ext in ('*.png', '*.jpg', '*.jpeg', '*.bmp'):
            self.files.extend(glob.glob(str(self.directory / ext)))
        self.files = sorted(self.files)
        if not self.files:
            raise FrameSourceError('в каталоге нет файлов кадров (png/jpg): %s' % self.directory)
        self.fps = float(fps)
        self.loss_probability = float(loss_probability)
        self.rng = rng if rng is not None else np.random.default_rng(20261223)
        self.loop = loop
        self.pos = 0
        self.frame_id = 0

    def read(self):
        if self.pos >= len(self.files):
            if not self.loop:
                return None, False
            self.pos = 0
        self.frame_id += 1
        if self.loss_probability > 0 and self.rng.random() < self.loss_probability:
            self.pos += 1
            return None, False  # имитация потери кадра
        import matplotlib.image as mpimg
        frame = mpimg.imread(self.files[self.pos])
        self.pos += 1
        if frame.ndim == 2:
            frame = np.stack([frame] * 3, axis=-1)
        if frame.shape[-1] == 4:
            frame = frame[:, :, :3]
        if frame.dtype != np.uint8:
            frame = np.clip(np.asarray(frame, dtype=np.float64) * 255.0, 0, 255).astype(np.uint8)
        return frame, True


class RtspSource(FrameSource):
    '''RGB-поток по RTSP (MediaMTX, cam-module). Требует opencv-python.

    При обрыве потока источник переподключается с интервалом 2 с и
    ведёт счётчик пропущенных кадров (skipped); read() никогда не
    бросает исключений при потере сети — возвращает (None, False).
    Если opencv-python-headless не установлен, конструктор поднимает
    FrameSourceError с русской инструкцией по установке.'''

    RECONNECT_S = 2.0

    def __init__(self, url, fps=15.0, **kw):
        try:
            import cv2  # type: ignore
        except ImportError as exc:
            raise FrameSourceError('источник rtsp требует OpenCV, но opencv-python (cv2) не установлен. Установите: pip install opencv-python-headless, либо переключите source.type на frames (каталог кадров) для стенда без сети.') from exc
        self.url = url
        self.fps = float(fps)
        self.cap = None
        self.skipped = 0      # пропущенных кадров с последнего успешного
        self.errors = 0       # неудачных переподключений
        self._next_reconnect = 0.0
        self._open()

    def _open(self):
        try:
            import cv2  # type: ignore
        except ImportError:
            return False
        try:
            self.cap = cv2.VideoCapture(self.url)
            if not self.cap.isOpened():
                self.cap.release()
                self.cap = None
                return False
            self.skipped = 0
            return True
        except Exception:
            self.cap = None
            return False

    def _disconnect(self):
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass
        self.cap = None

    def _maybe_reconnect(self):
        now = time.monotonic()
        if now < self._next_reconnect:
            return
        self._next_reconnect = now + self.RECONNECT_S
        if not self._open():
            self.errors += 1

    def read(self):
        if self.cap is None:
            self._maybe_reconnect()
            self.skipped += 1
            return None, False
        try:
            ok, frame = self.cap.read()
        except Exception:
            ok, frame = False, None
        if not ok:
            self._disconnect()
            self._maybe_reconnect()
            self.skipped += 1
            return None, False
        import cv2  # type: ignore
        try:
            return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB), True
        except Exception:
            self.skipped += 1
            return None, False

    def close(self):
        self._disconnect()

    def get_state(self):
        return {'driver': 'rtsp', 'url': self.url, 'connected': self.cap is not None,
                'skipped': self.skipped, 'errors': self.errors}



class VideoFileSource(FrameSource):
    '''Видеофайл как источник кадров. Требует opencv-python.'''

    def __init__(self, path, fps=15.0, **kw):
        try:
            import cv2  # type: ignore
        except ImportError as exc:
            raise FrameSourceError('источник video требует OpenCV, но opencv-python (cv2) не установлен. Установите: pip install opencv-python-headless, либо переключите source.type на frames (каталог кадров).') from exc
        self.cap = cv2.VideoCapture(str(path))
        if not self.cap.isOpened():
            self.cap.release()
            raise FrameSourceError('не удалось открыть видеофайл: %s' % path)
        self.fps = float(fps)

    def read(self):
        ok, frame = self.cap.read()
        if not ok:
            return None, False
        import cv2  # type: ignore
        return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB), True

    def close(self):
        self.cap.release()


class MockFrameSource(FrameSource):
    '''Фальшивый источник кадров для тестов без камеры: выдаёт заданный
    кадр по шаблону (True — кадр, False — пропуск), паттерн циклический.'''

    def __init__(self, frame, pattern=None):
        self.frame = frame
        self.pattern = list(pattern) if pattern else [True]
        self.reads = 0
        self.skipped = 0

    def read(self):
        self.reads += 1
        ok = self.pattern[(self.reads - 1) % len(self.pattern)]
        if not ok:
            self.skipped += 1
            return None, False
        return self.frame, True


def make_source(cfg, overrides=None):
    '''Создаёт источник кадров по конфигурации и аргументам командной строки.'''
    overrides = overrides or {}
    src = dict(cfg['source'])
    src.update({k: v for k, v in overrides.items() if v is not None})
    stype = src.get('type', 'frames')
    fps = float(src.get('fps', 15))
    loss = float(src.get('frame_loss_probability', 0.0))
    if stype == 'rtsp':
        url = src.get('rtsp_url') or cfg.get('camera', {}).get('rtsp_url')
        if not url:
            raise FrameSourceError('source.rtsp_url не задан')
        return RtspSource(url, fps=fps)
    if stype == 'video':
        if not src.get('video_path'):
            raise FrameSourceError('source.video_path не задан')
        return VideoFileSource(src['video_path'], fps=fps)
    return FramesDirSource(src.get('frames_dir', ''), fps=fps, loss_probability=loss)