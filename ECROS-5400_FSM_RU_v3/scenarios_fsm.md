# Пользовательские маршруты ECROS-5400UV

[Кадры и проверки по фазам](scenarios.html) · [Реестр сценариев JSON](scenarios.json)

Кадр «До» фиксирует контекст и исходные данные. «В процессе» фиксирует выполняемую операцию, ввод или промежуточную точку. «Результат» фиксирует наблюдаемый исход. Для операций, которые допускают отказ или отмену, каждый исход требует отдельной проверки. Для мгновенного перехода достаточно кадров по обе стороны события.

Маршруты ниже задают поведение для проверки. В карточках указано, что уже видно в Renode или в архиве проекта. Границы ввода и детали штатных кнопок уточняются на исходном HEX.

## Фотометрия · одна длина волны

**PH-LAMBDA, PH-A, PH-T, PH-E, PH-ZERO-A/T/E, PH-RUN-A/T/E, PH-PAR, PH-STORE, PH-USB, PH-PRINT и PH-OPEN**

```mermaid
stateDiagram-v2
    state "Фотометрия" as Ready
    state "Ввод λ" as Lambda
    state "Установка λ" as Moving
    state "Выбор величины" as Parameter
    state "Ввод усиления" as Gain
    state "Эталон на выбранном λ" as Blank
    state "Обнуление" as Zero
    state "Ошибка обнуления" as ZeroError
    state "Готовность · A, %T или E" as Sample
    state "Измерение пробы" as Reading
    state "Строки результатов" as Results
    state "Ошибка или остановка" as ReadError
    state "Выбор действия со строкой" as Row
    state "Подтверждение сохранения" as Save
    state "Внутренняя память" as Internal
    state "Внешний USB" as USB
    state "Имя и запись" as Write
    state "Файл записан" as Written
    state "Ошибка записи" as WriteError
    state "Подтверждение печати" as Print
    state "Предпросмотр печати" as Preview
    state "Ошибка печати" as PrintError
    state "Файлы · Фотометрия" as Files
    state "Открытие выбранного файла" as Open
    state "Сохранённые результаты" as Saved
    state "Пустой список или ошибка чтения" as OpenError

    [*] --> Ready
    Ready --> Lambda: λ → одна длина волны
    Lambda --> Lambda: Неверное значение
    Lambda --> Moving: ВВОД допустимого λ
    Lambda --> Ready: ВЫХОД сохраняет прежнее λ
    Moving --> Ready: Длина волны установлена
    Ready --> Parameter: ПАРАМЕТР
    Parameter --> Ready: A · ВВОД и возврат
    Parameter --> Ready: %T · ВВОД и возврат
    Parameter --> Gain: E · ВВОД
    Gain --> Gain: Выбор 1–8 · ВВОД применяет значение
    Gain --> Parameter: ВЫХОД из усиления

    Ready --> Blank: Установлен эталон
    Blank --> Zero: НОЛЬ
    Zero --> Sample: Успех
    Zero --> ZeroError: Ошибка
    ZeroError --> Zero: Повтор НОЛЬ
    Sample --> Reading: Установить пробу · ВВОД и СТАРТ/СТОП
    Reading --> Results: Строка зафиксирована
    Reading --> ReadError: Остановлено или отказ
    ReadError --> Results: Есть завершённые строки
    ReadError --> Sample: Нет завершённых строк
    Results --> Reading: Следующая параллель
    Results --> Row: Выбрать строку
    Row --> Reading: Повторить
    Row --> Results: Удалить или отменить

    Results --> Save: ВЫХОД
    Save --> Results: Отмена
    Save --> Internal: Да · память
    Save --> USB: Да · USB
    Internal --> Write: Имя подтверждено
    USB --> Write: Подключён · имя подтверждено
    USB --> WriteError: USB отсутствует
    Write --> Written: Запись завершена
    Write --> WriteError: Сбой записи / USB отключён
    WriteError --> Results: Результаты доступны для повтора
    Written --> Results: Возврат
    Results --> Print: ПЕЧАТЬ
    Print --> Results: Нет
    Print --> Preview: Да · виртуальный принтер
    Print --> PrintError: Принтер недоступен
    Preview --> Results: Закрыть
    PrintError --> Results: Повтор возможен

    Ready --> Files: Настройки → Файлы
    Results --> Files: ФАЙЛ
    Files --> Open: Выбрать запись
    Files --> OpenError: Нет записей
    Open --> Saved: Прочитан корректный файл
    Open --> OpenError: Файл не читается
    Saved --> Files: ВЫХОД
    OpenError --> Files: Назад
```

