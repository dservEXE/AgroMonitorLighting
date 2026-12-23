# Инструкция по установке, подключению и настройке ПО адаптивного управления подсветкой «АгроМонитор»

Версия: **v0.1.0-20261223** (прототип, договор № 43-26-НЦМУ).
Инструкция описывает установку, конфигурацию, запуск в ручном и
автоматическом режимах, подключение к RGB-потоку и контроллеру
подсветки, просмотр журнала и типовые проблемы.

## 1. Требования

- Python 3.9+ (стенд проверен на Python 3.13);
- обязательные пакеты: `numpy`, `scipy`, `matplotlib`; `pandas`
  опционален (для работы с таблицами результатов);
- опционально: `PyYAML` (если отсутствует — используется встроенный
  разбор YAML-подмножества из `config.py`);
- опционально: `opencv-python-headless` — только для источников `rtsp`
  и `video`; для каталога кадров OpenCV не требуется;
- права на запись в каталог установки и каталог журнала.

## 2. Установка

```bash
cd AgroMonitor_lighting_study
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install numpy scipy pandas matplotlib pyyaml
# при необходимости RTSP/видео:
pip install opencv-python-headless
```

Проверка установки — самопроверка всех модулей без камеры и
контроллера:

```bash
cd code
python -m agrolight.main --self-test
```

Ожидаемый результат — `SELF-TEST OK` и отчёты по пяти группам проверок
(анализ/регулятор/рампы/драйверы/симулятор).

## 3. Конфигурация config.yaml

Файл `code/agrolight/config.yaml` — единственный файл настроек. Все
числовые параметры в нём — сценарные стартовые значения, а не нормы.
Основные ключи:

| Ключ | Пример | Назначение |
|---|---|---|
| `source.type` | `frames` / `rtsp` / `video` | тип источника кадров |
| `source.rtsp_url` | `rtsp://192.168.1.100:8554/rgb` | RTSP-адрес (MediaMTX, cam-module) |
| `source.frames_dir` | `experiments/demo/frames/s1_weak_const` | каталог кадров (путь от корня исследования) |
| `source.video_path` | `/data/rec.mp4` | видеофайл для `type: video` |
| `source.fps` | `15` | частота контура, кадров/с |
| `source.frame_loss_probability` | `0.0` | имитация потери кадра (отладка) |
| `analysis.qi.*` | см. файл | параметры суббаллов Qi (блок 7), веса, порог Q* |
| `control.mode` | `auto` | режим по умолчанию |
| `control.manual.intensity` | `0.5` | интенсивность ручного режима (0..1) |
| `control.auto.u_min` / `u_max` | `0.0` / `0.8` | пределы авторегулирования (ТЗ 4.1) |
| `control.auto.target_y50_min` / `_max` | `100` / `220` | целевой диапазон яркости масок, DN |
| `control.auto.f_sat_hard` | `0.03` | жёсткий порог доли пересвета маски |
| `control.auto.hysteresis_u` | `0.025` | гистерезис команды |
| `control.auto.ewma_u` | `0.4` | сглаживание целевой интенсивности |
| `control.auto.rate_limit_per_s` | `0.5` | ограничение скорости du/dt |
| `control.auto.loss_hold_s` | `2.0` | удержание u при потере кадра |
| `control.auto.dim_on_loss_per_s` | `0.2` | скорость плавного гашения (watchdog) |
| `control.auto.dark_frame_y50` | `60` | порог «тёмного кадра» для пробного подъёма |
| `transition.profile` | `quintic` | профиль рампы: linear/cosine/cubic/quintic/exponential |
| `transition.t_ramp_s` | `1.0` | длительность рампы |
| `light.driver` | `sim` / `modbus` / `serial` | драйвер контроллера подсветки |
| `light.modbus.slave` | `16` | адрес контроллера (0x10) |
| `light.modbus.function_code` | `6` | функция 0x06 |
| `light.modbus.register` | `40001` | регистр интенсивности |
| `light.modbus.scale` | `1000` | uint16 = round(u·scale) |
| `light.modbus.port` / `baudrate` | `/dev/ttyUSB0` / `9600` | порт RS-485 и скорость |
| `masks.source` | `synthetic` / `files` / `subprocess` | источник масок |
| `masks.subprocess_cmd` | команда YOLO11 | шаблон команды внешнего детектора |
| `logger.path` / `separator` | `log_agrolight.csv` / `;` | журнал (ТЗ 4.2) |
| `demo.n_frames` / `n_warmup` | `60` / `20` | кадры серии и установления режима |
| `demo.p_max_w` | `100` | сценарная мощность для оценки энергии |

Полный перечень — в комментариях самого файла конфигурации.

## 4. Запуск

### 4.1. Ручной режим (ТЗ 4.1)

```bash
cd AgroMonitor_lighting_study/code
python -m agrolight.main --mode manual --intensity 0.5 \
  --source frames --frames-dir ../experiments/demo/frames/s1_weak_const --frames 10
```

Модуль подаёт заданную интенсивность через рампу и пишет журнал. На
RTSP: `--source rtsp --rtsp-url rtsp://192.168.1.100:8554/rgb` (нужен
opencv).

### 4.2. Автоматический режим (ТЗ 4.1, 4.2)

