# Проєкт: регулятор котла EUROSIT Sit 630 (міграція Arduino → ESPHome)

Одна ESP32-C3 SuperMini + ESPHome; Home Assistant — лише налаштування та моніторинг.
Уся логіка керування автономна на ESP32. Мова спілкування та документації — українська.
Глобальні правила (YAML, git) — у `~/.claude/CLAUDE.md`.

## Файли

| Шлях | Призначення |
|---|---|
| `ESPHome/kotol.yaml` | **чинна** конфігурація (v3); валідовано `esphome config` (ESPHome 2026.11.3, 2026-12-12) |
| `ESPHome/LOGIC_kotol.md` | повний опис логіки kotol.yaml |
| `ESPHome/PLAN_migration_ESPHome.md` | план міграції (розділ 5 — історичний знімок v2) |
| `ESPHome/REVIEW_kotol.md` | ревія конфігурації (джерело фіксів v3) |
| `ESPHome/secrets.yaml.example` | шаблон секретів; реальний `secrets.yaml` у git НЕ потрапляє |
| `ESPHome/kotol_fixed.yaml` | альтернативний варіант v2.1 (історичний, не чинний) |
| `Arduino/ESP32_Boiler_Control/` | довідковий clone публічного репо KBADPO/ESP32_Boiler_Control — **не редагувати**, у git ignore |
| `tools/check_text_glitches.py` | сканер текстових дефектів (CJK, змішані слова, таби в YAML, `#` в лямбдах) |
| `tools/check_esphome_invariants.py` | перевірка інваріантів ESPHome (конфлікти GPIO, strapping-піни, адреси 1-Wire, `TemplateNumber`) |
| `.yamllint` | правила форматування YAML для `yamllint` |

## Ланцюжок перевірки після будь-якої зміни .yaml / .md

1. `C:\Users\kvadr\Basalt\.venv\Scripts\yamllint.exe ESPHome\kotol.yaml`
   — очікувати код завершення 0.
2. `C:\Users\kvadr\Basalt\.venv\Scripts\python.exe tools\check_text_glitches.py`
   — очікувати «Результат: чисто».
3. `C:\Users\kvadr\Basalt\.venv\Scripts\python.exe tools\check_esphome_invariants.py ESPHome\kotol.yaml`
   — очікувати «Інваріанти ESPHome: чисто.» та код завершення 0.
4. `C:\Users\kvadr\Basalt\.venv-esphome\Scripts\esphome.exe config ESPHome\kotol.yaml`
   — очікувати код завершення 0 (перевіряти `$LASTEXITCODE`, не вивід).
5. `C:\Users\kvadr\Basalt\.venv-esphome\Scripts\esphome.exe compile ESPHome\kotol.yaml`
   — після змін у `lambda:` (перевірка C++ компіляції).
6. `git status` → `git add` → `git commit` (консультуватися з користувачем перед push).

## Машинні інструменти (деталі — у глобальному скілі `esphome-tools`)

- ESPHome CLI: `C:\Users\kvadr\Basalt\.venv-esphome\Scripts\esphome.exe`
- Джерела ESPHome (dev): `C:\Users\kvadr\Basalt\esphome-src`;
  дошки — у `esphome\components\esp32\boards.py`

## Критично для цього проєкту (перевірено за джерелами ESPHome)

- Адреси DS18B20 в ESPHome **закінчуються** на `28` (uint64 little-endian).
- TemplateNumber пише у flash лише через `control()`; позиція клапана змінюється дією
  `number.set`, а не `publish_state()` з лямбди.
- Коментарі в лямбдах kotol.yaml — лише `//`.
- Ключ живлення серво — тільки High-Side (ревія 2.3 у `REVIEW_kotol.md`);
  N-MOSFET у розриві GND заборонений.