При выборе E прошивка открывает Gain. ВВОД применяет усиление на этом экране. Режим, λ и усиление нужно фиксировать вместе со снимками. В ветках отказа и прерывания проверяется реакция оригинала. Правило обработки прерванной многоволновой серии согласовано отдельно.

Для A, %T и E в Renode проверена цепочка «НОЛЬ → экран BLANK → рабочий экран → ВВОД → пустая таблица → СТАРТ/СТОП → заполненная строка». Числа получены на виртуальном АЦП. Из таблицы кнопка ВЫХОД открывает `Save?`, ФАЙЛ открывает список, а ПЕЧАТЬ открывает `Print Data`. Выбор «Нет» в диалоге печати возвращает в таблицу.

## Количественный анализ

**QU-CURVE, QU-STANDARDS, QU-ZERO, QU-STANDARD-RUN, QU-CURVE-FILE, QU-COEFFICIENTS, QU-SAMPLE-ZERO, QU-SAMPLE-RUN и QU-RESULT-FILE**

```mermaid
stateDiagram-v2
    state "Меню количественного анализа" as Menu
    state "Новая градуировка · λ, кювета, A/%T" as Config
    state "m стандартов, C₁…Cₘ, n параллелей и регрессия" as Standards
    state "Обнуление перед стандартами" as ZeroStd
    state "Измерение стандарта j, повтор k" as MeasureStd
    state "График и коэффициенты" as Curve
    state "Загрузка кривой" as Load
    state "Новые или загруженные коэффициенты" as Coeff
    state "Параметры пробы" as Sample
    state "Обнуление перед пробой" as ZeroSample
    state "Измерение пробы i" as MeasureSample
    state "Концентрация и статистика" as Results
    state "Сохранение / открытие / печать" as Files
    state "Ошибка или прерывание" as Error

    [*] --> Menu
    Menu --> Config: Новая кривая
    Config --> Standards: Параметры приняты
    Standards --> Standards: Исправить поле или отменить правку
    Standards --> ZeroStd: Установить холостую пробу
    ZeroStd --> MeasureStd: Ноль принят
    ZeroStd --> Error: Ошибка обнуления
    MeasureStd --> MeasureStd: Следующий повтор или стандарт
    MeasureStd --> Curve: Все пары j, k измерены
    MeasureStd --> Error: Ошибка сигнала или расчёта
    Curve --> Curve: Сохранить кривую
    Curve --> Sample: Анализ по кривой
    Menu --> Load: Открыть кривую
    Load --> Curve: Кривая прочитана
    Load --> Error: Файл не читается
    Menu --> Coeff: Коэффициенты
    Coeff --> Sample: Готовая конфигурация
    Sample --> ZeroSample: Холостая проба · НОЛЬ
    ZeroSample --> MeasureSample: Ноль принят · установить пробу
    ZeroSample --> Error: Ошибка обнуления
    MeasureSample --> MeasureSample: Следующая параллель
    MeasureSample --> Results: Серия завершена
    MeasureSample --> Error: Прерывание / ошибка
    Results --> Files: Память, USB или печать
    Files --> Results: После операции
    Error --> Menu: Назад
```

