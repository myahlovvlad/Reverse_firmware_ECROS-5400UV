# ECROS-5400UV · виртуальный прибор на Renode

Стенд исполняет оригинальную прошивку V0.5.07 RTC на модели STM32F107VCT6. Версия Renode из проверенного прогона — 1.16.0. Виртуальный LCD получает байты от прошивки через GPIO, а кнопки замыкают контакты смоделированной матрицы.

## Воспроизведение

Нужны Python 3.10+ и Renode на `PATH`. Поместите `UV5400V0.5.07_RTC.hex` в корень клона. Скрипты проверяют SHA-256 образа. Для панели требуется Tkinter из поставки Python.

```powershell
python -m emulator.uv5400_panel --image UV5400V0.5.07_RTC.hex
python -m emulator.uv5400 --verify-menu
python -m emulator.uv5400 --verify-menu --skip down
```

После загрузки и диагностики дождитесь экрана прогрева. `ESC` пропускает его. Затем `↑` и `↓` перемещают выделение, а `ENTER` открывает выбранный пункт. Для возврата из `Photometric` дождитесь окончания `BLANK`.

## Результаты

- [Карта адресов и границы модели](firmware_reconstruction/uv5400_v0.5.07.md).
- [Прогон со сбросом прогрева через ESC](emulator/traces/uv5400_menu_esc/renode.log), [метаданные и байты кадров](emulator/traces/uv5400_menu_esc/frames.json).
- [Прогон с пропуском прогрева через ↓](emulator/traces/uv5400_menu_down/renode.log), [метаданные и байты кадров](emulator/traces/uv5400_menu_down/frames.json).
- [Прогон с автоматическим выходом из прогрева](emulator/traces/uv5400_menu_accelerated/renode.log), [метаданные и байты кадров](emulator/traces/uv5400_menu_accelerated/frames.json).
- [Прогрев](emulator/traces/uv5400_menu_esc/warmup.png), [главное меню](emulator/traces/uv5400_menu_esc/menu.png), [фотометрия](emulator/traces/uv5400_menu_esc/photometric.png).

Внешняя SPI Flash начинается пустой, поэтому оригинал использует английский язык и значения по умолчанию. Показания АЦП и поведение датчиков положения заданы тестовым профилем. Стенд ускоряет TIM4 при самодиагностике, чтобы сократить время прохода привода. Кнопка `MENU` панели использует контакт возврата `ESC`. Самостоятельный аппаратный код `MENU` требует подтверждения.

В режиме `python -m emulator.uv5400 --verify-menu --accelerate-warmup` частота SysTick временно увеличена в 16 раз. В прогоне экран прогрева сохранялся при 1 182 470 мс по счётчику прошивки, а при 1 247 470 мс было видно главное меню. За это время клавиши не подавались. Полный прогон с `--wait-warmup` при обычном SysTick достиг экрана прогрева и истёк по лимиту выполнения.

## Редактор русского словаря

```powershell
python -m emulator.uv5400_localization editor
```

Найдите строку по ID или тексту, отредактируйте русский вариант, выберите экран и нажмите **Показать на LCD**. Предпросмотр запускает автоматически собранный временный HEX с исходным приложением в Renode. Кнопки **Сохранить словарь** и **Экспорт HEX** создают JSON и отдельный Intel HEX.

```powershell
python -m emulator.uv5400_localization extract uv5400-dictionary.json
python -m emulator.uv5400_localization export emulator/examples/uv5400-ru-photometric.json uv5400-ru.hex
python -m emulator.uv5400_localization preview uv5400-ru.hex photometric-mode emulator/traces/uv5400_localization/photometric-mode
```

Экспорт проверяет SHA-256 оригинала и отказывается записывать поверх существующего файла. Русский язык по умолчанию применяется при заводской инициализации. Устройство с сохранённой конфигурацией берёт язык из неё. Для сохранения прежнего заводского языка при экспорте укажите `--keep-language-default`.

Сценарий из письма проверен на двух строках **«Одна λ»** и **«Несколько λ»**. [Кадр LCD](emulator/traces/uv5400_localization/photometric-mode/lcd.png) · [Журнал Renode](emulator/traces/uv5400_localization/photometric-mode/renode.log)

## Русская сборка и проекты LCD-bitmap IDE

Обновлённая сборка подтверждает каждую длину волны клавишей **ВВОД**. Кнопка **Готово · к обнулению** возвращает из списка в фотометрию. В Renode проверены отклонение значения вне диапазона, отмена, четыре подтверждения, печать, штатное сохранение и повторное открытие четырёх измерений. Терминал EXE использует виртуальный USART3 или выбранный COM-порт. [Обновлённый Windows EXE](build/ECROS-5400UV-Emulator.exe) · [Исправленный HEX](emulator/traces/uv5400_routes/release/UV5400V0.5.07_RTC-ru-routes.hex) · [Распечатки после перезапуска](emulator/traces/uv5400_persistence/restart/open/index.html) · [Матрица маршрутов](firmware_reconstruction/uv5400_routes.md)

