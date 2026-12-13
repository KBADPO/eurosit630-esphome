#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_esphome_invariants.py — перевірка апаратних та логічних інваріантів ESPHome YAML.

Перевірки:
  1. Конфлікти GPIO-пінів між компонентами (ERROR).
  2. Використання strapping/USB-JTAG пінів на ESP32-C3: GPIO2, GPIO8, GPIO9, GPIO18, GPIO19 (WARN).
  3. Адреси 1-Wire (DS18B20): перевірка little-endian формату (мають закінчуватися на 28) (ERROR).
  4. TemplateNumber: виклик id(<id>).publish_state(...) у лямбдах не пише у flash (WARN).
  5. Template binary_sensor із забороненим update_interval (ERROR).

Використання:
  python tools/check_esphome_invariants.py [--strict] [шлях1.yaml ...]
"""

import argparse
import re
import sys
from pathlib import Path
from typing import Any

import yaml

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

SKIP_DIRS = {".git", ".esphome", "build", "node_modules", "__pycache__", "Arduino"}
SKIP_PREFIX = ".venv"
SKIP_FILES = {"secrets.yaml", "secrets.yml", ".yamllint"}

PIN_KEYS = {
    "pin", "sda", "scl", "tx_pin", "rx_pin", "cs_pin",
    "clk_pin", "mosi_pin", "miso_pin", "dc_pin", "reset_pin",
    "busy_pin", "interrupt_pin", "data_pin", "clock_pin",
}

ESP32C3_STRAPPING_PINS = {2, 8, 9}
ESP32C3_USB_PINS = {18, 19}

GPIO_RE = re.compile(r"^(?:GPIO)?(\d{1,2})$", re.IGNORECASE)


class TaggedValue:
    """Зберігає YAML-значення з тегом (!secret, !lambda тощо)."""

    def __init__(self, tag: str, value: Any):
        self.tag = tag
        self.value = value


class ESPHomeLoader(yaml.SafeLoader):
    """SafeLoader з підтримкою довільних тегів ESPHome (!secret, !lambda, !include)."""


def _unknown_tag(loader: yaml.SafeLoader, tag_suffix: str, node: yaml.Node) -> TaggedValue:
    if isinstance(node, yaml.ScalarNode):
        val = loader.construct_scalar(node)
    elif isinstance(node, yaml.SequenceNode):
        val = loader.construct_sequence(node)
    elif isinstance(node, yaml.MappingNode):
        val = loader.construct_mapping(node)
    else:
        val = None
    return TaggedValue(f"!{tag_suffix}", val)


ESPHomeLoader.add_multi_constructor("!", _unknown_tag)


def normalize_gpio(val: Any) -> int | None:
    """Повертає номер GPIO, якщо значення описує конкретний пін (ігнорує ${...} та !secret)."""
    if isinstance(val, TaggedValue):
        return None
    if isinstance(val, dict):
        if "number" in val:
            return normalize_gpio(val["number"])
        return None
    if isinstance(val, int) and not isinstance(val, bool):
        return val
    if isinstance(val, str):
        s = val.strip()
        if "${" in s:
            return None
        m = GPIO_RE.match(s)
        if m:
            return int(m.group(1))
    return None


def collect_pins(node: Any, path: str, out: list[tuple[int, str]]) -> None:
    """Рекурсивно збирає (gpio_num, шлях_у_конфігу)."""
    if isinstance(node, dict):
        for k, v in node.items():
            sub_path = f"{path}.{k}" if path else str(k)
            if str(k) in PIN_KEYS:
                gpio = normalize_gpio(v)
                if gpio is not None:
                    out.append((gpio, path or str(k)))
            else:
                collect_pins(v, sub_path, out)
    elif isinstance(node, list):
        for idx, item in enumerate(node):
            item_label = f"{path}[{idx}]"
            if isinstance(item, dict) and item.get("id"):
                item_label = f"{path}[id={item['id']}]"
            elif isinstance(item, dict) and item.get("platform"):
                item_label = f"{path}[{item['platform']}]"
            collect_pins(item, item_label, out)


def collect_lambdas(node: Any, path: str, out: list[tuple[str, str]]) -> None:
    """Рекурсивно збирає (lambda_code, шлях_у_конфігу)."""
    if isinstance(node, TaggedValue):
        if node.tag == "!lambda" and isinstance(node.value, str):
            out.append((node.value, path))
        return
    if isinstance(node, dict):
        for k, v in node.items():
            sub_path = f"{path}.{k}" if path else str(k)
            if k == "lambda" and isinstance(v, str):
                out.append((v, sub_path))
            else:
                collect_lambdas(v, sub_path, out)
    elif isinstance(node, list):
        for idx, item in enumerate(node):
            collect_lambdas(item, f"{path}[{idx}]", out)


def is_esp32c3(doc: dict[str, Any]) -> bool:
    esp32_cfg = doc.get("esp32")
    if not isinstance(esp32_cfg, dict):
        return False
    board = str(esp32_cfg.get("board", "")).lower()
    variant = str(esp32_cfg.get("variant", "")).lower()
    return "c3" in board or variant == "esp32c3"


def check_file(path: Path) -> tuple[list[str], list[str]]:
    """Повертає (errors, warnings) для одного YAML-файлу."""
    errors: list[str] = []
    warnings: list[str] = []

    try:
        text = path.read_text(encoding="utf-8")
        doc = yaml.load(text, Loader=ESPHomeLoader)
    except Exception as exc:
        errors.append(f"{path}: помилка парсингу YAML: {exc}")
        return errors, warnings

    if not isinstance(doc, dict):
        return errors, warnings

    # 1. GPIO конфлікти та strapping/USB-JTAG піни ESP32-C3
    pins: list[tuple[int, str]] = []
    collect_pins(doc, "", pins)
    by_gpio: dict[int, list[str]] = {}
    for gpio, loc in pins:
        by_gpio.setdefault(gpio, []).append(loc)

    c3 = is_esp32c3(doc)
    for gpio, locs in sorted(by_gpio.items()):
        if len(locs) > 1:
            errors.append(
                f"{path}: конфлікт GPIO{gpio} — використовується у кількох компонентах: {', '.join(locs)}"
            )
        if c3 and gpio in ESP32C3_STRAPPING_PINS:
            warnings.append(
                f"{path}: GPIO{gpio} ({locs[0]}) є strapping-піном ESP32-C3 — перевірте підтяжку при старті"
            )
        if c3 and gpio in ESP32C3_USB_PINS:
            warnings.append(
                f"{path}: GPIO{gpio} ({locs[0]}) використовується USB-JTAG на ESP32-C3"
            )

    # 2. Перевірка адрес 1-Wire (DS18B20) та template binary_sensor
    sensors = doc.get("sensor")
    if isinstance(sensors, list):
        for idx, item in enumerate(sensors):
            if not isinstance(item, dict):
                continue
            if item.get("platform") in ("dallas_temp", "dallas") and "address" in item:
                addr = item["address"]
                if isinstance(addr, int):
                    hex_addr = f"0x{addr:016x}"
                elif isinstance(addr, str):
                    hex_addr = addr.strip().lower()
                else:
                    continue
                if hex_addr.startswith("0x28") and not hex_addr.endswith("28"):
                    errors.append(
                        f"{path}: sensor[{idx}] address={hex_addr} — в ESPHome адреси DS18B20 "
                        f"(uint64 little-endian) мають закінчуватися на 28, а не починатися з 0x28"
                    )

    bin_sensors = doc.get("binary_sensor")
    if isinstance(bin_sensors, list):
        for idx, item in enumerate(bin_sensors):
            if isinstance(item, dict) and item.get("platform") == "template":
                if "update_interval" in item:
                    errors.append(
                        f"{path}: binary_sensor[{idx}] (platform: template) не підтримує update_interval"
                    )

    # 3. TemplateNumber: publish_state() не зберігає значення у flash
    template_num_ids: list[str] = []
    numbers = doc.get("number")
    if isinstance(numbers, list):
        for item in numbers:
            if isinstance(item, dict) and item.get("platform") == "template" and item.get("id"):
                template_num_ids.append(str(item["id"]))

    if template_num_ids:
        lambdas: list[tuple[str, str]] = []
        collect_lambdas(doc, "", lambdas)
        for code, loc in lambdas:
            for num_id in template_num_ids:
                if re.search(rf"\bid\s*\(\s*{re.escape(num_id)}\s*\)\s*\.publish_state\s*\(", code):
                    warnings.append(
                        f"{path}: {loc} викликає id({num_id}).publish_state(...) — "
                        f"значення не записується у flash (використовуйте number.set / control())"
                    )

    return errors, warnings


def iter_yaml_files(targets: list[Path]) -> list[Path]:
    files: list[Path] = []
    for target in targets:
        if target.is_file():
            files.append(target)
        elif target.is_dir():
            for f in sorted(target.rglob("*")):
                if not f.is_file():
                    continue
                rel = f.relative_to(target)
                if any(p in SKIP_DIRS or p.startswith(SKIP_PREFIX) for p in rel.parts):
                    continue
                if f.name in SKIP_FILES or f.suffix.lower() not in (".yaml", ".yml"):
                    continue
                files.append(f)
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description="Перевірка інваріантів конфігурацій ESPHome.")
    parser.add_argument("--strict", action="store_true", help="Вважати попередження (WARN) помилками.")
    parser.add_argument("paths", nargs="*", help="Шляхи до YAML-файлів або тек (за замовчуванням поточна тека).")
    args = parser.parse_args()

    targets = [Path(p) for p in args.paths] if args.paths else [Path(".")]
    yaml_files = iter_yaml_files(targets)
    if not yaml_files:
        print("YAML-файлів для перевірки не знайдено.")
        return 0

    all_errors: list[str] = []
    all_warnings: list[str] = []
    for f in yaml_files:
        errs, warns = check_file(f)
        all_errors.extend(errs)
        all_warnings.extend(warns)

    for w in all_warnings:
        print(f"[WARN]  {w}")
    for e in all_errors:
        print(f"[ERROR] {e}")

    if not all_errors and not all_warnings:
        print("Інваріанти ESPHome: чисто.")
        return 0

    print(f"Підсумок: {len(all_errors)} помилок, {len(all_warnings)} попереджень.")
    if all_errors or (args.strict and all_warnings):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
