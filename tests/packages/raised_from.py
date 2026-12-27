import tinypkg


def linked() -> None:
    try:
        raise KeyError("first")
    except KeyError as e:
        raise tinypkg.CodedError("too much", 4) from e


def class_alone() -> None:
    try:
        raise KeyError("first")
    except KeyError as e:
        raise tinypkg.TinyError from e


def call_fails() -> None:
    try:
        raise KeyError("first")
    except KeyError as e:
        raise tinypkg.CodedError("no code") from e  # type: ignore


def class_fails() -> None:
    try:
        raise KeyError("first")
    except KeyError as e:
        raise tinypkg.CodedError from e


def no_error() -> None:
    try:
        raise KeyError("first")
    except KeyError as e:
        raise tinypkg.box(1) from e


def main() -> None:
    print(tinypkg.linked(linked))
    print(tinypkg.linked(class_alone))
    print(tinypkg.linked(call_fails))
    print(tinypkg.linked(class_fails))
    print(tinypkg.linked(no_error))