Практический сценарий из архива использует четыре стандарта и три параллели. Минимально допустимое число стандартов проверяется для выбранного вида регрессии. Градуировка и анализ пробы имеют самостоятельные стадии обнуления.

## Кинетика

**KI-TIME, KI-LAMBDA, KI-BOUNDS, KI-ZERO, KI-RUN и KI-FILE**

```mermaid
stateDiagram-v2
    state "Кинетика · настройки A/%T/E, λ, шкалы и времени" as Config
    state "Предупреждение о неверном параметре" as Validation
    state "Обнуление с эталоном" as Zero
    state "Ошибка обнуления" as ZeroError
    state "Готовность к запуску" as Start
    state "Набор ряда с заданным шагом" as Running
    state "График" as Graph
    state "Таблица" as Table
    state "Прерванная серия / ошибка" as Interrupted
    state "Сохранение в память или USB" as Save
    state "Файлы · Кинетика" as Files

    [*] --> Config
    Config --> Config: ВЫХОД из поля · отмена правки
    Config --> Validation: Недопустимое значение
    Validation --> Config: Исправить
    Config --> Zero: НОЛЬ
    Zero --> Start: Ноль получен
    Zero --> ZeroError: Отказ
    ZeroError --> Zero: Повтор НОЛЬ
    Start --> Running: СТАРТ/СТОП после установки пробы
    Running --> Running: Следующая точка по таймеру
    Running --> Graph: Истекла длительность
    Running --> Interrupted: Остановка или ошибка
    Interrupted --> Table: Есть точки для просмотра
    Graph --> Table: Просмотреть точки
    Table --> Graph: Вернуться к графику
    Table --> Save: ФАЙЛ · выбрать носитель
    Graph --> Save: ФАЙЛ · выбрать носитель
    Save --> Table: Запись завершена или отменена
    Files --> Graph: Открыть запись
```

В сценарии KI-RUN снимаются первая, промежуточная и последняя точки. Для остановки и ошибки фиксируется отдельный исход, а для сохранённой серии сверяется соответствие времён у таблицы и графика.

## Многоволновой режим

**MW-CONFIG, MW-ZERO, MW-RUN и MW-FILE**

```mermaid
stateDiagram-v2
    state "Величина и λ₁…λₚ" as Setup
    state "Обнуление по всем λ" as Zero
    state "Ноль недействителен" as Invalid
    state "Ожидание пробы" as Ready
    state "Измерение λᵢ" as Run
    state "Завершённая таблица" as Done
    state "Измерение прервано" as Partial
    state "Сохранить / отбросить / остаться" as Leave
    state "Файл с λ и результатами" as File

    [*] --> Setup
    Setup --> Setup: ВЫХОД из поля · отменить правку
    Setup --> Zero: НОЛЬ с холостой пробой
    Zero --> Zero: Следующая λ
    Zero --> Ready: Ноль принят для всех λ
    Zero --> Invalid: СТАРТ/СТОП или отказ
    Invalid --> Zero: Повторить все λ
    Ready --> Run: СТАРТ/СТОП или ВВОД
    Run --> Run: Следующая λ · ВЫХОД показывает подсказку
    Run --> Done: Последняя строка готова
    Run --> Partial: СТАРТ/СТОП · оставить завершённые строки
    Run --> Leave: MENU · прервать и обработать несохранённые строки
    Leave --> Partial: Остаться
    Leave --> File: Сохранить
    Leave --> [*]: Отбросить
    Done --> File: Сохранить
    Partial --> File: Сохранить с пометкой
    Partial --> Ready: Следующая серия начнётся с λ₁
```

Для двойника согласованы последовательное обнуление, запуск после смены пробы и сохранение завершённых строк при остановке. Открытый файл должен воспроизводить длины волн и признаки частичного результата.

В Renode исходный HEX показал ввод четырёх разных λ, а после подтверждения и возврата в список все четыре строки показывали 656,1 нм. Обнуление и запуск вывели четыре результата с этим же λ. Сценарий двойника проверяет, что подтверждённые длины волн применяются отдельно для каждой строки.