Поле **Виртуальная проба** переключает отсчёты АЦП для темнового сигнала, холостой пробы, двух стандартов и образца. Сохранение и повторное открытие ряда кинетики также проверены через штатное меню. [Каталог сценариев](ECROS-5400_FSM_RU_v3/scenarios.html) · [Отчёт кинетики после повторного открытия](emulator/traces/uv5400_routes/release/kinetics-storage-retry/kinetics-reopened.csv)

Панель сохраняет внутреннюю SPI Flash между запусками. Профили разделены по HEX и хранятся в `%LOCALAPPDATA%/ECROS-5400UV`. Для изолированного прогона укажите `--state-dir`. В двух отдельных запусках собранного EXE подтверждено побайтовое совпадение CSV для фотометрии, количественного анализа и кинетики. [Результат проверки перезапуска](emulator/traces/uv5400_persistence/restart/verification.json) · [Расположение памяти и сценарии исключений](firmware_reconstruction/uv5400_routes.md#память-между-запусками)

Для запуска панели из исходников с выбором COM требуется `pyserial`. Утилита сервисной загрузки через UART использует STM32CubeProgrammer CLI. [Разбор UART и порядок загрузки](firmware_reconstruction/uv5400_interfaces.md)

- Для запуска EXE нужен Renode на `PATH`. [Архивная сборка до исправления многоволнового ввода](emulator/traces/uv5400_ru_requested/release/ECROS-5400UV-Emulator.exe)
- [HEX с русским LCD и заставкой](emulator/traces/uv5400_ru_requested/release/UV5400V0.5.07_RTC-ru-logo.hex) и [HEX с печатью CP866](emulator/traces/uv5400_ru_requested/release/UV5400V0.5.07_RTC-ru-logo-cp866.hex). Обновлены 51 словарная строка и семь надписей вне словаря. Заставка «ЭКРОСХИМ» проверена по 8 192 пикселям после запуска. [Кадр заставки](emulator/traces/uv5400_ru_requested/release/receipts/logo.png) · [Прогрев](emulator/traces/uv5400_ru_requested/release/receipts/warmup.png)
- [Предпросмотр печати и CSV](emulator/traces/uv5400_ru_requested/release/receipts/index.html) содержит четыре отчёта с живого прогона Renode. Выгрузка CSV опирается на строки USART2. В нескольких длинах волн штатная прошивка вернула четыре строки по 656,1 нм. В количественном анализе концентрация осталась `nan` при двух одинаковых отсчётах. [Метаданные прогона](emulator/traces/uv5400_ru_requested/release/receipts/receipts.json)
- Три проекта открываются командой **Файл → Открыть проект** в LCD-bitmap IDE. Объекты LCD редактируются на холсте. Сценарии доступны в **Проверка и поставка → Выполнение → Сценарии**. [Renode EN](ECROS-5400_FSM_RU_v3/ECROS-5400UV-Renode_EN.lcdproj) · [Renode RUS](ECROS-5400_FSM_RU_v3/ECROS-5400UV-Renode_RUS.lcdproj) · [Модифицированный RUS](ECROS-5400_FSM_RU_v3/ECROS-5400UV-modify_RUS.lcdproj) · [26 результатов проверки](emulator/traces/uv5400_ru_requested/release/ide-validation.json)
- [Атлас кадров](emulator/traces/uv5400-screen-atlas.html) содержит оригинальные и русифицированные кадры с LCD ID. [Словарь EN/RU](ECROS-5400_FSM_RU_v3/glossary.html) связывает формулировки со строками HEX. [Карта CLI, UART, принтера и служебных экранов](firmware_reconstruction/uv5400_interfaces.md) включает все 57 обработчиков и позиции LCD для строк 62–72.

В каждом проекте IDE по 318 экранов. Из них 35 связаны с кадрами Renode и проверенными переходами, включая фотометрию A, %T и E, список длин волн и вход в количественный анализ, кинетику и настройки. Остальные содержат заставку и архивные макеты. Модифицированный проект дополнительно воспроизводит пять сценариев панели. Перенос новой измерительной логики, физический USB и проверка на принтере остаются отдельными работами.

## Многоволновая C-реконструкция

```powershell
python firmware_reconstruction/uv5400/verify.py --output emulator/traces/uv5400_multiwavelength
```

Тестовый ELF выполняет C-автомат на Cortex‑M3 в Renode. Он проходит обнуление, замер по четырём длинам волн, отмену ввода и прерывание серии с обработкой сохранения. Модель подаёт контрольные отсчёты и подтверждения периферии. [Контракт и результаты](firmware_reconstruction/uv5400/README.md)
