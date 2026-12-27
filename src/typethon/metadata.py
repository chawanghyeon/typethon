import re
from collections.abc import Mapping
from dataclasses import dataclass
from email.headerregistry import Address
from pathlib import Path

READ = {
    "authors",
    "classifiers",
    "dependencies",
    "description",
    "entry-points",
    "gui-scripts",
    "keywords",
    "license",
    "license-files",
    "maintainers",
    "name",
    "optional-dependencies",
    "readme",
    "requires-python",
    "scripts",
    "urls",
    "version",
}
README_TYPES = {".md": "text/markdown", ".rst": "text/x-rst"}
LICENSES = ("LICEN[CS]E*", "COPYING*", "NOTICE*", "AUTHORS*")
CONTINUED = "\n        "


@dataclass
class Metadata:
    text: str
    entry_points: dict[str, dict[str, str]]
    licenses: list[Path]
    readme: Path | None


def refused(key: str, reason: str) -> ValueError:
    return ValueError(f"`{key}` in `[project]` {reason}")


def header(key: str, name: str, value: object) -> str:
    if not isinstance(value, str) or "\n" in value or "\r" in value:
        raise refused(key, "is a text of one line")
    return f"{name}: {value}"


def file_in(root: Path, key: str, relative: object) -> Path:
    path = root / str(relative)
    if not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
        raise refused(key, f"names `{relative}`, which is not a file in the project")
    return path


def people(table: Mapping, key: str, name: str) -> list[str]:
    named, reached = [], []
    for person in table.get(key, []):
        if not isinstance(person, dict) or not person or not person.keys() <= {"name", "email"}:
            raise refused(key, 'is a list of tables such as `{name = "A", email = "a@b.c"}`')
        if "email" in person:
            reached.append(str(Address(person.get("name", ""), addr_spec=person["email"])))
        else:
            named.append(person["name"])
    lines = [header(key, name, ", ".join(named))] if named else []
    return [*lines, *([header(key, f"{name}-email", ", ".join(reached))] if reached else [])]


def matched(root: Path, pattern: str) -> list[Path]:
    if pattern.startswith("/") or ".." in Path(pattern).parts:
        raise refused("license-files", f"has `{pattern}`, which leads out of the project")
    found = sorted(p for p in root.glob(pattern) if p.is_file())
    if not found:
        raise refused("license-files", f"has `{pattern}`, which no file of the project matches")
    return found


def license_files(root: Path, table: Mapping) -> list[Path]:
    if "license-files" in table:
        found = [p for pattern in table["license-files"] for p in matched(root, pattern)]
    else:
        found = [p for pattern in LICENSES for p in sorted(root.glob(pattern)) if p.is_file()]
    return list(dict.fromkeys(found))


def license_lines(root: Path, table: Mapping) -> list[str]:
    given = table.get("license")
    if given is None:
        return []
    if isinstance(given, str):
        if any(c.startswith("License ::") for c in table.get("classifiers", [])):
            raise refused("license", "names the license, so leave the `License ::` lines out of `classifiers`")
        return [header("license", "License-Expression", given)]
    if not isinstance(given, dict) or given.keys() not in ({"file"}, {"text"}):
        raise refused("license", 'is an SPDX expression such as `"MIT"`')
    if "license-files" in table:
        raise refused("license", 'is an SPDX expression such as `"MIT"` where `license-files` is given')
    text = given["text"] if "text" in given else file_in(root, "license", given["file"]).read_text(encoding="utf-8")
    return ["License: " + CONTINUED.join(text.strip().splitlines())]


def normalized(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def for_extra(requirement: str, extra: str) -> str:
    wanted, separator, marker = requirement.partition(" ;" if "@" in requirement else ";")
    condition = f'({marker.strip()}) and extra == "{extra}"' if separator else f'extra == "{extra}"'
    return f"{wanted.strip()} ; {condition}"


def extras(table: Mapping) -> list[str]:
    lines = []
    for name, wanted in table.get("optional-dependencies", {}).items():
        extra = normalized(name)
        lines.append(header("optional-dependencies", "Provides-Extra", extra))
        lines += [header("optional-dependencies", "Requires-Dist", for_extra(r, extra)) for r in wanted]
    return lines


def described(root: Path, table: Mapping) -> tuple[list[str], str, Path | None]:
    given = table.get("readme")
    if given is None:
        return [], "", None
    if isinstance(given, str):
        given = {"file": given}
    if not isinstance(given, dict) or ("file" in given) == ("text" in given):
        raise refused("readme", "is the name of a file, or a table with `file` or `text`")
    path = file_in(root, "readme", given["file"]) if "file" in given else None
    text = given["text"] if path is None else path.read_text(encoding="utf-8")
    kind = given.get("content-type") or README_TYPES.get(path.suffix if path else "", "text/plain")
    return [header("readme", "Description-Content-Type", kind)], f"\n{text}", path


def entry_points(table: Mapping) -> dict[str, dict[str, str]]:
    groups = dict(table.get("entry-points", {}))
    for key, group in {"scripts": "console_scripts", "gui-scripts": "gui_scripts"}.items():
        if group in groups:
            raise refused("entry-points", f"has `{group}`; write it as `[project.{key}]`")
        if table.get(key):
            groups[group] = table[key]
    return groups


def single_lines(table: Mapping) -> list[str]:
    names = {"description": "Summary", "requires-python": "Requires-Python"}
    lines = [header(key, name, table[key]) for key, name in names.items() if key in table]
    if table.get("keywords"):
        lines.append(header("keywords", "Keywords", ",".join(table["keywords"])))
    return lines


def metadata(root: Path, table: Mapping) -> Metadata:
    for key in table:
        if key not in READ:
            raise ValueError(f"typethon.backend does not read `{key}` in `[project]` yet; remove it")
    for key in ("name", "version"):
        if key not in table:
            raise refused(key, "is missing")
    licenses = license_files(root, table)
    about, body, readme = described(root, table)
    lines = [
        "Metadata-Version: 2.4",
        header("name", "Name", table["name"]),
        header("version", "Version", table["version"]),
        *single_lines(table),
        *people(table, "authors", "Author"),
        *people(table, "maintainers", "Maintainer"),
        *license_lines(root, table),
        *(header("license-files", "License-File", p.relative_to(root).as_posix()) for p in licenses),
        *(header("classifiers", "Classifier", c) for c in table.get("classifiers", [])),
        *(header("urls", "Project-URL", f"{label}, {url}") for label, url in table.get("urls", {}).items()),
        *(header("dependencies", "Requires-Dist", d) for d in table.get("dependencies", [])),
        *extras(table),
        *about,
    ]
    return Metadata("\n".join(lines) + "\n" + body, entry_points(table), licenses, readme)
