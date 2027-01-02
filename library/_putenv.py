from _system import done

__all__ = ["drop_variable", "put_variable"]


def env_put(name: str, value: str) -> int: ...


def env_drop(name: str) -> int: ...


def put_variable(name: str, value: str) -> None:
    done(env_put(name, value))


def drop_variable(name: str) -> None:
    done(env_drop(name))
