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
from typethon.manifest import EXTENSION, Module, bundle_name, bundles, files_read, found, listed_paths, settings
from typethon.metadata import Metadata, metadata
from typethon.resolve.project import Origin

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
    metadata: Metadata
    modules: list[Module]

    def stem(self) -> str:
        return f"{re.sub(r'[-_.]+', '_', self.name).lower()}-{self.version}"


def project(root: Path) -> Project:
    config = settings(root)
    table = config["project"]
    about = metadata(root, table)
    return Project(root, table["name"], table["version"], about, [found(root, m) for m in listed_paths(config)])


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
        f"{info}/METADATA": proj.metadata.text.encode(),
        f"{info}/WHEEL": f"Wheel-Version: 1.0\nGenerator: typethon\nRoot-Is-Purelib: false\nTag: {tag()}\n".encode(),
    }
    for path in proj.metadata.licenses:
        files[f"{info}/licenses/{path.relative_to(proj.root).as_posix()}"] = path.read_bytes()
    groups = [
        f"[{group}]\n" + "".join(f"{name} = {target}\n" for name, target in points.items())
        for group, points in proj.metadata.entry_points.items()
    ]
    return files | ({f"{info}/entry_points.txt": "\n".join(groups).encode()} if groups else {})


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
    about = proj.metadata
    named = [proj.root / "pyproject.toml", *([about.readme] if about.readme else []), *about.licenses]
    read = {p for m in proj.modules for p in files_read(m)}
    files = dict.fromkeys([*named, *sources(proj), *sorted(read)])
    Path(sdist_directory).mkdir(parents=True, exist_ok=True)
    with tarfile.open(Path(sdist_directory) / name, "w:gz") as sdist:
        add_file(sdist, f"{proj.stem()}/PKG-INFO", proj.metadata.text.encode())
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
