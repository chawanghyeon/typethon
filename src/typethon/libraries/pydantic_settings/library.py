import ast

from typethon.libraries.pydantic.fields import ModelKind
from typethon.libraries.pydantic_settings.forms import (
    SETTINGS_SUPPORT,
    SettingsConfig,
    keep_files,
    settings_call,
    settings_functions,
)
from typethon.middle.library import Expansion, Library, Phase, Stage
from typethon.middle.literal_calls import LiteralCalls
from typethon.middle.natives import built
from typethon.syntax.astutil import anchor_of
from typethon.syntax.expressions import named
from typethon.syntax.import_forms import imports_module
from typethon.syntax.statements import after_imports

BASE = "BaseSettings"
OPTIONS = "SettingsConfigDict"
SETTINGS = ModelKind(
    module="pydantic_settings",
    provides=(BASE, OPTIONS, "SettingsError"),
    base=BASE,
    options=OPTIONS,
    config=SettingsConfig,
    call=settings_call,
    methods=settings_functions,
    support=SETTINGS_SUPPORT,
    imports=("os", "json"),
)
READER = """
import os

import dotenv as _settings_files


def _settings_env_file(path: str) -> dict[str, str | None]:
    return _settings_files.dotenv_values(path)


def _settings_environment() -> dict[str, str]:
    return dict(os.environ)


def _settings_home(path: str) -> str:
    return os.path.expanduser(path)
"""


def add_reader(tree: ast.Module, given: Expansion) -> None:
    if imports_module(tree, SETTINGS.module):
        keep_files(tree)
        at = after_imports(tree.body)
        tree.body[at:at] = built(READER, anchor_of(tree.body))


LIBRARY = Library(
    SETTINGS.module,
    rewritten={SETTINGS.module: ()},
    literal_calls=lambda tree: LiteralCalls(lambda func: named(func, (OPTIONS,))),
    stages=(Stage(Phase.NAMED, add_reader),),
    extends={"pydantic": SETTINGS},
    writes=("SettingsError", "_SettingsSource", "_settings_*"),
)
