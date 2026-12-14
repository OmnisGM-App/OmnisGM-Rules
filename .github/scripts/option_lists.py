"""Class option lists (Table#2568, S6): one API resource per `feature.key` of `class-options`, records copied whole.

Records keep `class` and `subclass`, so options of one feature key from several classes share a list (fighting-style).
`class-options` stays served as it is.
"""
import copy

SOURCE = "class-options"


def build_option_lists(all_data: dict, reserved: set[str]) -> tuple[dict[str, set[str]], list[str]]:
    """Adds `(ver, lang, <feature key>)` for every served `class-options`; returns list names per version and errors.

    A key that names another resource (`reserved` or any resource of `all_data`) is an error, not a merge.
    """
    taken = set(reserved) | {key[2] for key in all_data}
    lists: dict[str, set[str]] = {}
    errors: list[str] = []
    for (ver, lang, resource) in sorted(k for k in all_data if k[2] == SOURCE):
        groups: dict[str, list[dict]] = {}
        for record in all_data[(ver, lang, resource)]:
            groups.setdefault(record["feature"]["key"], []).append(copy.deepcopy(record))
        for key, records in sorted(groups.items()):
            if key in taken:
                errors.append(f"{ver}/{lang}/{SOURCE}: feature key «{key}» is already a resource name")
                continue
            all_data[(ver, lang, key)] = records
            lists.setdefault(ver, set()).add(key)
    for ver, names in lists.items():
        for lang in sorted({k[1] for k in all_data if k[0] == ver and k[2] == SOURCE}):
            for key in sorted(names - {k[2] for k in all_data if k[:2] == (ver, lang)}):
                errors.append(f"{ver}/{lang}: list «{key}» has no records in this language")
    return lists, errors
