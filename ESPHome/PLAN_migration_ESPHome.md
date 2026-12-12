# План міграції регулятора EVROSIT Sit 630 на ESPHome — v2

**Дата:** 2026-12-11; оновлено 2026-12-12 (v3 — після ревії [REVIEW_kotol.md](REVIEW_kotol.md))
**Джерело:** [Arduino/ESP32_Boiler_Control](../Arduino/ESP32_Boiler_Control/) (скетч `ESP32_Boiler`, GitHub: KBADPO/ESP32_Boiler_Control)
**Цільова система:** одна ESP32-C3 SuperMini + ESPHome; Home Assistant — лише налаштування та моніторинг.
**Статус:** v3 — чинна конфігурація: [kotol.yaml](kotol.yaml) (валідовано `esphome config` ESPHome 2026.11.3, «Configuration is valid!»); повний опис логіки: [LOGIC_kotol.md](LOGIC_kotol.md). Розділ 5 цього плану зберігає історичний знімок v2.

---

## 0. Що змінилося відносно v1

| # | Ваше рішення | Як реалізовано в плані |
|---|---|---|
| 1 | Вся автоматизація — на ESP32, через HA лише налаштування | Уся логіка (цикл регулювання, `Situation()`, годинне зміщення, привод серво, логіка пальника) перенесена в ESPHome (lambda в `on_time`/`interval`). В HA — **жодних автоматизацій**, лише сутності налаштувань і дашборд |
| 2 | Створити пристрій «Котел» на новому dashboard | Припущення: `friendly_name: Котел` в ESPHome (пристрій з'явиться в HA автоматично) + **новий дашборд «Котел»** з картками сутностей (розділ 7). Якщо мали на увазі щось інше — скажіть, поправлю |
| 3 | Залишити датчик відхідних газів і його автоматизацію | DS18B20 на газі, опитування 2 с, логіка 🔥/☁ з оригиналу (`2_Boiler_Loop.ino:39-41`) → `binary_sensor` «Пальник» (у v2 називався «Горілка» — перейменовано за рішенням користувача у v3) |
| 4 | Живлення серво через ключ (як SERVO_VCC), щоб клапан можна было крутити вручну | GPIO-switch (**internal** у v3 — без сутності в HA, ревія 4.2), живлення серво **вимкнене між поворотами** та завжди при старті (`restore_mode: ALWAYS_OFF`) — клапан фізично вільний |
| 5 | ESP32-C3 SuperMini, якщо GPIO вистачає | **Вистачає**: потрібно 3 GPIO (сигнал серво, ключ, 1-Wire). Вибрано GPIO4/5/6 (розділ 2). Запасний варіант — ESP32-WROOM (`esp32dev`, піни 16/17/23 як в оригиналі) |
| 6 | При довгій відсутності HA тримати останню задану температуру | Регулювання автономне: `reboot_timeout: 0s` + внутрішній лічильник хвилин (v3, ревія 2.1). `temp_zad` і позиція клапана додатково переживають перезавантаження ESP32 (`restore_value`, розділ 3) |
| 7 | «Для чого флешпам'ять?» — не планував використовувати | **v3: рішення змінено** — запис у флеш дозволено користувачем, але за замовчуванням лише при зміні значення (`restore_value` для двох ентиті + `flash_write_interval: 5min`). Деталі — розділ 3 |

---

## 1. Архітектура

| Де | Що робить |
|---|---|
| **ESP32 (ESPHome)** | Опитування 3× DS18B20; цикл регулювання (`dif`/`trend`/`Situation()`); годинне зміщення заданої температури; привід серво (таблиця імпульсів + ключ живлення); логіка пальника 🔥/☁; час через SNTP |
| **Home Assistant** | Сутності налаштувань: режим, задана температура, цикл, години `hour_down`/`hour_up`, позиція клапана; моніторинг температур; дашборд «Котел» |

Принцип: ESP32 — повноцінний автономний контролер. HA може бути вимкнений/перезапущений — регулювання не зупиняється. Зміна налаштувань через HA миттєво надходить до ESPHome (API) і застосовується наступним циклом.

Прибрано з оригиналу (за вимогою v1): TFT-дисплей, кнопки, RGB-светлодіод, ESP-NOW (плати Room/Outdoor), MQTT, ThingSpeak, IFTTT, Bluetooth/Telnet, ArduinoOTA (замінює ESPHome OTA).

---

## 2. Плата та піни

### Висновок: ESP32-C3 SuperMini підходить

Потрібно всього 3 GPIO. Доступні на C3: **0, 1, 3, 4, 5, 6, 7, 10, 20, 21**.
Не можна використовувати:
- GPIO 2, 8, 9 — strapping-піни (впливають на режим завантаження);
- GPIO 18, 19 — USB (на SuperMini це роз'єм прошивки);
- GPIO 12–17 — SPI-флеш (з'єднання пам'яті).

### Таблиця призначення пінів

| Функція | ESP32-C3 SuperMini | Запасний варіант ESP32-WROOM (піни оригиналу) |
|---|---|---|
| Сигнал серво (LEDC, 50 Гц) | **GPIO4** | GPIO16 (`SERVO_PIN`) |
| Ключ живлення серво (інвертований) | **GPIO5** | GPIO17 (`SERVO_VCC`) |
| Шина 1-Wire (3× DS18B20) | **GPIO6** | GPIO23 (`DS18B20_PIN`) |

Резерв: GPIO0/1/3 (UART), GPIO7/10 (можна використати пізніше).

### Налаштування плати

```yaml
esp32:
  board: nologo_esp32c3_super_mini   # "Nologo ESP32C3 SuperMini"
```

**Перевірено (ESPHome 2026.11.3):** дошка `nologo_esp32c3_super_mini` ІСНУЄ в списку BOARDS ESPHome (`boards.py`, «Nologo ESP32C3 SuperMini», варіант ESP32-C3, `flash_size: 4MB` підставляється автоматично) — пункт 1.3 ревії виявся хибним. Запасний варіант на випадок старішої версії ESPHome: `board: esp32-c3-devkitm-1` (той самий чіп ESP32-C3).
Для ESP32-WROOM-32: `board: esp32dev` + піни 16/17/23.

### Особливості ESP32-C3
- WiFi лише 2.4 ГГц (5 ГГц немає — для регулятора не критично).
- Прошивка через USB-порт (USB-Serial-JTAG; конвертер CH340 не потрібен).
- Якщо прошивка не запускається — додайте `flash_size: 4MB` у блок `esp32`.

---

## 3. Флеш-пам'ять: навіщо вона була в проєкті і як використовується у v3

### Навіщо NVS був в оригіналі
Arduino-проєкт зберігав налаштування в NVS (`Preferences`): `temp_zad`, `control_mode`, `position`, `turn_counter` — щоб після перезавантаження ESP32 відновити останні значення. План v1 відтворював це через `restore_value`/`restore` в ESPHome.

### Рішення (v2 → v3)
- **v2:** флеш-пам'ять не використовувати → всі `restore`/`restore_value` прибрано з конфігурації.
- **v3 (чинне рішення):** користувач дозволив запис у флеш (NVS), але **зі зменшеною частотою — запис лише при зміні значення**. Реалізовано так:
  - `restore_value: true` лише для `temp_zad` (задана температура) і `valve_position` (позиція клапана) — двох ентиті, які змінюються рідко і критичні для безпеки;
  - `preferences: flash_write_interval: 5min` — ESPHome батчить зміни в один запис (дефолт 1 хв);
  - ключовий механізм (перевірено у `template_number.cpp`): запис у pref виконується **лише в `control()`**, тобто при реальній зміні значення; `publish_state()` з лямбди нічого не зберігає. Регулювання v3 змінює позицію через дію `number.set` → `control()` → publish + save (деталі — LOGIC_kotol.md, розділ 4.1).

### Практичні наслідки (v3)
1. **HA недоступна/перезапущена** — ESP32 продовжує працювати автономно (`reboot_timeout: 0s` + внутрішній лічильник хвилин); ваша вимога №5 виконується повністю.
2. **Перезапуск/блекаут ESP32** — `temp_zad` і позиція клапана **відновлюються з flash** (вікно втрати — до 5 хв через батч записів). Інші налаштування (години зниження/підвищення, режим, цикл) скидаються до дефолтів з YAML — вони некритичні. `on_boot` синхронізує внутрішній стан серво з відновленою позицією — серво не «сіпає» на старті.
3. **Серво** — компонент `servo` навмисно БЕЗ `restore`: при старті імпульсів немає (detach) — точно відповідає стану оригиналу при увімкненні (живлення серво OFF).
4. **Облікові дані WiFi** — зберігаються у флеш у будь-якому випадку (кілька КБ NVS). Це вимога ESPHome, а не налаштування проєкту.
5. **Знос NVS** — мінімальний: запис лише при реальній зміні заданої/позиції (щонайбільше раз на контрольний цикл, 15–60 хв, і то не завжди), плюс батч 5 хв.

---

## 4. З'єднання та живлення

### Датчики DS18B20 (3 шт. на одній шині)
- VDD → 3V3, DQ → GPIO6, GND → GND.
- Підтягуючий резистор **4.7 кОм** між DQ та 3V3 (обов'язково).
- Всі три датчики паралельно на одній шині; `resolution: 10` (крок 0.25 °C — сумісний з порогами оригиналу 0.125/0.25 і достатньо швидкий для опитування газу кожні 2 с).

### Серво та ключ живлення
- Сигнал: GPIO4 → сигнал серво (оригінал: білий дріт).
- Живлення: шина +7.5 В (оригінал: червоний +7.5 В, чорний −7.5 В) **через ключ** на GPIO5.
- Інверція як у `SERVO_VCC`: GPIO HIGH = живлення ВИМКНЕНЕ, GPIO LOW = УВІМКНЕНЕ.
- **Виправлено за ревією 2.3 (важливо!):** серво DS3235-270 (35 кг·см) має пусковий/стопорний струм **2.5–3.5 А** — ключ через транзистор/MOSFET обов'язковий, але:
  - Комутація **ТІЛЬКИ High-Side** (розрив плюсової шини +7.5 В) при нерозривній спільній землі. **N-канальний MOSFET у розриві GND (Low-Side) заборонено:** при вимкненні +7.5 В потенціал через внутрішню схему серво піде на сигнальний дріт GPIO4 (макс. 3.6 В) і спалить порт ESP32-C3.
  - Безпечна схема: **P-канальний MOSFET** (AO3401/FDS4435/IRF4905: витік до +7.5 В, стік до +V серво, резистор 10 кОм між затвором і витоком) + керуючий **NPN** (BC817/2N2222, резистор 4.7–10 кОм у базі, 10 кОм база-GND) від GPIO5. При такій схемі GPIO5 HIGH = живлення УВІМК → у YAML ставити `inverted: false` (це безпечніше під час завантаження МК). Поточний `kotol.yaml` (v3) орієнтований на інвертоване керування (`inverted: true`) — під час монтажу перевірте по логіці своєї схеми і за потреби змініть.
  - **Напруга:** паспортна верхня межа DS3235-270 — **7.4 В** (оптимально стабілізовані 6.0–7.2 В). Шина «+7.5 В» трохи вища за межу — бажано зменшити живильник до ~7.0–7.2 В.
- **Спільна «земля»** ESP32 та живлення серво (для High-Side схеми — обов'язково).
- Конденсатор 100–470 мкФ на шині живлення серво — пусковий струм 2.5–3.5 А під час повороту може «просадити» ESP32 (brownout reset).

### Головне
Між поворотами живлення серво **вимкнене** → газовий клапан можна безперешкодно крутити вручну (ваша вимога №3).

---

## 5. Повна конфігурація ESPHome

> **УВАГА (v3):** цей розділ зберігає **історичний знімок v2** (до ревії). Чинна конфігурація — [`kotol.yaml`](kotol.yaml) (v3): керування циклом в `interval: 1min` з внутрішнім лічильником хвилин, `zad_shift` замість зміни `temp_zad`, `restore_value` + `preferences`, script `servo_move` (mode: restart + detach), `index:` у датчиків, «Пальник» замість «Горілка», internal-switch живлення. Повний опис логіки — [LOGIC_kotol.md](LOGIC_kotol.md).

Файл `kotol.yaml` (відступ — 2 пробіли, без табуляцій):

```yaml
# =====================================================================
# Котел EVROSIT Sit 630 — ESPHome v2
# Вся логіка на ESP32; Home Assistant — лише налаштування та моніторинг.
# =====================================================================

esphome:
  name: kotol
  friendly_name: Котел            # назва пристрою в Home Assistant

esp32:
  # ESP32-C3 SuperMini. Якщо дошку не знайдено — esp32-c3-devkitm-1.
  # Запасний варіант (ESP32-WROOM-32): board: esp32dev + піни 16/17/23.
  board: nologo_esp32c3_super_mini

wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password
  ap:                             # резервна точка доступу, якщо мережа зникла
    ssid: "Котел Fallback"
    password: !secret ap_password

api:
  encryption:
    key: !secret api_key

ota:
  - platform: esphome
    password: !secret ota_password

logger:
  level: INFO

# =====================================================================
# Час (SNTP). В оригиналі — фіксований GMT+3 без літнього часу
# (configTime(10800, 0, "pool.ntp.org"), GetTime()). Тут — Europe/Kyiv
# з автоматичним переходом на літній час.
# =====================================================================
time:
  - platform: sntp
    id: sntp_time
    timezone: Europe/Kyiv
    servers:
      - 0.europe.pool.ntp.org
      - 1.europe.pool.ntp.org
    on_time:
      # Кожну хвилину на 0-й секунді: перевірка циклу регулювання
      # та годинне зміщення заданої температури.
      - seconds: 0
        then:
          - lambda: |-
              auto now = id(sntp_time).now();
              if (!now.is_valid()) return;   // немає часу (інтернет) — пропускаємо
              int hours = now.hour;
              int minutes = now.minute;
              int min_in_day = 60 * hours + minutes;

              // --- Налаштування (аналоги control_mode та time_min_control) ---
              std::string mode_str = id(mode_select).current_option().str();
              std::string cycle_str = id(cycle_select).current_option().str();
              int mode = 0;                              // 0 — ручний
              if (mode_str == "Авто") mode = 1;
              else if (mode_str == "Авто ±0.5°") mode = 2;
              else if (mode_str == "Авто ±1.0°") mode = 3;
              int cycle = atoi(cycle_str.c_str());       // "30 хв" -> 30
              if (cycle <= 0) cycle = 30;

              // --- Цикл регулювання ---
              // Аналог: 2_Boiler_Loop.ino:74-94 + Situation() з
              // 0_Boiler_Function.ino:142-150 + dif/trend з
              // 3_Boiler_ESP_Now.ino:19-21.
              // У ручному режимі регулювання пропускається повністю
              // (див. "Відмінності від оригиналу" в плані).
              if (mode != 0 && min_in_day % cycle == 0) {
                float room = id(temp_room_sensor).state;
                float zad = id(temp_zad).state;
                float dif = room - zad;                  // temp_dif
                float trend = room - id(temp_room_old);  // temp_trend (від початку циклу)
                int step = 0;
                if      (dif > 0.25   && trend > -0.125) step = -4;
                else if (dif < -0.25  && trend <  0.125) step =  4;
                else if (dif > 0.125  && trend >= 0.0)   step = -2;
                else if (dif < -0.125 && trend <= 0.0)   step =  2;
                else                                     step =  0;
                int pos = (int) id(valve_position).state + step;
                if (pos > 21) pos = 21;                  // в оригиналу: string_extreme "➕"
                if (pos < 1) pos = 1;                    // в оригиналу: string_extreme "➖"
                id(valve_position).publish_state((float) pos);
                // База для тренду оновлюється ПІСЛЯ розрахунку (порядок важливий!)
                if (room == room) id(temp_room_old) = room;  // room == room — захист від NaN
              }

              // --- Годинне зміщення заданої температури ---
              // Аналог: 2_Boiler_Loop.ino:112-133 (без клампу — як в оригиналі).
              if (minutes == 0) {
                int hour_down = (int) id(hour_down).state;
                int hour_up = (int) id(hour_up).state;
                if (hours == hour_down || hours == hour_up) {
                  float zad = id(temp_zad).state;
                  if (mode == 2) {
                    if (hours == hour_down) zad -= 0.5;
                    else if (hours == hour_up) zad += 0.5;
                  } else if (mode == 3) {
                    if (hours == hour_down) zad -= 1.0;
                    else if (hours == hour_up) zad += 1.0;
                  }
                  id(temp_zad).publish_state(zad);
                }
              }

# =====================================================================
# Глобальні змінні (аналоги глобальних змінних Arduino-проєкту)
# =====================================================================
globals:
  - id: temp_room_old             # база для тренду (на початок циклу)
    type: float
    initial_value: '0.0'
  - id: flag_temp_room_old        # ініціалізація бази після перезавантаження
    type: bool
    initial_value: 'true'
  - id: temp_gas_old              # попередня температура відхідних газів
    type: float
    initial_value: '0.0'
  - id: gas_burning               # стан пальника (true = 🔥, false = ☁)
    type: bool
    initial_value: 'false'
  - id: last_sent_position        # остання відправлена позиція клапана
    type: int
    initial_value: '1'
  - id: target_level              # рівень серво (-1..1) з таблиці імпульсів
    type: float
    initial_value: '0.0'
  - id: move_pending              # прапорець: потрібен поворот серво
    type: bool
    initial_value: 'false'

# =====================================================================
# Шина 1-Wire: три DS18B20 (вода, кімната, гази)
# =====================================================================
one_wire:
  - platform: gpio
    pin: GPIO6
    id: ds_bus

# =====================================================================
# Датчики температури (всі DS18B20, resolution 10 = крок 0.25 °C)
# =====================================================================
sensor:
  # Температура води в контурі котла (аналог ds18b20_water)
  - platform: dallas_temp
    one_wire_id: ds_bus
    address: 0x2800000000000000   # ← ЗАМІНИТИ після першої прошивки (розділ 6 плану)
    name: "Температура води"
    resolution: 10
    update_interval: 10s

  # Температура кімнати (аналог temp_room з плати Room через ESP-NOW — тепер локальний)
  - platform: dallas_temp
    one_wire_id: ds_bus
    address: 0x2800000000000000   # ← ЗАМІНИТИ
    name: "Температура кімнати"
    id: temp_room_sensor
    resolution: 10
    update_interval: 15s
    on_value:
      - lambda: |-
          // Ініціалізація бази тренду після перезавантаження
          // (аналог 3_Boiler_ESP_Now.ino:17)
          if (id(flag_temp_room_old) && x == x && x != 0.0) {
            id(flag_temp_room_old) = false;
            id(temp_room_old) = x;
          }

  # Температура відхідних газів (аналог ds18b20_gas) — опитування кожні 2 с
  - platform: dallas_temp
    one_wire_id: ds_bus
    address: 0x2800000000000000   # ← ЗАМІНИТИ
    name: "Температура відхідних газів"
    resolution: 10
    update_interval: 2s
    on_value:
      # Стан пальника 🔥/☁ (аналог 2_Boiler_Loop.ino:39-41).
      # Працює в усіх режимах — як в оригиналі.
      - lambda: |-
          if (x > id(temp_gas_old) && x >= 40.0)     id(gas_burning) = true;
          else if (x < id(temp_gas_old) || x < 40.0) id(gas_burning) = false;
          id(temp_gas_old) = x;

  # --- Декоративні сенсори для моніторингу (аналоги string_temp_dif /
  # string_temp_trend з дисплея) — опціонально, можна видалити ---
  - platform: template
    name: "Відхилення від заданої"
    unit_of_measurement: "°C"
    accuracy_decimals: 2
    update_interval: 30s
    lambda: |-
      if (id(temp_room_sensor).state != id(temp_room_sensor).state) return NAN;
      return id(temp_room_sensor).state - id(temp_zad).state;

  - platform: template
    name: "Тренд температури кімнати"
    unit_of_measurement: "°C"
    accuracy_decimals: 2
    update_interval: 30s
    lambda: |-
      if (id(temp_room_sensor).state != id(temp_room_sensor).state) return NAN;
      return id(temp_room_sensor).state - id(temp_room_old);

# =====================================================================
# Стан пальника (аналог string_gas_state: "🔥" = горить, "☁" = не горить)
# =====================================================================
binary_sensor:
  - platform: template
    name: "Горілка"
    update_interval: 2s
    lambda: |-
      return id(gas_burning);

# =====================================================================
# Сутності налаштування (всі без restore_value — див. розділ 3 плану)
# =====================================================================
number:
  # Задана температура кімнати (аналог temp_zad, дефолт 24.0)
  - platform: template
    name: "Задана температура кімнати"
    id: temp_zad
    unit_of_measurement: "°C"
    min_value: 15.0
    max_value: 30.0
    step: 0.1
    initial_value: 24.0
    optimistic: true

  # Позиція клапана (аналог position_int: 1..21, таблиця з 24 імпульсів)
  - platform: template
    name: "Позиція клапана"
    id: valve_position
    min_value: 1
    max_value: 21
    step: 1
    initial_value: 1
    optimistic: true

  # Година зниження температури (аналог hour_down)
  - platform: template
    name: "Година зниження температури"
    id: hour_down
    min_value: 0
    max_value: 23
    step: 1
    initial_value: 9
    optimistic: true

  # Година підвищення температури (аналог hour_up)
  - platform: template
    name: "Година підвищення температури"
    id: hour_up
    min_value: 0
    max_value: 23
    step: 1
    initial_value: 21
    optimistic: true

select:
  # Режим регулювання (аналог control_mode 0..3)
  - platform: template
    name: "Режим регулювання"
    id: mode_select
    options:
      - "Ручний"
      - "Авто"
      - "Авто ±0.5°"
      - "Авто ±1.0°"
    initial_option: "Авто"
    optimistic: true

  # Цикл регулювання (аналог time_min_control, хвилини)
  - platform: template
    name: "Цикл регулювання"
    id: cycle_select
    options:
      - "15 хв"
      - "30 хв"
      - "60 хв"
    initial_option: "30 хв"
    optimistic: true

# =====================================================================
# Серво + ключ живлення
# =====================================================================
output:
  - platform: ledc
    pin: GPIO4
    frequency: 50Hz
    id: servo_pwm

servo:
  - output: servo_pwm
    id: main_servo
    # min_level/idle_level/max_level — дефолтні (0.03/0.075/0.12)
    # = 600/1500/2400 мкс. restore вимкнено за замовчуванням:
    # при старті імпульсів немає (як в оригиналу).

switch:
  # Ключ живлення серво (аналог SERVO_VCC: інверсія — GPIO LOW = живлення УВІМК.)
  - platform: gpio
    name: "Живлення серво"
    id: servo_power_key
    pin: GPIO5
    inverted: true
    restore_mode: ALWAYS_OFF    # при старті серво без живлення (як в оригиналі)

# =====================================================================
# Привід серво: синхронізація кожні 500 мс + тайминг ключа як в оригиналі:
# запис позиції -> 500 мс -> увімкнути живлення -> 5 с -> вимкнути.
# Between moves живлення вимкнене — клапан можна крутити вручну.
# =====================================================================
interval:
  - interval: 500ms
    then:
      - lambda: |-
          // Порівняння бажаної позиції з останньою відправленою.
          // Якщо змінилася — обчислити рівень серво з таблиці імпульсів.
          int pos = (int) lroundf(id(valve_position).state);
          if (pos < 1) pos = 1;
          if (pos > 21) pos = 21;
          if (pos == id(last_sent_position)) return;
          id(last_sent_position) = pos;
          // Таблиця імпульсів з 0_Boiler_Function.ino (24 значення;
          // робочі позиції 1..21 = 1775..675 мкс)
          static const int us_table[24] = {
            2500, 1775, 1717, 1658, 1599, 1540, 1482, 1423,
            1372, 1321, 1263, 1205, 1148, 1090, 1034,  977,
             925,  873,  824,  775,  725,  675,  623,  571
          };
          int us = us_table[pos];
          // мкс -> рівень (-1..1): idle 1500 мкс, 900 мкс на одиницю рівня
          float level = (us >= 1500) ? (us - 1500) / 900.0f : -(1500 - us) / 900.0f;
          id(target_level) = level;
          id(move_pending) = true;
      - if:
          condition:
            lambda: |-
              return id(move_pending);
          then:
            - lambda: |-
                id(move_pending) = false;
                // Аналог servodrive.writeMicroseconds(us_table[state])
                id(main_servo).write(id(target_level));
            - delay: 500ms                       # timerServoOn
            - switch.turn_on: servo_power_key    # ServoOn(): живлення УВІМК
            - delay: 5s                          # timerServoOff
            - switch.turn_off: servo_power_key   # ServoOff(): живлення ВИМК

# =====================================================================
# Приклад secrets.yaml (окремий файл, не комітити в git):
#
#   wifi_ssid: "ZAMINITE_merezhu"
#   wifi_password: "ZAMINITE_parol_wifi"
#   ap_password: "Zaminity_mene_123"   # мінімум 8 символів
#   ota_password: "ZAMINITE_parol_ota"
#   api_key: "base64_32_bytes=="
#
# Ключ API згенерувати: openssl rand -base64 32
# =====================================================================
```

---

## 6. Визначення адрес DS18B20 (після першої прошивки)

Усі три датчики — DS18B20 з новими (іншими) адресами, ніж в старому проєкті. Порядок дій:

1. **Перша прошивка — з `index` замість `address`.** У v3-конфігурації (`kotol.yaml`) датчики одразу йдуть з `index:` (перевірено: опція `index` є в `one_wire_device_schema`, виключна з `address:`):
   - датчик води: `index: 0`
   - датчик кімнати: `index: 1`
   - датчик газу: `index: 2`

   `index` прив'язує сенсер до позиції датчика на шині (порядок виявлення шиною ESPHome) — сенсори працюють одразу. Плейсхолдер `address: 0x2800000000000000` зі знімка v2 не використовуйте: така конфігурація компілювалася б, але датчик з нульовою адресою на шині не знаходився б.

2. **Прошивка + лог.** Запустіть `esphome run kotol.yaml` (або `esphome logs`) і подивіться стартовий лог. ESPHome при старті друкує стан шини 1-Wire — у коді це `dump_devices_()` (`one_wire_bus.cpp`): рядки виду
   ```
   [config][one_wire...]:   Found devices:
   [config][one_wire...]:     0xfd0300a27976f028 (DS18B20)
   [config][one_wire...]:     0x060416a6e09dff28 (DS18B20)
   ```
   **Про endianess (ревія 1.2 — виправлено):** DS18B20 передає ROM-адресу на шині байт за байтом, ПЕРШИЙ іде код сімейства `0x28`. ESPHome зберігає адресу як `uint64_t` (на ESP32 — little-endian), тобто перший байт з шини стає МОЛОДШИМ байтом числа, а `format_hex_to()` друкує число звичним чином (від старшого байта). У результаті в лого і в `address:` адреси DS18B20 **закінчуються на `28`** (напр. `0xfd0300a27976f028`), а не починаються з `0x28...`. Копіюйте в YAML рівно той hex, що в лого.
   Якщо у вашій версії ESPHome цього списку в лого немає — крок 3 виконується навпомацки, див. примітку в кінці.

3. **Ідентифікація нагрівом.** По черзі торкайтеся кожного датчика рукою (або дихніть на нього) — температура відповідного сенсора в HA/лого зросте. Так ви визначите, який датчик — вода/кімната/гази, і яка address йому відповідає (у списку «Found devices» порядок = порядок `index`).

4. **Оновлення YAML.** Замініть `index:` на `address: 0x...` (рівно той hex із лого — він закінчується на `28`) для кожного сенсора → перепрошийте. **Address надійніший за index**: порядок `index` може змінитися, якщо датчики додати/прибрати/замінити (офіційне попередження в документації ESPHome).

**Примітка (запасний варіант):** якщо список адрес у лого не з'являється — можна лишити `index: 0/1/2` назавжди. Це працює, поки фізична підключення датчиків не змінюється. Але для стабільності краще все ж зафіксувати адреси.

---

## 7. Home Assistant: пристрій «Котел» і новий дашборд

### 7.1. Пристрій
Після першої прошивки інтеграція ESPHome автоматично знайде пристрій з `friendly_name: Котел` (якщо ESPHome інтеграція вже налаштована в HA — пристрій з'явиться сам; інакше: Settings → Devices & Services → Add Integration → ESPHome).

### 7.2. Новий дашборд «Котел»
1. Settings → Dashboards → Create Dashboard → назва «Котел».
2. Відкрийте дашборд → три крапки вгорі праворуч → Edit Dashboard → режим YAML (іконка олівця → ⋮ → «Raw editor commands» / перемикач у правому верхньому куті).
3. Вставте приклад нижче і збережіть.

### 7.3. Приклад Lovelace (YAML)

```yaml
views:
  - title: Котел
    path: kotol
    icon: mdi:thermometer
    cards:
      - type: entities
        title: Налаштування
        toggle: false
        entities:
          - select.kotol_rezhym_rehuliuvannia        # фактичний entity_id — див. примітку
          - number.kotol_zadana_temperatura_kimnaty
          - select.kotol_cykl_rehuliuvannia
          - number.kotol_hodyna_znyzhennia_temperatury
          - number.kotol_hodyna_pidvyshennia_temperatury
      - type: entities
        title: Клапан
        toggle: false
        entities:
          - number.kotol_pozytsiia_klapanu
          - binary_sensor.kotol_palnyk
      - type: history-graph
        title: Температури
        hours_to_show: 24
        entities:
          - sensor.kotol_temperatura_vody
          - sensor.kotol_temperatura_kimnaty
          - sensor.kotol_temperatura_vidkhidnykh_haziv
```

**Примітка про entity_id:** HA генерує технічні ідентифікатори (entity_id) з назв сутностей; з українських назв вони виходять незручними (транслітерація може бути хибною). ESPHome формує entity_id з префіксом імені пристрою (`kotol_...`) — тому сенсори в прикладі мають префікс, а в v2-знімку розділу 5 його не було. Фактичні entity_id подивіться в Settings → Devices → Котел (або наведіть на сутність і подивіться в нижньому рядку браузера). Їх можна змінити: Settings → Devices → сутність → Edit → змінити поле Entity ID. Назви, що відображаються, залишаються українськими.

**Зміни в v3:** switch «Живлення серво» став `internal: true` (ревія 4.2) — сутності в HA немає, тому з дашборду прибрано; `binary_sensor` перейменовано «Горілка» → «Пальник» (`binary_sensor.kotol_palnyk`).

---

## 8. Відмінності від оригинального Arduino-проєкту (свідомі)

1. **Режим «Ручний»:** регулювання пропускається повністю. В оригиналу `Situation()` повертає 0, але `Position()` все одно щочиклу перекачував збережену позицію — це «боролося» з ручним обертанням клапана. Нова поведінка: позиція змінюється лише вручну.
2. **Часовий пояс:** `Europe/Kyiv` з літнім часом. В оригиналу — фіксований GMT+3 без перехідів (`configTime(10800, 0, ...)`).
3. **Захист від NaN:** база тренду не оновлюється, якщо датчик кімнати недоступний (в оригиналу могло записатися застаріле/нульове значення).
4. **Зміна позиції клапана під час вікна живлення (5.5 с):** у v3 script `servo_move` має `mode: restart` (ревія 2.4) — нова команда скасовує старий таймер, оновлює ШІМ і тримає живлення повні 5 с від **останньої** зміни; в оригиналу нова команда відкидалася до наступного циклу (`flag_position`).
5. **Прибрано:** дисплей/рядки стану (✋/🅰/🔥/☁ на TFT), `turn_counter`, `position_dec`, MQTT, ThingSpeak, IFTTT, ESP-NOW, Bluetooth/Telnet, watchdog, світлодіоди, історичні масиви для дисплея. (NVS у v3 повернувся точково: `restore_value` для `temp_zad`/`valve_position` — див. розділ 3.)

Логіка 🔥/☁ для газу при цьому **залишилася повністю** (ваша вимога №2) — реалізована через `binary_sensor` «Пальник» + глобальну змінну `gas_burning` (у v2 називався «Горілка» — перейменовано за рішенням користувача).

---

## 9. Етапи впровадження

1. **Верст:** C3 SuperMini + USB + один будь-який DS18B20 → `esphome run kotol.yaml` → перевірити лог, сенсер, API в HA.
2. **Датчики:** підключити всі три → визначити адреси (розділ 6) → оновити YAML → перепрошити.
3. **Сиова частина:** ключ + транзистор (за потреби) + шина +7.5 В → перевірка серво (клапан знятий або без важеля).
4. **Збірка:** клапан + датчики на котлі → перевірка автономності (зупинити/перезапустити HA — регулювання має тривати).
5. **HA:** дашборд «Котел», графи, (опціонально) сповіщення.

---

## 10. Чек-лист тестування

- [ ] Три датчики DS18B20 видимі в лого з правильними адресами («Found devices»)
- [ ] Комната: нагрів сенсора → температура росте; після перезавантаження ESP32 база тренду ініціалізується (перше значення, без «стрибка»)
- [ ] Зміна «Позиція клапана» → серво рухається (живлення ~0.5 с), живлення УВІМК через 0.5 с, ВИМК через 5 с після початку руху
- [ ] Між поворотами живлення серво автоматично вимкнене (скрипт `servo_move`) → клапан крутиться вручну
- [ ] Режим «Ручний» → клапан не рухається автоматично
- [ ] Газ > 40 °C і росте → «Пальник» = увімкнено (🔥); газ падає або < 40 °C → ☁
- [ ] Цикл 15/30/60 хв → клапан рухається в правильні моменти (перевірити в лого/історії HA)
- [ ] Режим «Авто ±0.5°»/«±1.0°» + година `hour_down`/`hour_up` → ефективна задана (`temp_zad` + `zad_shift`) знижується в правильному часовому діапазоні (сама `temp_zad` не змінюється — v3)
- [ ] HA вимкнено/перезапущено → регулювання триває; задана температура зберігається (вимога №5)
- [ ] Перезапуск ESP32 → `temp_zad` і позиція клапана відновлені з flash (`restore_value`); серво не сіпнулася на старті (on_boot)
- [ ] WiFi зник → fallback AP «Котел Fallback» підіймається; при відновленні — повертається в мережу

---

## 11. Відкриті питання / рішення

1. **Струм серво:** DS3235-270 — пусковий 2.5–3.5 А; ключ ТІЛЬКИ High-Side (P-MOS + NPN, див. розділ 4 / ревію 2.3). Живильник бажано зменшити до стабілізованих 6.0–7.2 В (межа 7.4 В).
2. **Джерело живлення** для шини серво (в оригиналі — окремий живильник; бажано 6.0–7.2 В замість «+7.5 В»).
3. **Опціонально:** `text_sensor` «🔥/☁» додатково до `binary_sensor` «Пальник» (як на старому дисплеї) — або лишити лише binary_sensor.
4. ~~`restore_value` для `temp_zad`/`valve_position`~~ — **вирішено в v3:** дозволено користувачем і реалізовано (розділ 3).
5. **index vs address** (розділ 6): address надійніший; index — робочий стартовий варіант (v3 компілюється й працює з першої прошивки).
6. **Розкладка дашборду:** приклад у розділі 7 — адаптувати на свій смак (можна додати gauge для температур, graphs для `dif`/`trend`).

---

## 12. Джерела

- Оригінальний проєкт: github.com/KBADPO/ESP32_Boiler_Control (локально: [Arduino/ESP32_Boiler_Control](../Arduino/ESP32_Boiler_Control/)) — файли `ESP32_Boiler.ino`, `0_Boiler_Function.ino`, `2_Boiler_Loop.ino`, `3_Boiler_ESP_Now.ino`.
- ESPHome: [servo](https://esphome.io/components/servo.html), [dallas_temp](https://esphome.io/components/sensor/dallas_temp.html), [one_wire/gpio](https://esphome.io/components/one_wire/gpio.html), [template number](https://esphome.io/components/number/template.html), [template select](https://esphome.io/components/select/template.html), [time/sntp](https://esphome.io/components/time/sntp.html).