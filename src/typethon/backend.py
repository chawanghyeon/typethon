import base64
import hashlib
import io
import os
import re
import sys
import sysconfig
import tarfile
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from platform import machine

from typethon import driver
from typethon.diagnostics.errors import CompileError, render_text
from typethon.manifest import EXTENSION, Module, bundle_name, bundles, found, listed_paths, settings
from typethon.resolve.project import Origin

READ = {"name", "version", "description", "readme", "requires-python", "dependencies", "scripts"}
README_TYPES = {".md": "text/markdown", ".rst": "text/x-rst"}
EXCLUDED_DIRECTORIES = {
    "__pycache__",
    ".venv",
    ".git",
    ".hg",
    ".tox",
    ".nox",
    ".ruff_cache",
    ".import_linter_cache",
    ".pytest_cache",
    ".mypy_cache",
}
EXCLUDED_FILES = {".DS_Store", ".git"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo"}
EXTENSION_SUFFIXES = {".so", ".pyd"}


@dataclass
class Project:
    root: Path
    name: str
    version: str
    metadata: str
    scripts: dict[str, str]
    modules: list[Module]
    readme: Path | None

    def stem(self) -> str:
        return f"{re.sub(r'[-_.]+', '_', self.name).lower()}-{self.version}"


def metadata(root: Path, table: dict) -> tuple[str, Path | None]:
    lines = ["Metadata-Version: 2.1", f"Name: {table['name']}", f"Version: {table['version']}"]
    if "description" in table:
        lines.append(f"Summary: {table['description']}")
    if "requires-python" in table:
        lines.append(f"Requires-Python: {table['requires-python']}")
    lines += [f"Requires-Dist: {d}" for d in table.get("dependencies", [])]
    readme = root / table["readme"] if "readme" in table else None
    if readme is None:
        return "\n".join(lines) + "\n", None
    lines.append(f"Description-Content-Type: {README_TYPES.get(readme.suffix, 'text/plain')}")
    return "\n".join(lines) + "\n\n" + readme.read_text(), readme


def project(root: Path) -> Project:
    config = settings(root)
    table = config["project"]
    for key in table:
        if key not in READ:
            raise ValueError(f"typethon.backend does not read `{key}` in `[project]` yet; remove it")
    text, readme = metadata(root, table)
    modules = [found(root, m) for m in listed_paths(config)]
    return Project(root, table["name"], table["version"], text, table.get("scripts", {}), modules, readme)


def tag() -> str:
    version = f"{sys.version_info.major}{sys.version_info.minor}"
    platform = sysconfig.get_platform().replace("-", "_").replace(".", "_")
    if sys.platform == "darwin":
        platform = "macosx_{}_{}_".format(*driver.macos_target()) + machine()
    return f"cp{version}-cp{version}-{platform}"


def built_from(path: Path, m: Module) -> bool:
    if path.parent != m.path.parent:
        return False
    stem = m.path.stem
    return path.name == f"{stem}.pyi" or (path.name.startswith(f"{stem}.") and path.suffix in EXTENSION_SUFFIXES)


def excluded(path: Path, top: Path) -> bool:
    folders = path.relative_to(top.parent).parts[:-1]
    return (
        bool(EXCLUDED_DIRECTORIES.intersection(folders))
        or path.name in EXCLUDED_FILES
        or (path.suffix in EXCLUDED_SUFFIXES)
    )


def sources(proj: Project) -> list[Path]:
    tops = list(dict.fromkeys(m.top for m in proj.modules))
    files = [
        p
        for top in tops
        for p in ([top] if top.is_file() else sorted(top.rglob("*")))
        if p.is_file() and not excluded(p, top)
    ]
    return [p for p in files if not any(built_from(p, m) for m in proj.modules)]


def rejection(m: Module, error: CompileError) -> str:
    return render_text(error.diagnostics, m.path.read_text(), m.listed, error.files)


def build_module(m: Module, out: Path, packed: bool = False) -> Path:
    target = out / Path(*m.name.split(".")).with_name(m.path.stem + EXTENSION)
    target.parent.mkdir(parents=True, exist_ok=True)
    origin = Origin(m.path, m.top.parent, m.name, m.listed, Path(os.path.relpath(m.top.parent)), packed, (m.name,))
    driver.build_extension(m.path.read_text(), target, name=m.name, origin=origin)
    return target


def build_group(group: list[Module], out: Path, packed: bool = False) -> None:
    if len(group) == 1:
        build_module(group[0], out, packed)
        return
    root, name = group[0].top.parent, bundle_name(group)
    listed = tuple(m.name for m in group)
    prefix = Path(os.path.relpath(root))
    driver.build_bundle(out, name, Origin(root / name, root, name, name, prefix, packed, listed))


def compile_group(group: list[Module], out: Path) -> dict[str, bytes]:
    try:
        build_group(group, out, packed=True)
    except CompileError as e:
        print(rejection(group[0], e), end="", file=sys.stderr)
        raise
    made = sorted(p for p in out.rglob("*") if p.name.endswith((EXTENSION, ".pyi")))
    return {path.relative_to(out).as_posix(): path.read_bytes() for path in made}


def compiled(proj: Project, out: Path) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for number, group in enumerate(bundles(proj.modules)):
        files |= compile_group(group, out / str(number))
    return files


def packaged(proj: Project, out: Path) -> dict[str, bytes]:
    compiled_sources = [m.path for m in proj.modules]
    files = {
        p.relative_to(m.top.parent).as_posix(): p.read_bytes()
        for m in proj.modules
        for p in sources(proj)
        if p.is_relative_to(m.top) and p not in compiled_sources
    }
    files.update(compiled(proj, out))
    for m in proj.modules:
        if m.top.is_dir():
            files.setdefault(f"{m.top.name}/py.typed", b"")
    return files


def dist_info(proj: Project) -> dict[str, bytes]:
    info = f"{proj.stem()}.dist-info"
    files = {
        f"{info}/METADATA": proj.metadata.encode(),
        f"{info}/WHEEL": f"Wheel-Version: 1.0\nGenerator: typethon\nRoot-Is-Purelib: false\nTag: {tag()}\n".encode(),
    }
    if proj.scripts:
        scripts = "".join(f"{name} = {target}\n" for name, target in proj.scripts.items())
        files[f"{info}/entry_points.txt"] = f"[console_scripts]\n{scripts}".encode()
    return files


def record_line(name: str, data: bytes) -> str:
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
    return f"{name},sha256={digest},{len(data)}\n"


def write_wheel(directory: str, proj: Project, files: dict[str, bytes]) -> str:
    files = {**files, **dist_info(proj)}
    record = f"{proj.stem()}.dist-info/RECORD"
    name = f"{proj.stem()}-{tag()}.whl"
    Path(directory).mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(Path(directory) / name, "w", zipfile.ZIP_DEFLATED) as wheel:
        for arcname, data in files.items():
            wheel.writestr(arcname, data)
        wheel.writestr(record, "".join(record_line(n, d) for n, d in files.items()) + f"{record},,\n")
    return name


def build_wheel(
    wheel_directory: str, config_settings: dict | None = None, metadata_directory: str | None = None
) -> str:
    proj = project(Path.cwd())
    with tempfile.TemporaryDirectory() as out:
        return write_wheel(wheel_directory, proj, packaged(proj, Path(out)))


def add_file(sdist: tarfile.TarFile, arcname: str, data: bytes) -> None:
    info = tarfile.TarInfo(arcname)
    info.size = len(data)
    sdist.addfile(info, io.BytesIO(data))


def build_sdist(sdist_directory: str, config_settings: dict | None = None) -> str:
    proj = project(Path.cwd())
    name = f"{proj.stem()}.tar.gz"
    files = [proj.root / "pyproject.toml", *([proj.readme] if proj.readme else []), *sources(proj)]
    Path(sdist_directory).mkdir(parents=True, exist_ok=True)
    with tarfile.open(Path(sdist_directory) / name, "w:gz") as sdist:
        add_file(sdist, f"{proj.stem()}/PKG-INFO", proj.metadata.encode())
        for path in files:
            add_file(sdist, f"{proj.stem()}/{path.relative_to(proj.root).as_posix()}", path.read_bytes())
    return name


def build_editable(
    wheel_directory: str, config_settings: dict | None = None, metadata_directory: str | None = None
) -> str:
    proj = project(Path.cwd())
    for group in bundles(proj.modules):
        with tempfile.TemporaryDirectory() as out:
            for name, data in compile_group(group, Path(out)).items():
                (group[0].top.parent / name).write_bytes(data)
    roots = dict.fromkeys(str(m.top.parent) for m in proj.modules)
    pth = {f"__editable__.{proj.stem()}.pth": "".join(f"{root}\n" for root in roots).encode()}
    return write_wheel(wheel_directory, proj, pth)
