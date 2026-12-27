import os
import sys
import tempfile
from collections.abc import Sequence
from contextlib import suppress
from importlib.machinery import ExtensionFileLoader, ModuleSpec, PathFinder
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType

from typethon.manifest import EXTENSION, Module, build_key, bundle_name, bundle_with, modules_near


def cache_folder() -> Path:
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "typethon" / "modules"


def listed_module(name: str, origin: Path) -> Module | None:
    source = origin.with_name(f"{name.rpartition('.')[2]}.py").resolve()
    m = modules_near(source.parent).get(source)
    return m if m is not None and m.name == name else None


def compile_into(folder: Path, group: list[Module], m: Module) -> None:
    from typethon import backend
    from typethon.diagnostics.errors import CompileError

    try:
        backend.build_group(group, folder)
    except CompileError as e:
        message = f"typethon cannot compile `{m.listed}`:\n{backend.rejection(m, e)}"
        raise ImportError(message, name=m.name, path=str(m.path)) from None


def built(group: list[Module], m: Module) -> Path:
    key, folder = build_key(group), cache_folder()
    out = folder / key
    if out.is_dir():
        return out
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as made:
        fresh = Path(made) / "built"
        compile_into(fresh, group, m)
        if build_key(group) != key:
            return built(group, m)
        for written in [*fresh.rglob("*.c"), *fresh.rglob("*.pyi")]:
            written.unlink()
        with suppress(OSError):
            fresh.rename(out)
    return out


def place_of(m: Module) -> Path:
    group = bundle_with(m)
    if len(group) == 1:
        return built(group, m)
    name = bundle_name(group)
    if name not in sys.modules:
        spec = spec_from_file_location(name, built(group, m) / f"{name}{EXTENSION}")
        assert spec is not None and spec.loader is not None
        bundle = module_from_spec(spec)
        spec.loader.exec_module(sys.modules.setdefault(name, bundle))
    return Path(sys.modules[name].__file__ or "").parent


class Loader(ExtensionFileLoader):
    def __init__(self, name: str, module: Module) -> None:
        super().__init__(name, str(module.path))
        self.module = module

    def create_module(self, spec: ModuleSpec) -> ModuleType:
        built_as = place_of(self.module).joinpath(*self.module.name.split("."))
        self.path = spec.origin = str(built_as.with_name(built_as.name + EXTENSION))
        return super().create_module(spec)


class Finder:
    def find_spec(
        self, name: str, path: Sequence[str] | None = None, target: ModuleType | None = None
    ) -> ModuleSpec | None:
        spec = PathFinder.find_spec(name, path)
        m = listed_module(name, Path(spec.origin)) if spec is not None and spec.origin is not None else None
        return None if m is None else spec_from_file_location(name, m.path, loader=Loader(name, m))

    def invalidate_caches(self) -> None:
        modules_near.cache_clear()


FINDER = Finder()


def install() -> None:
    uninstall()
    sys.meta_path.insert(0, FINDER)


def uninstall() -> None:
    if FINDER in sys.meta_path:
        sys.meta_path.remove(FINDER)
