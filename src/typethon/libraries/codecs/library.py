import sys

from typethon.libraries.codecs.forms import MODULE, OPEN, CodecForms
from typethon.middle.library import Library, Phase, Stage, defined_in
from typethon.syntax.import_forms import unfold_imports

LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    host={"LITTLE": int(sys.byteorder == "little")},
    only_as={
        "encode": 'as a call such as `codecs.encode(text, "utf-8")`',
        "decode": 'as a call such as `codecs.decode(data, "utf-8")`',
        "lookup": "as a call such as `codecs.lookup(name).name`",
        "getincrementaldecoder": 'as a call such as `codecs.getincrementaldecoder("utf-8")()`',
        OPEN: 'as a call such as `codecs.open(path, "r", "utf-8")`',
    },
    forms=CodecForms,
    stages=(Stage(Phase.NAMED, lambda tree, given: unfold_imports(tree, MODULE, (OPEN,), given.errors)),),
)
