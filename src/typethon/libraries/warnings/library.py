from typethon.libraries.warnings.forms import MODULE, lower_warnings
from typethon.middle.library import Library, Phase, Stage, defined_in, internal_name
from typethon.middle.types import COPY_RAISES, ClassRules

SHARED = ("Filter", "WarningMessage", "Records")

LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    class_rules={internal_name(MODULE, name): ClassRules(handle=True, uncopied=COPY_RAISES) for name in SHARED},
    stages=(Stage(Phase.DECORATED, lower_warnings),),
)
