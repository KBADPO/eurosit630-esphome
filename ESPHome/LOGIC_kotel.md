# Опис логіки `kotel.yaml` (v4) / Technical Logic Reference `kotel.yaml` (v4)

**[Українська](#українська)** | **[English](#english)**

- **Головна конфігурація / Main config:** [kotel.yaml](kotel.yaml)
- **Пакети ESPHome / ESPHome packages:** [sensors.yaml](packages/sensors.yaml), [servo.yaml](packages/servo.yaml), [pump.yaml](packages/pump.yaml), [control.yaml](packages/control.yaml), [display_ui.yaml](packages/display_ui.yaml), [diagnostics.yaml](packages/diagnostics.yaml)
- **Home Assistant Package:** [ha_kotel_sensors_package.yaml](ha_kotel_sensors_package.yaml)
- **Home Assistant Dashboard:** [ha_kotel_dashboard.yaml](ha_kotel_dashboard.yaml)
- **Таблиця серво / Servo table:** [servo_table.csv](servo_table.csv)
- **Шрифт OLED / OLED font:** [fonts/roboto.ttf](fonts/roboto.ttf)
- **Шаблон секретів / Secrets template:** [secrets.yaml.example](secrets.yaml.example)

---

## Українська

### 1. Архітектура та модульні пакети ESPHome

Конфігурація розбита на 5 логічних пакетів у `ESPHome/packages/`, які підключаються через `packages: !include ...` у [kotel.yaml](kotel.yaml):

| Файл | Відповідальність |
|---|---|
| `kotel.yaml` | Плата `esp32dev`, Wi-Fi/AP, API, OTA, SNTP, `preferences`, `substitutions.font_file`, `on_boot` |
| `packages/sensors.yaml` | 2 шини 1-Wire (`GPIO16`, `GPIO17`), 3× DS18B20, підписка на HA Package (`sensor.kotel_room_temp_ha`, `sensor.kotel_outdoor_temp_ha`), автоперехід на провідний резерв, детектор пальника |
| `packages/servo.yaml` | `GPIO18` (LEDC 50 Гц), `GPIO25` (Реле 1, High-Side `+V`), `valve_position` (`0..25`), таблиця `us_table[26]`, скрипт `servo_move` (`mode: restart`) |
| `packages/pump.yaml` | `GPIO26` (Реле 2, насос ~230 В), засувка авто-увімкнення `> 35 °C`, `pump_mode`, `pump_switch`, `pump_on_temp` |
| `packages/control.yaml` | `temp_zad`, режими, цикл `30/60/120/240 хв`, годинне зміщення `zad_shift`, тренд, погодозалежне випередження (Feed-forward) |
| `packages/display_ui.yaml` | I2C (`GPIO21`/`22`), шрифти, OLED SSD1306 128×64 (`0x3C`), енкодер EC11 (`GPIO32`/`33`/`27`), стан-машина меню, сон OLED через 5 хв |
| `packages/diagnostics.yaml` | Wi-Fi RSSI, IP, SSID, Uptime, версія ESPHome, кнопка рестарту, внутрішня телеметрія алгоритму (`entity_category: diagnostic`) |

**Безпечна поведінка при подачі живлення (`on_boot`):**
- режим встановлюється в **«Ручний»** (`mode_select`, `restore_value: false`);
- позиція клапана ставиться в **`1` (`1.00`)** (`valve_position`, `restore_value: false`), а `last_sent_position = -1` гарантує фізичний поворот сервопривода в **`1` (`1833.3 мкс`)**;
- насос стартує в режимі **«Авто»** (`pump_mode`, `restore_value: false`): при воді вище порогу (`35 °C`) засувка одразу вмикає Реле 2.
- Налаштування комфорту та розкладу (`temp_zad`, `pump_on_temp`, `cycle_select`, `hour_down`, `hour_up`, `room_source_select`, `outdoor_step_deg`, `outdoor_comp_enable`) зберігаються у flash (батч `5min`).

### 2. Схема підключення (ESP32-WROOM-32 38-pin)

Усі піни вільні від strapping (`0, 2, 5, 12, 15`), SPI-flash (`6..11`) та input-only (`34..39`):

| Вузол | Контакт | Пін ESP32 | Примітки |
|---|---|---|---|
| OLED 0.96" I2C | SDA / SCL | **GPIO21** / **GPIO22** | 7-біт `0x3C` (резистор `0x78` на платі OLED), живлення `3V3` |
| 1-Wire котел | DATA | **GPIO16** | Вода + димохід (2× DS18B20, 3-провідне `3V3`, підтяжка `4.7 кОм`) |
| 1-Wire кімната | DATA | **GPIO17** | Резервний провідний DS18B20 (`3V3`, підтяжка `2.2–3.3 кОм`) |
| Серво DS3235-270 | PWM | **GPIO18** | ШІМ `50 Гц` (`500..2500 мкс`), спільний `GND` із ESP32 |
| Реле 1 (серво) | IN1 | **GPIO25** | Active LOW; **COM–NO** розриває тільки **`+V` (+6..7.4 В)** + конденсатор `470 мкФ` |
| Реле 2 (насос) | IN2 | **GPIO26** | Active LOW; **COM–NO** розриває **фазу `L` (~230 В)** + **RC-снаббер** (`0.1 мкФ X2 + 100 Ом 1 Вт`) |
| Енкодер EC11 | CLK / DT / SW | **GPIO32** / **GPIO33** / **GPIO27** | Голий EC11 без обв'язки: внутрішній `INPUT_PULLUP`, спільний вивід на `GND`, дебаунс `30ms` |

> Для 5 В 2-релейного модуля з перемичкою `JD-VCC / VCC`: зняти перемичку, на `JD-VCC` + `GND` подати `5 В` (живлення котушок), а на логічний `VCC` — `3.3 В` від ESP32.

### 3. Датчики, HA Package та автоматичний резерв

- У Home Assistant копіюється [ha_kotel_sensors_package.yaml](ha_kotel_sensors_package.yaml) у `/config/packages/kotel_sensors.yaml` — **жодних автоматизацій у HA!**
- Пакет створює перемикач кімнат `input_select.kotel_room_sensor` для дашборду та два шаблонні сенсори: `sensor.kotel_room_temp_ha` і `sensor.kotel_outdoor_temp_ha`.
- У `packages/sensors.yaml` ESPHome підписується на них нативно (`platform: homeassistant`).
- **Перехід на провідний DS18B20 (`GPIO17`):**
  - миттєво (`0 с`), якщо обраний Zigbee-датчик у HA став `unavailable`/`unknown` → `NAN`;
  - через `30 с`, якщо зник Wi-Fi або Home Assistant (`!api.is_connected()`);
  - при ручному виборі `Провідний DS18B20` у HA або пункті `Датчик` на OLED.
- При кожній зміні активного джерела (`Zigbee ↔ Провідний`) база тренду `temp_room_old` оновлюється до поточного значення нового датчика, щоб різниця температур між датчиками не викликала хибного кроку клапана.

### 4. Циркуляційний насос (`packages/pump.yaml`)

- При старті `pump_mode = Авто`, `pump_latched = false`, Реле 2 вимкнене.
- Як тільки `Температура води > pump_on_temp` (дефолт `35 °C`) → `pump_latched = true`, Реле 2 вмикається і насос працює **постійно** до ручного вимкнення через `Циркуляційний насос` у HA або пункт `Насос → Вимк` у меню OLED.
- Перемикання `pump_mode` назад в `Авто` скидає засувку й одразу звіряє температуру води з порогом.

### 5. Нова таблиця сервопривода `0..25` ([servo_table.csv](servo_table.csv))

Геометрія під `DS3235-270` (`500..2500 мкс` = `270°`):
- **`0` (Запальник):** `0.0°` → `2500.0 мкс` (`level = +1.000`, рівно `−90°` від `1`).
- **`1.00..7.00` (індекси `1..25`):** `90.0°..270.0°` → `1833.3..500.0 мкс` (хід `180°`, `24` кроки по `0.25` = `7.5°` = `55.56 мкс`; `7.00` на межі `500.0 мкс` без запасу; центр `1500 мкс` = `2.50`).
- Скрипт `servo_move` (`mode: restart`): `servo.write()` → `500 мс` → Реле 1 `ON` → `5 с` → Реле 1 `OFF` → `servo.detach`.

### 6. Цикл регулювання, тренд і погодозалежне випередження (`packages/control.yaml`)

- Опитування кожні `10 с` із дедуплікацією хвилини SNTP + автономний лічильник хвилин без інтернету (`6 × 10 с = 1 хв`).
- Цикл регулювання: **`30` / `60` *(дефолт)* / `120` / `240 хв`** (усі ділять `1440 хв` доби націло).
- Тренд обчислюється автоматично наприкінці циклу: `trend = room - temp_room_old`, відхилення `dif = room - (temp_zad + zad_shift)`:
  - `dif > +0.25` і `trend > -0.125` → `−4`; `dif < -0.25` і `trend < +0.125` → `+4`;
  - `dif > +0.125` і `trend >= 0.0` → `−2`; `dif < -0.125` і `trend <= 0.0` → `+2`.
- **Погодозалежне випередження (Feed-forward):** якщо увімкнено `Погодозалежне випередження` та доступна вулична температура `sensor.kotel_outdoor_temp_ha`, на кожні `−outdoor_step_deg` (`−4 °C` за замовчуванням) додається `+1` крок (`+0.25` поділки), на `+4 °C` — `−1` крок (макс. `±4` за цикл), із захистом проти явного перегріву/переохолодження кімнати (`|dif| > 0.25 °C`).

### 7. Меню OLED 128×64 + енкодер EC11 (`packages/display_ui.yaml`)

- **Статус-бар (`y = 0..15`):** режим, трикутник пальника, стан насоса, індикатор Wi-Fi.
- **Поворот енкодера:** гортає 3 сторінки (`1/3 Кімната + мітка ZB/ПР + ціль/клапан`, `2/3 Вода + Димохід`, `3/3 Діагностика + вулична Т`).
- **Короткий клік (`< 650 мс`):** швидке редагування з блиманням цільової Т (`±0.1 °C` в Авто) або клапана (`0 ЗАП` та `1.00..7.00` по `0.25` у Ручному); повторний клік підтверджує (серво повертається один раз після підтвердження).
- **Довгий клік (`≥ 700 мс`):** відкриває меню з 8 пунктів (**Режим**, **Насос**, **Поріг нас.**, **Цикл**, **Зниж. з**, **Підв. з**, **Датчик**, **← Вихід**) або скасовує редагування.
- **Таймери:** автовихід із меню/редагування через `30 с`; вимкнення матриці OLED через `5 хв` для захисту від вигоряння (перший рух/клік лише будить екран).

---

## English

### 1. Architecture and Modular ESPHome Packages

The firmware is split into 5 focused packages under `ESPHome/packages/`, included from [kotel.yaml](kotel.yaml):

| File | Responsibility |
|---|---|
| `kotel.yaml` | `esp32dev` board, Wi-Fi/AP, API, OTA, SNTP, `preferences`, `substitutions.font_file`, `on_boot` |
| `packages/sensors.yaml` | Dual 1-Wire buses (`GPIO16`, `GPIO17`), 3× DS18B20, HA Package subscriptions (`sensor.kotel_room_temp_ha`, `sensor.kotel_outdoor_temp_ha`), wired fallback, burner detector |
| `packages/servo.yaml` | `GPIO18` (LEDC 50 Hz), `GPIO25` (Relay 1 High-Side `+V`), `valve_position` (`0..25`), `us_table[26]`, `servo_move` (`mode: restart`) |
| `packages/pump.yaml` | `GPIO26` (Relay 2, ~230 V pump), `> 35 °C` auto-latch, `pump_mode`, `pump_switch`, `pump_on_temp` |
| `packages/control.yaml` | `temp_zad`, modes, `30/60/120/240 min` cycle, schedule setback `zad_shift`, trend damping, outdoor weather feed-forward |
| `packages/display_ui.yaml` | I2C (`GPIO21`/`22`), fonts, 128×64 SSD1306 OLED (`0x3C`), bare EC11 encoder (`GPIO32`/`33`/`27`), UI state machine, 5-min panel sleep |
| `packages/diagnostics.yaml` | Wi-Fi RSSI, IP, SSID, Uptime, ESPHome version, restart button, internal control-loop telemetry (`entity_category: diagnostic`) |

**Safe Power-Up Policy (`on_boot`):**
- Control mode resets to **Manual** (`mode_select`, `restore_value: false`).
- Valve position resets to **`1` (`1.00`)** (`valve_position`, `restore_value: false`) and `last_sent_position = -1` forces an immediate physical move to **`1` (`1833.3 us`)**.
- Pump mode starts in **Auto** (`pump_mode`, `restore_value: false`), engaging Relay 2 automatically once boiler water exceeds the threshold (`35 °C`).
- User preferences (`temp_zad`, `pump_on_temp`, `cycle_select`, `hour_down`, `hour_up`, `room_source_select`, `outdoor_step_deg`, `outdoor_comp_enable`) persist in flash with 5-minute batching.

### 2. Wiring & Pinout (ESP32-WROOM-32 38-pin)

All pins avoid strapping (`0, 2, 5, 12, 15`), SPI flash (`6..11`), and input-only (`34..39`) GPIOs:

| Peripheral | Pin | ESP32 GPIO | Notes |
|---|---|---|---|
| 0.96" I2C OLED | SDA / SCL | **GPIO21** / **GPIO22** | 7-bit `0x3C` (`0x78` 8-bit PCB label), powered by `3V3` |
| Boiler 1-Wire | DATA | **GPIO16** | Water + flue gas (2× DS18B20, 3-wire `3V3`, `4.7 kOhm` pull-up) |
| Room 1-Wire | DATA | **GPIO17** | Isolated wired fallback DS18B20 (`3V3`, `2.2–3.3 kOhm` pull-up) |
| DS3235-270 Servo | PWM | **GPIO18** | `50 Hz` PWM (`500..2500 us`), permanent shared `GND` with ESP32 |
| Relay 1 (Servo) | IN1 | **GPIO25** | Active LOW; **COM–NO** switches **`+V` (+6..7.4 V)** High-Side + `470 uF` bulk cap |
| Relay 2 (Pump) | IN2 | **GPIO26** | Active LOW; **COM–NO** switches **~230 V phase `L`** + **RC snubber** (`0.1 uF X2 + 100 Ohm 1 W`) |
| Bare EC11 Encoder | CLK / DT / SW | **GPIO32** / **GPIO33** / **GPIO27** | Internal `INPUT_PULLUP`, common to `GND`, `30 ms` button debounce |

> For 5 V 2-channel optocoupled relay boards with a `JD-VCC / VCC` jumper: remove the jumper, supply `5 V` + `GND` to `JD-VCC` for the coils, and `3.3 V` from ESP32 to logic `VCC`.

### 3. External HA Sensors & Automatic Fallback

- Install [ha_kotel_sensors_package.yaml](ha_kotel_sensors_package.yaml) under `/config/packages/kotel_sensors.yaml` in Home Assistant — **zero HA automations required**.
- It provides a dashboard room selector (`input_select.kotel_room_sensor`) and two template sensors (`sensor.kotel_room_temp_ha`, `sensor.kotel_outdoor_temp_ha`) subscribed natively by ESPHome.
- **Automatic fallback to wired DS18B20 (`GPIO17`):**
  - **Instant (`0 s`)** if the selected Zigbee sensor becomes `unavailable` / `unknown` (`NAN`);
  - **After `30 s`** if Wi-Fi or the Home Assistant API disconnects;
  - Or manually via the HA selector / OLED `Датчик` menu item.
- Whenever the active room source switches (`Zigbee <-> Wired`), `temp_room_old` resets to the new sensor's reading to prevent false valve steps caused by inter-sensor offsets.

### 4. Circulation Pump (`packages/pump.yaml`)

- Boots in `Auto` with `pump_latched = false` and Relay 2 OFF.
- Once boiler water exceeds `pump_on_temp` (default `35 °C`), `pump_latched` latches `true` and the pump runs continuously until manually turned OFF via Home Assistant (`pump_switch` / `pump_mode`) or the OLED menu.

### 5. Servo Calibration Table `0..25` ([servo_table.csv](servo_table.csv))

Calibrated for `DS3235-270` (`500..2500 us` = `270°`):
- **`0` (Pilot):** `0.0°` → `2500.0 us` (`level = +1.000`, `−90°` below `1`).
- **`1.00..7.00` (indices `1..25`):** `90.0°..270.0°` → `1833.3..500.0 us` (`180°` travel, `24` steps of `0.25` = `7.5°` = `55.56 us`; `7.00` at the `500.0 us` endpoint; `1500 us` midpoint = `2.50`).
- `servo_move` (`mode: restart`): `servo.write()` → `500 ms` → Relay 1 `ON` → `5 s` → Relay 1 `OFF` → `servo.detach`.

### 6. Control Loop, Trend Damping & Weather Feed-Forward (`packages/control.yaml`)

- Polls every `10 s` with SNTP minute deduplication plus an offline minute counter (`6 × 10 s = 1 min`) when SNTP is unavailable.
- Control cycle options: **`30` / `60` *(default)* / `120` / `240 min`** (all evenly divide `1440 min/day`).
- At each cycle boundary, computes `dif = room - (temp_zad + zad_shift)` and `trend = room - temp_room_old` and applies `±4 / ±2 / 0` steps.
- **Outdoor weather feed-forward:** when enabled and `sensor.kotel_outdoor_temp_ha` is valid, every `∓outdoor_step_deg` (`4.0 °C` default) change from the outdoor baseline adds `±1` step (`±0.25` dial, capped at `±4` per cycle), inhibited if it opposes a large room error (`|dif| > 0.25 °C`).

### 7. OLED 128×64 Menu & EC11 Encoder (`packages/display_ui.yaml`)

- **Top status bar (`y = 0..15`):** mode, burner triangle, pump state, Wi-Fi indicator.
- **Rotate:** cycles 3 info pages (Room + `ZB`/`ПР` tag + target/valve, Boiler water/flue gas, Diagnostics + outdoor temp).
- **Short click (`< 650 ms`):** quick blinking edit of target temperature (`±0.1 °C` in Auto) or valve dial (`0` pilot and `1.00..7.00` by `0.25` in Manual); second click confirms and actuates servo once.
- **Long press (`≥ 700 ms`):** opens the 8-item settings menu (Mode, Pump, Pump threshold, Cycle, Setback start/end hours, Room sensor source, Exit) or cancels editing.
- **Timeouts:** `30 s` menu/edit auto-exit; `5 min` OLED panel sleep for burn-in protection (first input only wakes the display).
