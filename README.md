# AgroMonitor_lighting_study

Научно-техническое исследование, ПО и отчёт по адаптивной системе освещения роботизированного комплекса «АгроМонитор» (договор № 43-26-НЦМУ от 14.12.2026, срок сдачи 25.12.2026).

Дата: 2026-12-23. Все числовые параметры — сценарные допущения (inputs/agromonitor_parameters.json, parameters_are_hypothetical=true). SEED=20261223.

## Ключевые результаты (для сдачи по ТЗ)

- **Отчёт**: Отчет_НТО_АгроМонитор_43-26-НЦМУ.docx (80 страниц) и .pdf; исходный Markdown — report/ и report_final.md.
- **ПО**: code/agrolight/ — Python-модуль v0.1.0-20261223 (ручной/автоматический режим, пределы, журнал, плавные рампы) + единое GUI `code/agrolight/gui.py`: демо-режим (стенд и вольер 24×12 м с движущейся камерой) и реальный режим (RTSP + Effilux/ESP32) в одном окне с переключателем; самопроверки: `../.venv/bin/python -m agrolight.main --self-test` и `../.venv/bin/python agrolight/gui.py --selftest` (из каталога code/).
- **Протокол испытаний**: report/appendix/protokol.md (по шаблону 03; имитационный прогон).
- **Покадровые данные**: experiments/demo/frame_data.csv (240 строк, формат шаблона 04) + summary.csv + кадры/разметка/обнаружения/журналы.
- **Акт сдачи-приёмки (шаблон)**: Акт_сдачи_приемки_43-26-НЦМУ.docx.
- **Проверка**: report/review_report.md (35 проверок, вердикт «готов к сдаче с оговорками»).

## Имитационные результаты (SEED=20261223, НЕ натурные)

| Условие | Режим | Точность | Полнота | F1 | u | Энергия |
|---|---|---|---|---|---|---|
| Слабое равномерное | постоянный | 0,9614 | 0,7467 | 0,8405 | 0,50 | 200,0 Дж |
| Слабое равномерное | адаптивный | 0,9527 | 0,8733 | 0,9113 | 0,78 | 310,3 Дж |
| Неравномерное | постоянный | 0,9821 | 0,7333 | 0,8397 | 0,50 | 200,0 Дж |
| Неравномерное | адаптивный | 0,9744 | 0,7600 | 0,8539 | 0,46 | 183,8 Дж |

## Структура

- inputs/ — исходные данные задания и материалы проекта (архивы NCMU и главы 1–2, презентации)
- blocks/ — расчётные блоки 0–13 исследования (первая итерация)
- report/ — главы отчёта 0–6 + приложения + фигуры
- code/agrolight/ — программный модуль адаптивной подсветки
- code/ — скрипты моделирования и сборки отчёта
- experiments/demo/ — демонстрационные данные (имитационный прогон)
- tables/, plots/ — таблицы и графики расчётов
- references/ — источники по физиологии свиней
- assumptions.json — свод допущений, фактов об оборудовании, результатов проверки
- measurements_needed.md — перечень измерений, которые изменят выводы

## Окружение

- Python расчётов: .venv/bin/python (numpy 2.5.5, scipy 1.18.1, pandas 3.1.2, matplotlib 3.11.2).
- Python для DOCX/PDF: bundled python (python-docx, pypdf).

## Воспроизведение

```bash
cd /Users/akim/Documents/deepseek-harness/default-workspace/AgroMonitor_lighting_study
.venv/bin/python code/blocks_2_5.py && .venv/bin/python code/blocks_6_7.py && .venv/bin/python code/blocks_8_11.py && .venv/bin/python code/blocks_9_10.py
cd code && ../.venv/bin/python -m agrolight.main --self-test && ../.venv/bin/python agrolight/demo_run.py
cd .. && .venv/bin/python code/merge_report.py && /Users/akim/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/bin/python3 code/build_docx.py
```

## Важные ограничения

- Имитационные результаты не являются результатами натурных экспериментов (натурные данные по договору в материалах отсутствуют).
- Расчётные люксы, проценты и скорости не являются нормами для животных и настройками для фермы.
- Безопасные пределы светового воздействия на свиней должны быть установлены профильными специалистами.

## Сборка .exe и .dmg через GitHub Actions

Репозиторий подготовлен: spec-файл AgroLight.spec, requirements.txt, workflow .github/workflows/build.yml, GUI-стенд code/agrolight/gui.py (tkinter, без реального оборудования).

Workflow собирает на каждом push тега v*:
- Windows: AgroMonitorLighting.exe (артефакт AgroLight-win64.zip);
- macOS: AgroMonitorLighting.app внутри AgroLight-macos.dmg;
- Linux arm64 (Raspberry Pi 5): исполняемый файл AgroMonitorLighting (артефакт AgroLight-linux-arm64.tar.gz, задача build-linux-arm64 на ubuntu-24.04-arm).

### Подключение вашего GitHub

1. Создайте на github.com пустой репозиторий (например, AgroMonitorLighting), приватный или публичный.
2. На этом компьютере выполните:
```bash
cd /Users/akim/Documents/deepseek-harness/default-workspace/AgroMonitor_lighting_study
git remote add origin https://github.com/ВАШ_ЛОГИН/AgroMonitorLighting.git
git push -u origin main
git tag v0.1.0 && git push origin v0.1.0
```
3. Сборка запустится автоматически (тег v0.1.0). Скачать exe/dmg: вкладка Actions -> последний прогон -> Artifacts.

Запуск готовых приложений:
- Windows: распаковать zip, запустить AgroMonitorLighting.exe (SmartScreen может предупредить — «Подробнее -> Выполнить в любом случае»).
- macOS: открыть dmg, перетащить AgroMonitorLighting.app в Applications; при первом запуске правый клик по приложению -> «Открыть» (приложение без подписи Apple).
- Raspberry Pi 5 (Ubuntu 24.04, 64-бит): распаковать AgroLight-linux-arm64.tar.gz, запустить ./AgroMonitorLighting (нужна графическая сессия с Tk; для реального режима — камера по `camera.rtsp_url` и порт `/dev/ttyUSB0`).

В демо-окне: выбор сценария (слабое равномерное / неравномерное освещение), ручной/автоматический режим, пределы регулирования, шаг/цикл, плавное гашение, метрики и журнал. Сцена синтетическая — реальное оборудование не требуется.
