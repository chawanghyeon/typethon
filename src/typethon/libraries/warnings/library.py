from typethon.libraries.warnings.forms import MODULE, WARN, WARN_TEXT, WarnCalls, lower_warnings
from typethon.middle.library import Library, Phase, Picked, Stage, Variant, defined_in, internal_name
from typethon.middle.types import COPY_RAISES, JSONV, STR, ClassRules, OptT

SHARED = ("Filter", "WarningMessage", "Records")
AS_TEXT = Variant(internal_name(MODULE, WARN_TEXT), 0, "message", Picked.TYPE, (STR, JSONV, OptT(STR)))

LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    variants={internal_name(MODULE, WARN): (AS_TEXT,)},
    class_rules={internal_name(MODULE, name): ClassRules(handle=True, uncopied=COPY_RAISES) for name in SHARED},
    forms=WarnCalls,
    stages=(Stage(Phase.DECORATED, lower_warnings),),
)
