#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_text_glitches.py — сканер типографських дефектів у текстових файлах проєкту.

Навіщо: під час написання українських документацій і YAML-конфігурацій може
прокрадатися «гібридний» сміття — символи чужих абеток, слова, змішані з
кирилицею та латиницею, транслітераційні заготовки. Цей скрипт автоматично
знаходить їх після редагувань.

Перевірки:
  1. Символи східноазіатських писемностей (Хань, хірагана, катакана,
     хангиль, пунктуація CJK) — у файлах проєкту вони не мають з'являтися.
  2. «Змішані» слова: один токен (\\w+), що містить і латинські, і кириличні
     літери (приклад: слово, склеєне з двох мов).
  3. Символи таба у файлах .yaml/.yml (правило проєкту: лише 2 пробіли).
  4. Рядки, що починаються з «#», усередині лямбд YAML: коментарі C++
     мусять бути у стилі «//».

Використання:
  python tools/check_text_glitches.py                  # увесь workspace
  python tools/check_text_glitches.py файл.yaml тека/  # конкретні шляхи

Коди завершення: 0 — дефектів немає; 1 — дефекти знайдено; 2 — помилка.
"""

import re
import sys
from pathlib import Path

# Вивід у консоль: примусово UTF-8 з заміною неенкодованих символів
# (інакше на код.сторінці cp1251 емодзі у фрагментах валають UnicodeEncodeError)
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

# ---------------------------------------------------------------------------
# Шаблони та налаштування
# ---------------------------------------------------------------------------

CJK_RE = re.compile(
    "["
    "\u3000-\u303f"   # пунктуація CJK
    "\u3040-\u309f"   # хірагана
    "\u30a0-\u30ff"   # катакана
    "\u3400-\u4dbf"   # розширення CJK A
    "\u4e00-\u9fff"   # уніфіковані ідеографи CJK
    "\uac00-\ud7af"   # склади хангіль
    "\u1100-\u11ff"   # джамо хангіль
    "\u3130-\u318f"   # сумісні джамо хангіль
    "]"
)

CYRILLIC_RE = re.compile("[\u0400-\u04ff\u0500-\u052f\u1c80-\u1c88]")
LATIN_RE = re.compile("[A-Za-z]")
TOKEN_RE = re.compile(r"\w+")

TEXT_EXTENSIONS = {
    ".md", ".yaml", ".yml", ".py", ".txt", ".json", ".xml", ".cfg",
    ".ino", ".h", ".hpp", ".c", ".cpp", ".example",
}

# "Arduino" — довідкова копія оригинального проєкту (руські коментарі
# автора з гомогліфами); не скануємо, бо ми ці файли не редагуємо
SKIP_DIR_NAMES = {".git", "build", "node_modules", "__pycache__", ".esphome", "Arduino"}
SKIP_DIR_PREFIX = ".venv"

MAX_FILE_SIZE = 2 * 1024 * 1024  # 2 МБ

SELF_PATH = Path(__file__).resolve()


# ---------------------------------------------------------------------------
# Збір файлів
# ---------------------------------------------------------------------------

def iter_files(root: Path):
    """Генерує пари (шлях, is_yaml) — кандидатів на текстовий файл."""
    if root.is_file():
        if root.resolve() != SELF_PATH:
            yield root, root.suffix.lower() in (".yaml", ".yml")
        return
    if not root.is_dir():
        print(f"Попередження: шлях не існує: {root}", file=sys.stderr)
        return
    for f in sorted(root.rglob("*")):
        if not f.is_file():
            continue
        rel = f.relative_to(root)
        if any(part in SKIP_DIR_NAMES or part.startswith(SKIP_DIR_PREFIX)
               for part in rel.parts):
            continue
        if f.suffix.lower() not in TEXT_EXTENSIONS:
            continue
        try:
            if f.stat().st_size > MAX_FILE_SIZE:
                continue
            if f.resolve() == SELF_PATH:
                continue
        except OSError:
            continue
        yield f, f.suffix.lower() in (".yaml", ".yml")


def read_text(path: Path):
    try:
        return path.read_text(encoding="utf-8-sig")
    except (UnicodeDecodeError, OSError) as e:
        print(f"Попередження: не вдалося прочитати {path}: {e}", file=sys.stderr)
        return None


# ---------------------------------------------------------------------------
# Перевірки 1–3: рядкова аналітика
# ---------------------------------------------------------------------------

def check_lines(text: str, is_yaml: bool):
    """Повертає список кортежів (рядок, колонка, тип, уламок рядка)."""
    issues = []
    seen = set()

    def add(line_no, col, kind, line):
        key = (line_no, kind)
        if key in seen:
            return
        seen.add(key)
        issues.append((line_no, col, kind, line.strip()[:100]))

    for i, line in enumerate(text.splitlines(), 1):
        m = CJK_RE.search(line)
        if m:
            add(i, m.start() + 1, "символ CJK", line)
        for m in TOKEN_RE.finditer(line):
            tok = m.group()
            if CYRILLIC_RE.search(tok) and LATIN_RE.search(tok):
                add(i, m.start() + 1, "змішане слово (кирилиця+латиниця)", line)
        if is_yaml and "\t" in line:
            add(i, line.index("\t") + 1, "таб у YAML", line)
    return issues


# ---------------------------------------------------------------------------
# Перевірка 4: коментарі «#» усередині лямбд YAML
# ---------------------------------------------------------------------------

def check_lambdas(path: Path):
    """Повертає список дефектів або None, якщо PyYAML недоступний."""
    try:
        import yaml
    except ImportError:
        return None

    class Loader(yaml.SafeLoader):
        pass

    # «!lambda» — тег ESPHome: перетворюємо на звичайний рядок
    Loader.add_constructor("!lambda", lambda loader, node: node.value)
    # Решта тегів (!secret тощо) — заглушка
    Loader.add_multi_constructor("!", lambda loader, suffix, node: None)

    text = read_text(path)
    if text is None:
        return None
    try:
        data = yaml.load(text, Loader=Loader)
    except yaml.YAMLError as e:
        first = str(e).splitlines()[0][:100] if str(e) else ""
        return [(1, 0, "помилка парсингу YAML (перевірку лямбд пропущено)", first)]

    issues = []

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "lambda" and isinstance(value, str):
                    for j, line in enumerate(value.splitlines(), 1):
                        if line.lstrip().startswith("#"):
                            issues.append((
                                j, 0,
                                f"рядок {j} лямбди починається з '#' — "
                                f"коментар C++ мусить бути '//'",
                                line.strip()[:80],
                            ))
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data)
    return issues


# ---------------------------------------------------------------------------
# Головна функція
# ---------------------------------------------------------------------------

def main(argv):
    if len(argv) > 1 and argv[1] in ("-h", "--help"):
        print(__doc__)
        return 0

    script_dir = Path(__file__).resolve().parent
    targets = [Path(a) for a in argv[1:]] or [script_dir.parent]

    total_issues = 0
    files_with_issues = 0
    files_scanned = 0
    pyyaml_missing = False

    for target in targets:
        for path, is_yaml in iter_files(target):
            files_scanned += 1
            text = read_text(path)
            if text is None:
                continue
            issues = check_lines(text, is_yaml)
            if is_yaml:
                lam = check_lambdas(path)
                if lam is None:
                    if not pyyaml_missing:
                        print("Примітка: PyYAML не встановлено — "
                              "перевірку лямбд пропущено.", file=sys.stderr)
                        pyyaml_missing = True
                else:
                    issues.extend(lam)
            if issues:
                files_with_issues += 1
                total_issues += len(issues)
                try:
                    shown = path.relative_to(Path.cwd())
                except ValueError:
                    shown = path
                print(f"\n{shown}")
                for line_no, col, kind, frag in sorted(issues):
                    loc = f"{line_no}:{col}" if col else str(line_no)
                    print(f"  {loc}  [{kind}]  {frag}")

    print()
    if total_issues:
        print(f"Результат: знайдено дефектів: {total_issues} "
              f"у файлах: {files_with_issues} (перевірено {files_scanned}).")
        return 1
    print(f"Результат: чисто — перевірено файлів: {files_scanned}, дефектів немає.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
