from typethon.libraries.python_packages.calls import caught as taken_as
from typethon.libraries.python_packages.calls import (
    class_given,
    error_given,
    kept,
    leaving,
    loading,
    marking,
    shown,
    started,
    step,
    thrown,
)
from typethon.libraries.python_packages.decorators import write_decorated
from typethon.libraries.python_packages.emit import (
    OPERATIONS,
    called_as,
    caught,
    class_object,
    defined,
    emitter,
    error_object,
    passed,
)
from typethon.libraries.python_packages.emit import shown as shown_as
from typethon.libraries.python_packages.forms import write_forms
from typethon.libraries.python_packages.objects import AWAITED, FUTURE, HEADER, NAME, OBJECT
from typethon.libraries.python_packages.told import told
from typethon.middle.library import Derived, Header, Library, Packages, Phase, Stage
from typethon.middle.types import BOOL, EXCEPTION, NONE, Type

LEAVING = {
    "left": ((OBJECT, EXCEPTION), BOOL),
    "leaving": ((OBJECT, EXCEPTION), OBJECT),
    "closed": ((OBJECT,), NONE),
    "lost": ((), NONE),
    "raised": ((EXCEPTION,), OBJECT),
}
CALLED = {"left", "leaving", "closed"}


def left_by(kind: str, types: tuple[Type, ...], result: Type) -> Derived:
    return Derived(called_as(f"tt_package_{kind}"), leaving(kind, types, result), leaves=kind in CALLED)


LIBRARY = Library(
    "python_packages",
    derived={
        f"{NAME}_caught": Derived(caught, taken_as),
        f"{NAME}_class": Derived(class_object, class_given),
        f"{NAME}_error": Derived(error_object, error_given),
        f"{NAME}_held": Derived(called_as("tt_copy_package"), kept),
        f"{NAME}_thrown": Derived(called_as("tt_package_thrown"), thrown),
        f"{NAME}_started": Derived(called_as("tt_package_started"), started, leaves=True),
        f"{NAME}_shown": Derived(shown_as, shown),
        f"{NAME}_passed": Derived(passed, marking("passed")),
        f"{NAME}_defined": Derived(defined, marking("defined")),
        **{
            f"{NAME}_{kind}": Derived(emitter(kind), step(kind, first), leaves=True)
            for kind, (first, _) in OPERATIONS.items()
        },
        **{f"{NAME}_{kind}": left_by(kind, *signature) for kind, signature in LEAVING.items()},
    },
    types=(OBJECT,),
    type_headers={OBJECT: (HEADER,), FUTURE: (AWAITED,)},
    headers=(Header(HEADER), Header(AWAITED, needs=(HEADER,), on_loop=True)),
    stages=(Stage(Phase.WRITTEN, write_decorated), Stage(Phase.WRITTEN, write_forms)),
    installed=Packages(loading, told),
)
