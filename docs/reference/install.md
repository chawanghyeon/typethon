# Install

typethon needs CPython 3.11 or newer, on macOS or Linux, and a C compiler. It has no other dependency, and an executable that
it builds needs neither Python nor typethon.

| system | the C compiler | also, for programs that use `sqlite3`, or `gzip`, `zlib`, `zipfile`, `tarfile`, `httpx`, `requests` or `urllib.request` |
|---|---|---|
| macOS | `xcode-select --install` | nothing |
| Debian, Ubuntu | `sudo apt install gcc` (or `clang`) | `sudo apt install libsqlite3-dev zlib1g-dev` |
| Fedora | `sudo dnf install gcc` (or `clang`) | `sudo dnf install sqlite-devel zlib-devel` |

typethon is not on PyPI, so make the wheel from this repository. [uv](https://docs.astral.sh/uv/) does it:

```bash
git clone https://github.com/chawanghyeon/typethon
cd typethon
uv build --wheel
cd ..
```

`dist/typethon-0.1.0-py3-none-any.whl` is one file for every system and every CPython from 3.11 on. The steps below start in the
folder that holds the clone.

## A program

```bash
uv init --bare --python 3.11 shop
cd shop
uv add --dev ../typethon/dist/typethon-0.1.0-py3-none-any.whl
```

Write `hello.py`:

```python
def total(prices: list[int]) -> int:
    return sum(prices)


def main() -> None:
    print(f"total: {total([3, 4])}")


if __name__ == "__main__":
    main()
```

```bash
uv run typethon check hello.py
uv run typethon run hello.py
uv run typethon build hello.py -o hello
./hello
```

The last two print `total: 7`, and so does `uv run python hello.py`. `check` alone needs no C compiler.

## A module that Python imports

Write `prices.py`, a module without a `main`:

```python
def total(prices: list[int]) -> int:
    return sum(prices)
```

```bash
uv run typethon build --module prices.py
uv run python -c "import prices; print(prices.__file__, prices.total([3, 4]))"
```

Python takes the compiled file beside `prices.py`, such as `prices.cpython-314-darwin.so`, before the source. Delete it to go
back to the source.

## A package with a compiled module

```bash
cd ..
uv init --lib --python 3.11 shapes
```

Put the module in `shapes/src/shapes/area.py`:

```python
def scale(sides: list[float], by: float) -> list[float]:
    return [side * by for side in sides]
```

and name it in `shapes/pyproject.toml`, in place of the `[build-system]` that `uv init` wrote. `[tool.uv.sources]` says where the
wheel is, as typethon is not on PyPI:

```toml
[build-system]
requires = ["typethon>=0.1"]
build-backend = "typethon.backend"

[tool.uv.sources]
typethon = { path = "../typethon/dist/typethon-0.1.0-py3-none-any.whl" }

[tool.typethon]
modules = ["src/shapes/area.py"]
```

```bash
cd shapes
uv sync
uv run python -c "from shapes import area; print(area.__file__, area.scale([1.0, 2.0], 3.0))"
uv build --wheel
```

`uv sync` compiles the module beside its source, and `uv build` packs it into a wheel for this CPython and system, which needs
neither typethon nor a C compiler where it is installed. [Python modules](modules.md) has the rest.

## When it does not work

- `the C compiler ... cannot run`: install the C compiler above, or name yours in `CC`, as `CC=clang uv run typethon build hello.py`.
- `the C compiler does not find ...` with `sqlite3`, `zlib.h` or `-lz` in it: install the packages of the last column.
- `internal compiler error`: a bug of typethon. The message names the C file that it kept.
