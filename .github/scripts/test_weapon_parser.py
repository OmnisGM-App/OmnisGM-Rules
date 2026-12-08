#!/usr/bin/env python3
"""Гейт таблицы оружия (#577): группа оружия SRD 5.1 берётся из жирной строки таблицы.

Все 37 единиц оружия 5.1 отдавались как простое рукопашное: строка группы отбрасывалась до того,
как её читали. Числа групп — счёт строк таблицы «Weapons» главы «Equipment».
Запуск: python3 .github/scripts/test_weapon_parser.py
"""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from parsers import parse_weapons  # noqa: E402

ROOT = Path(__file__).resolve().parents[2] / "src" / "dnd"
failures = []


def check(ok: bool, message: str) -> None:
    if not ok:
        failures.append(message)


GROUPS = {
    "srd-5.1": ("09_Equipment.md", {("simple", "melee"): 10, ("simple", "ranged"): 4, ("martial", "melee"): 18, ("martial", "ranged"): 5}),
    "srd-5.2": ("06_Equipment.md", {("simple", "melee"): 10, ("simple", "ranged"): 4, ("martial", "melee"): 18, ("martial", "ranged"): 6}),
}
# По одному оружию каждой группы 5.1: счёт групп не отличит две перепутанные группы равного размера.
SAMPLES_51 = {"club": ("simple", "melee"), "shortbow": ("simple", "ranged"), "longsword": ("martial", "melee"), "longbow": ("martial", "ranged"), "net": ("martial", "ranged")}

for version, (chapter, expected) in GROUPS.items():
    per_lang = {}
    for lang in ("en", "ru"):
        weapons = parse_weapons((ROOT / version / lang / chapter).read_text(encoding="utf-8"), lang)
        groups = Counter((w["category"], w["type"]) for w in weapons)
        check(dict(groups) == expected, f"{version}/{lang}: группы оружия {dict(groups)}, ожидались {expected}")
        per_lang[lang] = [(w["category"], w["type"]) for w in weapons]
    check(per_lang["en"] == per_lang["ru"], f"{version}: группы строк EN и RU расходятся по позициям")

by_slug = {w["slug"]: (w["category"], w["type"]) for w in parse_weapons((ROOT / "srd-5.1" / "en" / "09_Equipment.md").read_text(encoding="utf-8"), "en")}
for slug, group in SAMPLES_51.items():
    check(by_slug.get(slug) == group, f"srd-5.1/en: {slug} — {by_slug.get(slug)}, ожидалось {group}")

if failures:
    print("\n".join(f"✗ {f}" for f in failures))
    sys.exit(1)
print("✓ weapon parser: группы оружия 5.1 и 5.2 в обоих языках")
