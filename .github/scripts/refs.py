"""`{resource, slug}` references next to the fields that name a record by slug (Table#2568, S6).

Classes, subclasses, srd52 backgrounds and class options; the old fields stay. An option names its prerequisite
options in the list resource of their feature key (option_lists.py), so references are attached before the lists.
"""
from option_lists import SOURCE as OPTIONS


def ref(resource: str, slug: str | None) -> dict | None:
    return {"resource": resource, "slug": slug} if slug else None


def _prepared(record: dict) -> None:
    for row in record["always_prepared"]:
        row["spell_refs"] = [ref("spells", slug) for slug in row["spells"]]


def _features(record: dict) -> None:
    for feature in record["features"]:
        feature["language_refs"] = [ref("languages", slug) for slug in feature["languages"]]


def attach_refs(all_data: dict) -> list[str]:
    """Adds the references in place; returns an error for a prerequisite option that is not an option of the version."""
    errors: list[str] = []
    for (ver, lang, resource), records in sorted(all_data.items()):
        if resource == "classes":
            for record in records:
                for key in ("proficiencies", "multiclass"):
                    if record[key]["tools"]:
                        record[key]["tools"]["ref"] = ref("equipment", record[key]["tools"]["slug"])
                _prepared(record)
                _features(record)
        elif resource == "subclasses":
            for record in records:
                record["class_ref"] = ref("classes", record["class"])
                _prepared(record)
                _features(record)
        elif resource == "backgrounds":
            for record in [r for r in records if "feat" in r]:
                record["feat"]["ref"] = ref("feats", record["feat"]["slug"])
                record["feat"]["variant_ref"] = ref("classes", record["feat"]["variant"])
                record["tool"]["ref"] = ref("equipment", record["tool"]["slug"])
        elif resource == OPTIONS:
            lists = {r["slug"]: r["feature"]["key"] for r in records}
            for record in records:
                record["class_ref"] = ref("classes", record["class"])
                record["subclass_ref"] = ref("subclasses", record["subclass"])
                prereq = record["prerequisites"]
                if not prereq:
                    continue
                missing = [slug for slug in prereq["options"] if slug not in lists]
                errors += [f"{ver}/{lang}/{OPTIONS}/{record['slug']}: prerequisite option «{slug}» is not an option"
                           for slug in missing]
                prereq["option_refs"] = [ref(lists[slug], slug) for slug in prereq["options"] if slug in lists]
    return errors
