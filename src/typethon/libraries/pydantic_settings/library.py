from typethon.libraries.pydantic.fields import ModelKind
from typethon.libraries.pydantic_settings.forms import (
    SETTINGS_SUPPORT,
    SettingsConfig,
    settings_call,
    settings_functions,
)
from typethon.middle.library import Library, LiteralCalls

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
LIBRARY = Library(
    SETTINGS.module,
    rewritten={SETTINGS.module: ()},
    literal_calls=lambda tree: LiteralCalls(lambda func: False),
    extends={"pydantic": SETTINGS},
)
