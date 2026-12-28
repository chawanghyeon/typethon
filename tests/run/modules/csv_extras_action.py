import csv
import io


def written(action: str) -> str:
    out = io.StringIO()
    try:
        w = csv.DictWriter(out, ["a"], extrasaction=action, lineterminator="\n")
        w.writeheader()
        w.writerow({"a": "1", "b": "2"})
    except ValueError as error:
        return f"{type(error).__name__}: {error}"
    return out.getvalue()


def main() -> None:
    for action in ("ignore", "IGNORE", "raise", "Raise", "Drop"):
        print(action, repr(written(action)))


if __name__ == "__main__":
    main()
