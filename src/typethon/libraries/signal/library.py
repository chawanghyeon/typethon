from typethon.libraries.signal.forms import MODULE, NATIVES, lower_signals
from typethon.middle.library import Library, NeededHeader, Phase, Stage

LIBRARY = Library(
    MODULE,
    NATIVES,
    needs=(NeededHeader("system/signals.h", ("tt_signal_",), on_loop=False),),
    stages=(Stage(Phase.DECORATED, lambda tree, given: lower_signals(tree, given.errors)),),
    packages=(MODULE,),
)
