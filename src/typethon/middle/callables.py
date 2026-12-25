from typethon.middle.types import CALL_FUTURE, NONE, BoxFnT, CoroT, FnT, Mode, Type, diverges, immutable


def future_of_call(result: Type) -> CoroT:
    return CoroT(CALL_FUTURE, NONE if diverges(result) else result, native="Acall", framed=True)


def called_future(t: Type | None) -> CoroT | None:
    return t if isinstance(t, CoroT) and t.func == CALL_FUTURE else None


def gives_future(t: Type | None) -> bool:
    sig = t.sig if isinstance(t, BoxFnT) else t
    return isinstance(sig, FnT) and called_future(sig.ret) is not None


def value_result(result: Type) -> Type:
    return future_of_call(result.result) if isinstance(result, CoroT) else result


def callable_of(params: list[tuple[Type, Mode]], ret: Type) -> FnT:
    waits = called_future(ret) is not None
    modes = [Mode.READ if waits and mode is Mode.OWN and immutable(t) else mode for t, mode in params]
    changing = tuple(None if mode is Mode.READ else mode for mode in modes)
    return FnT(tuple(t for t, _ in params), ret, changing if any(changing) else ())
