import inspect
import platform

from typethon.middle.library import Library, defined_in

MODULE = "platform"
LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    host={"LINKAGE": "Mach-O" if '"Mach-O"' in inspect.getsource(platform.architecture) else ""},
)