```bash
python -m agrolight.main --mode auto --u-min 0 --u-max 0.8 \
  --source frames --frames-dir ../experiments/demo/frames/s1_weak_const --frames 60
```

ПО анализирует каждый кадр (яркость, контраст, пересвет, Qi масок),
выбирает интенсивность в пределах [u_min; u_max] и пишет журнал:
время, показатели изображения, команды. Пределы также можно задать в
`config.yaml` (`control.auto.u_min/u_max`) — значения из командной
строки имеют приоритет.

### 4.3. Демонстрационные серии (4 серии × 60 кадров)

```bash
python -m agrolight.demo_run
```

Выходные данные появляются в `experiments/demo/`: кадры
`frames/<серия>/`, разметка `ann/<серия>/`, обнаружения
`det/<серия>/`, журналы `logs/<серия>.csv`, покадровая таблица
`frame_data.csv` (формат шаблона 04), сводка `summary.csv`, рисунок
`report/figures/fig_control_series.png`.

## 5. Подключение к оборудованию

### 5.1. RGB-поток (RTSP, MediaMTX)

Укажите в конфигурации `source.type: rtsp` и `source.rtsp_url` — адрес
потока RGB, который публикует cam-module через MediaMTX. Установите
`pip install opencv-python-headless`. Перед циклом съёмки
зафиксируйте настройки камеры (экспозиция, баланс белого) — метрики
должны быть инвариантны на серии. Проверка потока:

```bash
ffprobe rtsp://192.168.1.100:8554/rgb   # или vlc/ffplay
```

### 5.2. Контроллер подсветки (Modbus RTU, RS-485)

Проектируемый интерфейс: шина RS-485, адрес 0x10, функция 0x06,
регистр 40001 (адрес 0x0000), значение uint16 = round(u·1000) (0…1000
для u = 0…1), CRC16. В прототипе драйвер `light.driver: modbus` —
заглушка: кадр формируется и записывается в журнал/вывод, физический
порт не открывается, поскольку реального контроллера нет. Для работы
с реальным устройством после получения его документации достаточно
заменить класс-заглушку реализацией обмена через
pyserial/minimalmodbus с тем же интерфейсом
`set_intensity(u) -> get_state()`.

Альтернативы: `light.driver: serial` — текстовый кадр `U<value>\r\n`
(UART); USB-контроллер подключается аналогичной заглушкой.

### 5.3. Маски от YOLO11

`masks.source: subprocess` + `masks.subprocess_cmd` — команда внешнего
детектора с подстановками `{image}` и `{out}` (JSON-вывод с масками);
`masks.source: files` — чтение готовых JSON-файлов масок из каталога
(кадр `frame_001.png` ↔ `frame_001.json`).

## 6. Журнал

Журнал — CSV с разделителем ';' (UTF-8), колонки: `timestamp_iso,
mode, frame_id, u_command, u_actual, y50_frame, contrast_frame,
f_sat_frame, n_masks, n_good, qi_min, qi_mean, status, note`.
Просмотр:

```bash
head log_agrolight.csv
python -c "import pandas as pd; print(pd.read_csv('log_agrolight.csv', sep=';').head())"
```

В Excel/LibreOffice: «Данные → Из текста/CSV» → разделитель «;».
Статусы: `manual`, `ok_all`, `partial`, `ambient_violation`,
`no_masks_dark_probe`, `no_masks_bright_down`, `no_frame_hold`,
`watchdog_dim`, `probe_limited`.

## 7. Типовые проблемы

| Признак | Причина и решение |
|---|---|
| `источник rtsp требует OpenCV...` | не установлен opencv-python-headless: `pip install opencv-python-headless` или переключитесь на `source.type: frames` |
| `каталог кадров не найден` / `нет файлов кадров` | проверьте путь `source.frames_dir` (относительно корня исследования) и расширения png/jpg |
| `масок нет` в журнале | проверьте `masks.source` и наличие JSON-файлов в `masks.files_dir`; для subprocess — доступность команды детектора |
| `watchdog_dim` / `no_frame_hold` | потеря кадров: проверьте RTSP-соединение; удержание 2 с, затем плавное гашение — штатная защита |
| `ambient_violation` | фон уже ярче верхней границы: сцена неразрешима светом; экранируйте окно/источник фона или измените целевой диапазон |
| `partial` | часть масок недостижима одним уровнем в пределах u_max: поднимите u_max после валидации или пересмотрите геометрию светильника |
| команда не меняется при малых отклонениях | это гистерезис (0,025) — штатно, подавляет дребезг |
| скорость изменения яркости ограничена | `rate_limit_per_s = 0.5` — штатное ограничение du/dt |
| PyYAML не установлен | не требуется: встроенный разбор YAML-подмножества; поддерживаются вложенные словари, списки, комментарии |

## 8. Ограничения прототипа

- контроллер подсветки реально не существует: команды формируются
  заглушками (Modbus/UART) и не передаются в порт;
- RTSP-источник в стенде заменён каталогом синтетических кадров
  (подписаны «синтетическая иллюстрация»); маски — синтетические или
  из файлов;
- передаточная функция диммирования принята линейной (реальная не
  измерена);
- все пороги и пределы — сценарные, не нормы; перед применением на
  ферме требуется валидация специалистами и полевые испытания по
  протоколу.