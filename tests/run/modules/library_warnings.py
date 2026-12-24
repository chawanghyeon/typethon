import warnings
from warnings import catch_warnings


class ToolWarning(UserWarning):
    pass


class OldToolWarning(ToolWarning):
    pass


class Tool:
    def __init__(self, size: int) -> None:
        if size < 0:
            warnings.warn("a negative size", ToolWarning, stacklevel=2)
        self.size: int = size

    def old_size(self) -> int:
        warnings.warn("old_size is old", DeprecationWarning, stacklevel=2)
        return self.size


def old(name: str) -> str:
    warnings.warn(f"{name} is deprecated", DeprecationWarning, stacklevel=2)
    return name


def repeat(times: int, text: str) -> None:
    for _ in range(times):
        warnings.warn(text)


def show_records() -> None:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        warnings.warn("plain")
        warnings.warn("with a class", RuntimeWarning)
        warnings.warn("by keyword", category=FutureWarning, stacklevel=1)
        warnings.warn(ToolWarning("an instance"))
        old("first")
        old("second")
        print(Tool(-1).old_size())
    print(len(caught), caught[0].message, caught[-1].message)
    start = caught[0].lineno
    for one in caught:
        print(one.lineno - start, one.category.__name__, str(one.message), one.filename == caught[0].filename)
    print(issubclass(caught[3].category, UserWarning), issubclass(caught[0].category, ToolWarning))
    print([str(w.message) for w in caught if issubclass(w.category, (DeprecationWarning, RuntimeWarning))])
    caught.clear()
    print(len(caught))


def show_actions() -> None:
    with catch_warnings(record=True) as caught:
        warnings.simplefilter("default")
        repeat(3, "default")
        warnings.simplefilter("once")
        repeat(2, "once")
        warnings.warn("once")
        warnings.simplefilter("module")
        repeat(2, "module")
        warnings.warn("module")
        warnings.simplefilter("ignore")
        repeat(2, "ignore")
        warnings.simplefilter("always")
        repeat(2, "always")
        print([str(w.message) for w in caught])


def show_defaults() -> None:
    with warnings.catch_warnings(record=True) as caught:
        warnings.warn("pending", PendingDeprecationWarning)
        warnings.warn("import", ImportWarning)
        warnings.warn("resource", ResourceWarning)
        warnings.warn("syntax", SyntaxWarning)
        repeat(2, "twice")
        print([w.category.__name__ for w in caught])
        warnings.resetwarnings()
        warnings.warn("pending", PendingDeprecationWarning)
        print(len(caught))


def show_filters() -> None:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        warnings.filterwarnings("ignore", message=r"drop\w+ me")
        warnings.filterwarnings("ignore", category=OldToolWarning)
        warnings.filterwarnings("error", "stop", ToolWarning)
        warnings.warn("dropped me")
        warnings.warn("DROPPED ME too")
        warnings.warn("not dropped me")
        warnings.warn("old", OldToolWarning)
        warnings.warn("kept", ToolWarning)
        warnings.warn("stop as a user warning")
        try:
            warnings.warn("stop here", ToolWarning)
        except ToolWarning as error:
            print("raised", type(error).__name__, error)
        warnings.simplefilter("ignore", append=True)
        warnings.warn("after an appended filter")
        print([str(w.message) for w in caught])


def show_nested() -> None:
    with warnings.catch_warnings(record=True) as outer:
        warnings.simplefilter("always")
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            try:
                warnings.warn("inside", UserWarning)
            except UserWarning as error:
                print("error", error)
        with warnings.catch_warnings(record=True) as inner:
            warnings.warn("to the inner list")
        warnings.warn("to the outer list")
    print([str(w.message) for w in outer], [str(w.message) for w in inner])


def show_action_argument() -> None:
    with warnings.catch_warnings(action="ignore"):
        warnings.warn("never shown")
    with warnings.catch_warnings(record=True, action="error", category=RuntimeWarning) as caught:
        try:
            warnings.warn("as an error", RuntimeWarning)
        except RuntimeWarning as error:
            print(error, len(caught))


def show_mistakes(action: str, lineno: int) -> None:
    with warnings.catch_warnings():
        try:
            warnings.filterwarnings(action, lineno=lineno)  # type: ignore
        except (AssertionError, ValueError) as error:
            print(type(error).__name__, error)


def main() -> None:
    show_records()
    show_actions()
    show_defaults()
    show_filters()
    show_nested()
    show_action_argument()
    show_mistakes("sometimes", 0)
    show_mistakes("ignore", -1)
    try:
        raise ToolWarning("raised by itself")
    except Warning as error:
        print(type(error).__name__, error)


if __name__ == "__main__":
    main()
