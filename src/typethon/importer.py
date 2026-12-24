import os
import sys
import tempfile
from collections.abc import Sequence
from importlib.machinery import ExtensionFileLoader, ModuleSpec, PathFinder
from importlib.util import spec_from_file_location
from pathlib import Path
from types import ModuleType

from typethon.manifest import EXTENSION, Module, build_key, modules_near


def cache_folder() -> Path:
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "typethon" / "modules"


def listed_module(name: str, origin: Path) -> Module | None:
    source = origin.with_name(f"{name.rpartition('.')[2]}.py").resolve()
    m = modules_near(source.parent).get(source)
    return m if m is not None and m.name == name else None


def compiled(m: Module, folder: Path) -> Path:
    from typethon import backend
    from typethon.diagnostics.errors import CompileError

    try:
        return backend.build_module(m, folder)
    except CompileError as e:
        message = f"typethon cannot compile `{m.listed}`:\n{backend.rejection(m, e)}"
        raise ImportError(message, name=m.name, path=str(m.path)) from None


def built(m: Module) -> Path:
    key, folder = build_key(m), cache_folder()
    out = folder / key / f"{m.path.stem}{EXTENSION}"
    if out.is_file():
        return out
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as made:
        fresh = compiled(m, Path(made))
        if build_key(m) != key:
            return built(m)
        out.parent.mkdir(exist_ok=True)
        fresh.replace(out)
    return out


class Loader(ExtensionFileLoader):
    def __init__(self, name: str, module: Module) -> None:
        super().__init__(name, str(module.path))
        self.module = module

    def create_module(self, spec: ModuleSpec) -> ModuleType:
        self.path = spec.origin = str(built(self.module))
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
