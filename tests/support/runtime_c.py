import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).parents[2]
RUNTIME = ROOT / "src" / "typethon" / "runtime"
WORD = re.compile(r"[A-Za-z_]\w*")
DEFINED = re.compile(
    r"#\s*define (\w+)"
    r"|(?:static|_Noreturn)\b[^;={(]*?(?<![$\w])([A-Za-z_]\w*)(?:\(|(?:\[[^\]]*\])*\s*[=;])"
)


def runtime_texts() -> dict[str, str]:
    return {str(path.relative_to(RUNTIME)): path.read_text() for path in sorted(RUNTIME.rglob("*.h"))}


def defined_name(line: str) -> str | None:
    found = DEFINED.match(line)
    return (found[1] or found[2]) if found else None


def defining_files() -> dict[str, set[str]]:
    places: defaultdict[str, set[str]] = defaultdict(set)
    for file, text in runtime_texts().items():
        for line in text.split("\n"):
            if name := defined_name(line):
                places[name].add(file)
    return dict(places)
