import errno

from typethon.libraries.errno.forms import ERRORCODE, MODULE, lower_errorcode
from typethon.middle.library import Library, Phase, Stage

LIBRARY = Library(
    MODULE,
    module=True,
    constants={f"{MODULE}.{name}": number for name, number in vars(errno).items() if isinstance(number, int)},
    stages=(Stage(Phase.DECORATED, lambda tree, given: lower_errorcode(tree, given.errors)),),
    rewritten={MODULE: (ERRORCODE,)},
)