## Настройки, файлы и подключения

```mermaid
stateDiagram-v2
    state "Настройки" as Settings
    state "Измерение тёмного тока" as Dark
    state "Движение и поиск пика" as Calibrate
    state "Новые значения / применённая поправка" as Success
    state "Отказ операции" as Failure
    state "Дата и время · правка" as Clock
    state "Сброс · подтверждение" as Reset
    state "Сброс выполняется" as ResetRunning
    state "О системе" as About
    state "Навигатор · память или USB" as FileBrowser
    state "Группа файлов" as Group
    state "Чтение выбранного файла" as Open
    state "Результаты и параметры файла" as Results
    state "Нет файла или ошибка чтения" as OpenError

    [*] --> Settings
    Settings --> Dark: Темновой ток · обновить
    Settings --> Calibrate: Калибровка λ
    Dark --> Success: Измерение завершено
    Dark --> Failure: Ошибка АЦП или сигнала
    Calibrate --> Success: Пик обнаружен
    Calibrate --> Failure: Пик не найден
    Success --> Settings: ВЫХОД
    Failure --> Settings: ВЫХОД или повтор
    Settings --> Clock: Дата и время
    Clock --> Clock: Неверная дата · исправить
    Clock --> Settings: Сохранить или отменить
    Settings --> Reset: Сброс
    Reset --> Settings: Нет
    Reset --> ResetRunning: Да
    ResetRunning --> [*]: Завершение сброса
    Settings --> About: ВВОД
    About --> Settings: ВЫХОД
    Settings --> FileBrowser: Файлы
    FileBrowser --> Group: Фотометрия / Колич. анализ / Кинетика / Многоволновый
    Group --> Open: Выбрать и открыть
    Group --> OpenError: Список пуст
    Open --> OpenError: Неверный файл
    Open --> Results: Чтение завершено
    Results --> Group: ВЫХОД
    OpenError --> Group: Назад
```

| Сценарий | До | В процессе | Результат |
|---|---|---|---|
| SE-DARK | Предыдущие значения тёмного тока | Обновление по каналам | Новая таблица или отказ |
| SE-CAL | Вход в калибровку λ | Движение и поиск пика | Поправка применена или калибровка отклонена |
| SE-TIME | Текущие дата и время | Ввод, отказ проверки или отмена | Принятые значения в настройках и меню |
| SE-RESET | Подтверждение «Нет / Да» | Сброс в отдельной копии состояния | Отмена либо состояние после сброса |
| SE-ABOUT | Выбран пункт «О системе» | Мгновенный переход | Модель, версия и дата |
| FI-GROUPS / FI-ACTIONS | Память или USB, группа файлов | Выбор, чтение или операция с файлом | Данные, пустой список или ошибка |
| IO-USB | Виртуальный USB отключён или подключён | Подключение, запись, отключение во время записи | Доступный для скачивания файл или отказ |
| IO-PRINT | Выбрана виртуальная очередь | Печать, отмена или отключение | Предпросмотр с русскими подписями либо отказ |
| IO-PC | Терминал отключён | Подключение, команда, ответ и отключение | Журнал обмена, ошибка связи или неизвестная команда |

В файловых сценариях проверяются результаты фотометрии, кривые, результаты и коэффициенты количественного анализа, ряды кинетики и многоволновые результаты. Для многоволнового файла сверяются значения каждой λ в открытом результате.

В первой версии подключения выполняются в песочнице. Для приёмки достаточно виртуального терминала, предпросмотра печати и скачиваемого файла.

## Запись прогона

Для каждого исхода сохраняются ID сценария, параметры, последовательность кнопок и событий, идентификатор LCD-состояния и время в Renode. Для файлового сценария нужны имя, носитель и содержимое результата. Прогон терминала содержит команду и ответ. Прогон печати содержит текст и предпросмотр. Сверка двойника воспроизводит эти же входные данные.
