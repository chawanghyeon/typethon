from typethon.libraries.contextvars.forms import CONTEXT, MODULE, TOKEN, VARIABLE, lower_contextvars
from typethon.libraries.contextvars.values import (
    CHANGE,
    HEADER,
    SET,
    STATE,
    VALUE,
    check_set,
    check_value,
    read_value,
    set_value,
)
from typethon.middle.library import (
    Derived,
    Header,
    Library,
    Phase,
    Picked,
    Stage,
    Variant,
    defined_in,
    internal_name,
)
from typethon.middle.natives import native_table
from typethon.middle.types import BOOL, COPY_RAISES, INT, NONE, ClassRules, Type

SIGNATURES: dict[str, tuple[tuple[Type, ...], Type]] = {
    "context_number": ((), INT),
    "context_has": ((INT,), BOOL),
    "context_reset": ((INT, CHANGE), INT),
    "context_empty": ((), STATE),
    "context_current": ((), STATE),
    "context_duplicate": ((STATE,), STATE),
    "context_entered": ((STATE,), BOOL),
    "context_enter": ((STATE,), STATE),
    "context_leave": ((STATE, STATE), NONE),
}
CLASS = internal_name(MODULE, VARIABLE)

LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    natives=native_table(SIGNATURES, (HEADER,)),
    derived={SET: Derived(set_value, check_set), VALUE: Derived(read_value, check_value)},
    class_rules={
        internal_name(MODULE, name): ClassRules(handle=True, uncopied=COPY_RAISES)
        for name in (VARIABLE, TOKEN, CONTEXT)
    },
    hidden={"$context": STATE, "$context_token": CHANGE},
    type_headers={STATE: (HEADER,), CHANGE: (HEADER,)},
    headers=(Header(HEADER),),
    variants={
        f"{CLASS}.get": (
            Variant(f"{CLASS}.$get_or", 0, "default"),
            Variant(f"{CLASS}.$get_value", 0, "default", Picked.NOTHING),
        )
    },
    overloads={CONTEXT: (("Context__empty", lambda call: not call.args),)},
    stages=(Stage(Phase.DECORATED, lower_contextvars),),
)
