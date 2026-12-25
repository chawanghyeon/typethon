from typethon.middle.library import Library, Refusal, defined_in

MODULE = "inspect"
SIGNATURE = (
    "a function's signature is fixed when compiling, and no typed signature describes what `inspect.{}` reads",
    "write what the function takes in its own code",
)
KINDS = ("`inspect.{}` asks what an object of the interpreter is, which the types of the program tell", "leave it out")
FRAMES = (
    "typethon keeps no stack frames or source text while the program runs, so there is no `inspect.{}`",
    "pass the name or the value that the code looks for",
)
DOC = (
    "a compiled function or class keeps no docstring, so there is no `inspect.{}`",
    'keep the text in a constant, and write `inspect.cleandoc(TEXT)` or `inspect.cleandoc(__doc__ or "")` with it',
)
REASONS = {
    **dict.fromkeys(("signature", "Signature", "Parameter", "getfullargspec", "get_annotations"), SIGNATURE),
    **dict.fromkeys(("getmembers", "getmro", "isclass", "isfunction", "ismethod", "ismodule", "isroutine"), KINDS),
    **dict.fromkeys(("isabstract", "isawaitable", "isbuiltin", "iscoroutine", "iscoroutinefunction"), KINDS),
    **dict.fromkeys(("isasyncgen", "isasyncgenfunction", "isgenerator", "isgeneratorfunction"), KINDS),
    **dict.fromkeys(("currentframe", "getframeinfo", "getouterframes", "stack", "trace"), FRAMES),
    **dict.fromkeys(("getfile", "getmodule", "getsource", "getsourcefile", "getsourcelines"), FRAMES),
    **dict.fromkeys(("getcomments", "getdoc"), DOC),
}

LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    refused={f"{MODULE}.{name}": Refusal(reason.format(name), advice) for name, (reason, advice) in REASONS.items()},
)
