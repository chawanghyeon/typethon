from typethon.libraries.python_packages.calls import caught as taken_as
from typethon.libraries.python_packages.calls import class_given, leaving, loading, step
from typethon.libraries.python_packages.emit import OPERATIONS, called_as, caught, class_object, emitter
from typethon.libraries.python_packages.forms import write_forms
from typethon.libraries.python_packages.objects import HEADER, NAME, OBJECT
from typethon.libraries.python_packages.told import told
from typethon.middle.library import Derived, Header, Library, Packages, Phase, Stage
from typethon.middle.types import BOOL, EXCEPTION, NONE

LEAVING = {
    "left": ((OBJECT, EXCEPTION), BOOL),
    "closed": ((OBJECT,), NONE),
    "lost": ((), NONE),
    "raised": ((EXCEPTION,), OBJECT),
}
LIBRARY = Library(
    "python_packages",
    derived={
        f"{NAME}_caught": Derived(caught, taken_as),
        f"{NAME}_class": Derived(class_object, class_given),
        **{
            f"{NAME}_{kind}": Derived(emitter(kind), step(kind, first), leaves=True)
            for kind, (first, _) in OPERATIONS.items()
        },
        **{
            f"{NAME}_{kind}": Derived(called_as(f"tt_package_{kind}"), leaving(kind, types, result))
            for kind, (types, result) in LEAVING.items()
        },
    },
    types=(OBJECT,),
    type_headers={OBJECT: (HEADER,)},
    headers=(Header(HEADER),),
    stages=(Stage(Phase.WRITTEN, write_forms),),
    installed=Packages(loading, told),
)
