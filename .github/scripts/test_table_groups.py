#!/usr/bin/env python3
"""Гейт групп в таблицах оружия и доспехов (#577): в SRD 5.1 группу задаёт строка внутри таблицы.

Все 37 единиц оружия 5.1 отдавались как простое рукопашное, все 13 доспехов — как лёгкие: строка
группы отбрасывалась до того, как её читали. Числа групп — счёт строк таблиц «Weapons» и «Armor»
главы «Equipment». Запуск: python3 .github/scripts/test_table_groups.py
"""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from parsers import parse_armor, parse_weapons  # noqa: E402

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

ARMOR = {"srd-5.1": "09_Equipment.md", "srd-5.2": "06_Equipment.md"}
ARMOR_GROUPS = {"light": 3, "medium": 5, "heavy": 4, "shield": 1}
for version, chapter in ARMOR.items():
    per_lang = {}
    for lang in ("en", "ru"):
        armors = parse_armor((ROOT / version / lang / chapter).read_text(encoding="utf-8"), lang)
        groups = Counter(a["category"] for a in armors)
        check(dict(groups) == ARMOR_GROUPS, f"{version}/{lang}: группы доспехов {dict(groups)}, ожидались {ARMOR_GROUPS}")
        # 5.2 отдаёт доспехи по алфавиту слагов, поэтому языки сверяются по слагу-позиции только в 5.1.
        per_lang[lang] = [a["category"] for a in armors]
    if version == "srd-5.1":
        check(per_lang["en"] == per_lang["ru"], f"{version}: группы доспехов EN и RU расходятся по позициям")

armor_51 = {a["slug"]: a["category"] for a in parse_armor((ROOT / "srd-5.1" / "en" / "09_Equipment.md").read_text(encoding="utf-8"), "en")}
for slug, group in {"leather": "light", "breastplate": "medium", "plate": "heavy", "shield": "shield"}.items():
    check(armor_51.get(slug) == group, f"srd-5.1/en: {slug} — {armor_51.get(slug)}, ожидалось {group}")


def stops(parse, table: str, what: str) -> None:
    """Строка неизвестной группы роняет сборку, а не оставляет в силе прежнюю группу."""
    try:
        parse(table, "en")
    except ValueError:
        return
    failures.append(f"{what}: строка неизвестной группы не остановила разбор")


stops(parse_weapons, "Table: Weapons\n\n| Name | Cost | Damage | Weight | Properties |\n|---|---|---|---|---|\n| **Exotic Weapons** | | | | |\n| Whip | 2 gp | 1d4 slashing | 3 lb. | Finesse |\n", "оружие")
stops(parse_armor, "Table: Armor\n\n| Armor | Cost | Armor Class (AC) | Strength | Stealth | Weight |\n|---|---|---|---|---|---|\n| **Exotic Armor** | | | | | |\n| Hide | 10 gp | 12 | - | - | 12 lb. |\n", "доспехи")

if failures:
    print("\n".join(f"✗ {f}" for f in failures))
    sys.exit(1)
print("✓ table groups: группы оружия и доспехов 5.1 и 5.2 в обоих языках")
