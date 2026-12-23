def fail(kind: int) -> None:
    if kind == 0:
        raise ConnectionResetError("Connection lost")
    if kind == 1:
        raise BrokenPipeError("pipe")
    if kind == 2:
        raise ConnectionRefusedError("refused")
    if kind == 3:
        raise ConnectionAbortedError("aborted")
    raise ProcessLookupError()


def main() -> None:
    for kind in range(5):
        try:
            fail(kind)
        except ConnectionResetError as e:
            print("reset", e)
        except (BrokenPipeError, ConnectionRefusedError) as e:
            print(type(e).__name__, e)
        except ConnectionError as e:
            print("connection", repr(e))
        except OSError as e:
            print("other", repr(e), isinstance(e, ProcessLookupError))


if __name__ == "__main__":
    main()
