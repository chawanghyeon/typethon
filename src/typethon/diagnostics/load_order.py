from collections.abc import Mapping, Set

SCRIPT = "__main__"


def loaded_by(module: str, loads: Mapping[str, Set[str]]) -> set[str]:
    found, pending = {module}, [module]
    while pending:
        new = loads.get(pending.pop(), frozenset()) - found
        found |= new
        pending += new
    return found
