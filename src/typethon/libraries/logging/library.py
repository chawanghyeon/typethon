import logging
import sys

from typethon.libraries.entries import SYSTEM
from typethon.libraries.logging.forms import MADE, MODULE, ROOT_CALLS, lower_handlers, lower_logging
from typethon.libraries.logging.loggers import LEVELS, checked_call
from typethon.middle.library import Library, Phase, Stage, defined_in, internal_name
from typethon.middle.limits import AS_SYSTEM, Waits
from typethon.middle.natives import native_table
from typethon.middle.types import BOOL, COPY_RAISES, INT, NONE, STR, ClassRules

LOGGER, HANDLER = internal_name(MODULE, "Logger"), internal_name(MODULE, "Handler")
LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    host={
        "KEEPS_EMPTY": int(sys.version_info >= (3, 12, 3)),
        "OTHER_ATTRIBUTES": " ".join(sorted(vars(logging))),
    },
    natives=native_table(
        {
            "log_stream": ((), INT),
            "log_put": ((STR, INT), Waits(NONE)),
            "log_running": ((BOOL,), STR),
            "log_write": ((STR,), NONE),
            "time_stamp": ((AS_SYSTEM, INT), STR),
        },
        (SYSTEM,),
    ),
    class_rules={name: ClassRules(handle=True, uncopied=COPY_RAISES) for name in (LOGGER, HANDLER)},
    methods={f"{LOGGER}.{name}": checked_call(name) for name in LEVELS},
    rewritten={MODULE: (*MADE, *ROOT_CALLS)},
    stages=(Stage(Phase.WRITTEN, lower_handlers), Stage(Phase.DECORATED, lower_logging)),
    pure=("logging.getLogger",),
)
