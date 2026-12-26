import re

IDENTIFIER = re.compile(r"\b[A-Za-z_][\w$]*")


def prototype(definition: str) -> str:
    return definition[: definition.index(") {") + 1] + ";"


def defined_name(definition: str) -> str:
    return definition[: definition.index("(")].split()[-1].lstrip("*")


def used_definitions(definitions: list[str], roots: list[str]) -> list[str]:
    named = {defined_name(d): d for d in definitions}
    kept: set[str] = set()
    pending = list(roots)
    while pending:
        for name in IDENTIFIER.findall(pending.pop()):
            if name in named and name not in kept:
                kept.add(name)
                pending.append(named[name])
    return [d for d in definitions if defined_name(d) in kept]
