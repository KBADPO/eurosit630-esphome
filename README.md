# Регулятор котла EUROSIT Sit 630 на ESPHome / EUROSIT Sit 630 Boiler Controller on ESPHome

**[Українська](#українська)** | **[English](#english)**

---

## Українська

Автономний регулятор газового котла **EUROSIT Sit 630** на платі **ESP32-WROOM-32 (38-pin)** та [ESPHome](https://esphome.io). Сервопривід обертає ручку газового клапана за кімнатною температурою, трендом, годинним розкладом і погодозалежним випередженням. Уся автоматика керування (клапан, циркуляційний насос, OLED-меню з енкодером) працює автономно на ESP32; Home Assistant використовується лише для налаштувань, моніторингу та передачі зовнішніх датчиків (Zigbee / вулична температура) без автоматизацій у HA.

Проєкт є розвитком та міграцією Arduino-скетча [KBADPO/ESP32_Boiler_Control](https://github.com/KBADPO/ESP32_Boiler_Control) на модульний ESPHome.

### Основні можливості

- **Повна автономність.** Уся логіка працює на ESP32 (`reboot_timeout: 0s` для Wi-Fi та API). При подачі живлення контролер завжди стартує безпечно: режим **«Ручний»**, фізичний поворот клапана в **`1` (`1.00`)**, насос у режимі **«Авто»** (по температурі води).
- **Модульні пакети ESPHome (`ESPHome/packages/`):** датчики, серво, насос, цикл регулювання та OLED-меню винесено в окремі файли.
- **Кімнатний Zigbee-датчик + провідний резерв.** Через Home Assistant Package ([ha_kotel_sensors_package.yaml](ESPHome/ha_kotel_sensors_package.yaml)) можна в 1 клік на дашборді обирати між кількома Zigbee-датчиками без автоматизацій у HA і без `secrets.yaml`. При відвалі Zigbee-датчика або мережі (>30 с) ESP32 автоматично переходить на провідний DS18B20.
- **Циркуляційний насос (Реле 2).** Засувка авто-увімкнення при нагріві води в котлі вище `35 °C` (поріг налаштовується), далі працює постійно до ручного вимкнення з HA або меню дисплея.
- **Цикл регулювання:** `30` / `60` / `120` / `240 хв` (змінюється в HA та на OLED).
- **Погодозалежне випередження (Feed-forward).** Опціональна корекція клапана за зміною вуличної температури (за замовчуванням `±1` крок = `±0.25` поділки на кожні `∓4 °C`, вмикається/налаштовується в HA).
- **Шкала сервопривода `0..25` ([servo_table.csv](ESPHome/servo_table.csv)).** Під серво `DS3235-270`: `0` = запальник (`−90°` від `1`, `2500 мкс`), `1.00..7.00` = хід `180°` (`1833.3..500.0 мкс`, крок `0.25`).
- **OLED 0.96" I2C + енкодер EC11.** 3 інформаційні сторінки (поворот), швидке редагування цільової Т або клапана з блиманням (короткий клік), меню налаштувань із 8 пунктів (довгий клік), автогасіння OLED через 5 хв від вигоряння.

### Апаратна схема (ESP32-WROOM-32 38-pin, `board: esp32dev`)

| Вузол | Пін ESP32 | Примітка |
|---|---|---|
| OLED 0.96" I2C (SSD1306 128×64) | `GPIO21` (SDA), `GPIO22` (SCL) | Адреса `0x3C` (відповідає `0x78` на платі), живлення `3V3` |
| 1-Wire котла (вода вихід + вода вхід + димохід) | `GPIO16` | 3× DS18B20, трипровідне `3V3`, підтяжка `4.7 кОм` |
| 1-Wire кімнати (резерв) | `GPIO17` | 1× DS18B20, окрема шина, підтяжка `2.2–3.3 кОм` |
| Сервопривід DS3235-270 (PWM) | `GPIO18` | LEDC `50 Гц` (`500..2500 мкс`), **спільний `GND` із ESP32** |
| Реле 1 — живлення серво (`+V`) | `GPIO25` | Active LOW, **High-Side COM–NO** (`+6..7.4 В`) |
| Реле 2 — циркуляційний насос | `GPIO26` | Active LOW, фаза `L` (~230 В) через COM–NO + **RC-снаббер** |
| Енкодер EC11 (без обв'язки) | `GPIO32` (CLK), `GPIO33` (DT), `GPIO27` (SW) | Внутрішній `INPUT_PULLUP`, спільний вивід на `GND` |

> [!WARNING]
> Реле 1 має розривати **тільки плюсову шину `+V`** сервопривода при спільній землі `GND`. Розрив `GND` заборонений — напруга піде через сигнальний `GPIO18` і пошкодить ESP32. Для Реле 2 (насос ~230 В) рекомендовано встановити RC-снаббер (`0.1 мкФ X2 275 В + 100 Ом 1 Вт`).

### Швидкий старт

1. Скопіюйте шаблон секретів та заповніть Wi-Fi / OTA / API ключі:
   ```bash
   cp ESPHome/secrets.yaml.example ESPHome/secrets.yaml
   ```
2. Перевірте та прошийте конфігурацію:
   ```bash
   esphome config ESPHome/kotel.yaml
   esphome run ESPHome/kotel.yaml
   ```
3. Додайте пристрій **Котел** у Home Assistant.
4. *(Для Zigbee та вуличної температури)* Скопіюйте [ha_kotel_sensors_package.yaml](ESPHome/ha_kotel_sensors_package.yaml) у `/config/packages/kotel_sensors.yaml` в Home Assistant, вкажіть реальні `entity_id` ваших датчиків та додайте `input_select.kotel_room_sensor` на дашборд.
5. *(Дашборд у HA)* Створіть нову панель у HA (*Налаштування → Панелі*), відкрийте *Редактор конфігурації (Raw YAML)* та вставте вміст [ha_kotel_dashboard.yaml](ESPHome/ha_kotel_dashboard.yaml).

### Структура репозиторію

| Шлях | Призначення |
|---|---|
| [ESPHome/kotel.yaml](ESPHome/kotel.yaml) | Головна конфігурація ESPHome (v4) |
| `ESPHome/packages/` | Модульні пакети: `sensors.yaml`, `servo.yaml`, `pump.yaml`, `control.yaml`, `display_ui.yaml`, `diagnostics.yaml` |
| [ESPHome/ha_kotel_sensors_package.yaml](ESPHome/ha_kotel_sensors_package.yaml) | Home Assistant Package для вибору кімнатного (Zigbee) та вуличного датчиків без автоматизацій |
| [ESPHome/ha_kotel_dashboard.yaml](ESPHome/ha_kotel_dashboard.yaml) | Готовий Lovelace дашборд HA із 4 вкладками (Огляд, Графіки, Налаштування, Відладка) |
| [ESPHome/servo_table.csv](ESPHome/servo_table.csv) | Таблиця 26 положень сервопривода (`0` запальник + `1.00..7.00`) |
| [ESPHome/LOGIC_kotel.md](ESPHome/LOGIC_kotel.md) | Повний технічний опис логіки та схеми підключення (UA / EN) |
| [ESPHome/secrets.yaml.example](ESPHome/secrets.yaml.example) | Шаблон секретів (`secrets.yaml` у git не потрапляє) |

---

## English

Autonomous controller for the **EUROSIT Sit 630** gas boiler valve built on **ESP32-WROOM-32 (38-pin)** and [ESPHome](https://esphome.io). A high-torque servo rotates the gas valve dial based on room temperature, trend damping, time schedule, and optional outdoor weather feed-forward. All control logic (valve, circulation pump, OLED menu + rotary encoder) runs autonomously on the ESP32; Home Assistant is used only for settings, monitoring, and exposing external Zigbee/outdoor sensors via a declarative HA Package (zero HA automations).

This project evolved from migrating [KBADPO/ESP32_Boiler_Control](https://github.com/KBADPO/ESP32_Boiler_Control) to modular ESPHome.

### Key Features

- **Full autonomy.** All regulation runs locally on ESP32 (`reboot_timeout: 0s` on Wi-Fi and API). On every power-up, the controller enters a safe state: **Manual** mode, physical servo move to **`1` (`1.00`)**, and circulation pump in **Auto** (water-temperature latch).
- **Modular ESPHome packages (`ESPHome/packages/`):** sensors, servo, pump, control loop, and OLED UI are cleanly separated.
- **Zigbee room sensor + wired fallback.** Using [ha_kotel_sensors_package.yaml](ESPHome/ha_kotel_sensors_package.yaml), you can switch between multiple Zigbee room sensors directly on the HA dashboard with zero automations and no `secrets.yaml` sensor entries. If the Zigbee sensor becomes `unavailable` or HA/Wi-Fi drops (>30 s), ESP32 seamlessly falls back to the local wired DS18B20.
- **Circulation pump (Relay 2).** Auto-latches ON once boiler water exceeds `35 °C` (configurable) and runs continuously until manually turned off from Home Assistant or the OLED menu.
- **Control cycle:** `30` / `60` / `120` / `240 min` (selectable in HA and on OLED).
- **Outdoor weather feed-forward.** Optional valve pre-adjustment based on outdoor temperature changes (default `±1` step = `±0.25` dial per `∓4 °C`, toggleable and tunable in HA).
- **Servo table `0..25` ([servo_table.csv](ESPHome/servo_table.csv)).** Calibrated for `DS3235-270`: `0` = pilot (`−90°` below `1`, `2500 us`), `1.00..7.00` = `180°` span (`1833.3..500.0 us`, `0.25` step).
- **0.96" I2C OLED + bare EC11 encoder.** 3 info pages (rotate), quick blinking edit for target temp or valve position (short click), 8-item settings menu (long press), and 5-minute panel sleep for burn-in protection.

### Hardware Pinout (ESP32-WROOM-32 38-pin, `board: esp32dev`)

| Peripheral | ESP32 GPIO | Notes |
|---|---|---|
| 0.96" I2C OLED (SSD1306 128×64) | `GPIO21` (SDA), `GPIO22` (SCL) | 7-bit address `0x3C` (`0x78` PCB marking), powered from `3V3` |
| Boiler 1-Wire (water out + water in + flue gas) | `GPIO16` | 3× DS18B20, 3-wire `3V3`, `4.7 kOhm` pull-up |
| Room 1-Wire (wired fallback) | `GPIO17` | 1× DS18B20, isolated bus, `2.2–3.3 kOhm` pull-up |
| DS3235-270 Servo (PWM) | `GPIO18` | LEDC `50 Hz` (`500..2500 us`), **common `GND` with ESP32** |
| Relay 1 — Servo `+V` power | `GPIO25` | Active LOW, **High-Side COM–NO** (`+6..7.4 V`) |
| Relay 2 — Circulation pump | `GPIO26` | Active LOW, switches ~230 V phase `L` via COM–NO + **RC snubber** |
| Bare EC11 Rotary Encoder | `GPIO32` (CLK), `GPIO33` (DT), `GPIO27` (SW) | Internal `INPUT_PULLUP`, common pin to `GND` |

> [!WARNING]
> Relay 1 must switch **only the positive `+V` rail** of the servo while keeping `GND` permanently shared with ESP32. Low-side (GND) switching can back-power `GPIO18` and damage the MCU. An RC snubber (`0.1 uF X2 275 V + 100 Ohm 1 W`) is strongly recommended across Relay 2 contacts for the ~230 V pump.

### Quick Start

1. Create `ESPHome/secrets.yaml` from the template and fill in Wi-Fi / OTA / API credentials:
   ```bash
   cp ESPHome/secrets.yaml.example ESPHome/secrets.yaml
   ```
2. Validate and flash:
   ```bash
   esphome config ESPHome/kotel.yaml
   esphome run ESPHome/kotel.yaml
   ```
3. Add the discovered **Котел** (`kotel`) device in Home Assistant.
4. *(Optional Zigbee & outdoor sensors)* Copy [ha_kotel_sensors_package.yaml](ESPHome/ha_kotel_sensors_package.yaml) to `/config/packages/kotel_sensors.yaml` in Home Assistant, fill in your sensor entity IDs, and add `input_select.kotel_room_sensor` to your dashboard.
5. *(HA Dashboard)* Create a new dashboard in Home Assistant (*Settings → Dashboards*), open the *Raw configuration editor*, and paste [ha_kotel_dashboard.yaml](ESPHome/ha_kotel_dashboard.yaml) (4 tabs: Overview, Charts, Settings, Diagnostics).

### Safety Disclaimer

This project interfaces with gas heating equipment. Use at your own risk, always keep the factory safety mechanisms of the EUROSIT Sit 630 valve intact, and verify behavior after every firmware update.
