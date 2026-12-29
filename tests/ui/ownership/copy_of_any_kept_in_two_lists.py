from typing import Any


def confirm(merges: list[dict[str, Any]]) -> list[Any]:
    executed = []
    errors = []
    for merge in merges:
        keep_id = merge.get("keep_id")
        if not keep_id:
            errors.append({"keep_id": keep_id, "error": "missing"})
            continue
        executed.append({"keep_id": keep_id, "dropped": 1})
    print(len(errors))
    return executed


def changed(merges: list[dict[str, Any]]) -> list[Any]:
    kept = []
    for merge in merges:
        parts = merge["parts"]
        kept.append(parts)
        kept[-1].append(3)
        print(parts)
    return kept


def main() -> None:
    print(confirm([{"keep_id": 1}, {"other": 2}]))
    print(changed([{"parts": [1]}]))


if __name__ == "__main__":
    main()
