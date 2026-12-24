from typethon.libraries.atexit.forms import MODULE, RUNNER, Kept, lower_atexit
from typethon.middle.library import Library, Phase, Stage, defined_in, internal_name

LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    forms=Kept,
    runs_last=(internal_name(MODULE, RUNNER),),
    stages=(Stage(Phase.DECORATED, lower_atexit),),
)
