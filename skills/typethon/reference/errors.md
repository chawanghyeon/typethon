# What to do for each error code

`typethon explain CODE` prints the rule with a rejected and an accepted program. Follow the `help` line first. Fix errors in
imports, classes and signatures before the others: an item that fails hides the errors of the items that use it.

## Signatures and contracts

| code | do |
|---|---|
| `missing-annotation` | run `--fix`; where it writes nothing, write the type of the parameter, result, field or empty container |
| `readonly-parameter` | the function changes the parameter: write `inout[...]`, or `self: inout[Self]`. For a whole new value use a new name |
| `move-out-of-borrow` | write `own[...]` on a kept parameter or `-> borrow[...]` on a returned part, or copy the item |
| `invalid-inout` | pass a variable, field, element or new value; give the parameter no default; use `setdefault` instead of `get(k, [])` |
| `invalid-return-type` | return the written type on every path; annotate a helper that always raises `-> NoReturn`; drop `borrow` where a new value is returned |
| `readonly-global` | write `global NAME` in the function that changes it; store a copy of the module value |
| `subclass-as-base` | call `super().__init__(...)`; give an overriding method the types and contracts of the base |

## Ownership

| code | do |
|---|---|
| `moved-value` | go on with the stored one (`item = rows[-1]`), or store a copy |
| `borrow-conflict` | read what you need into a local before the change, move the change below the last use, or loop over `list(d)` |
| `shared-reference` | build each item anew, or append `copy.deepcopy(x)` of each; make a closure over a loop variable in a helper function |
| `borrowed-mutation` | assign through the container, `rows[i] = ...`, or use a new name |
| `invalid-copy` | drop `.copy()` on an `int`, `float`, `bool` or `str` |
| `pinned-iterator` | keep the iterator in the variable or loop that made it, or pass `list(...)` of it |
| `lent-function` | annotate the variable `Callable[[...], ...]`, or write a `def`; a function that changes or keeps its argument fits `Callable[[inout[T]], R]` or `Callable[[own[T]], R]`, and one with a `borrow` result is called, not passed; a generic function is passed as a lambda that calls it |
| `invalid-async` | `await` the call, or pass it directly to `create_task`, `gather` or `wait_for`; give a task's parameter `own[...]`, or make what tasks share a module value |
| `unbound-variable` | assign the variable before the branch or loop: a value that fits, or `x: T \| None = None` with `assert x is not None` where it is read, which the unsafe fix writes; in `__init__`, assign every field on every path; make a method it calls too early a `@staticmethod` |

## Types

| code | do |
|---|---|
| `invalid-argument-type` | convert the value, or correct the parameter's type; often `1` for `1.0` |
| `invalid-assignment` | use a new name for a value of a new type; `1.0` for a `float`; build a new `str` or tuple instead of changing one |
| `optional-value` | bind the value to a name and test `is not None` |
| `mismatched-types` | annotate a union, `list[int \| str]`, or give all items one type |
| `unsupported-operator` | convert one side; give a part of an `Any` a typed variable first; test a union with `isinstance`; define `__lt__` or `__eq__` |
| `implicit-truthiness` | test a field, or drop the test: an object without `__bool__` or `__len__` is always true; `check --fix` drops it |
| `invalid-key-type` | use an `int`, `str`, `bool`, `bytes`, `Decimal`, `Fraction`, `UUID`, enum, date or a tuple of them as the key |
| `invalid-index` | index a tuple of different types with a literal; use `int` for a list; use a `TypedDict` key by its literal name |
| `invalid-format` | write a spec CPython accepts for the type; give a template held in a variable `str(x)` of a value it does not take; a class takes a spec when it defines `__format__(self, spec: str) -> str`; an f-string takes only `!s` and `!r` |
| `invalid-type-form` | write a type typethon knows; not `object`, nor a union of a class and its subclass |
| `invalid-generic` | name the type variable in a parameter; write `Stack[int]`; take a concrete type where the body needs more than `==` |
| `integer-overflow` | keep the constant within 64 bits, or use `float` or `Decimal` |

## Calls, names and imports

| code | do |
|---|---|
| `invalid-arguments` | match the signature the message names; many library options are literals or keywords |
| `invalid-call` | read `zip`, `range`, `keys()` or a generator expression where it is written, or wrap it in `list(...)` |
| `unresolved-attribute` | check the spelling and the type; a class has only the fields its `__init__` or body declares, not those a subclass sets; a mixin declares the method its subclasses define as an `@abstractmethod`, which `--fix` writes; a value kept on a function, `f.shown = True`, goes into a module value |
| `unresolved-reference` | define or import the name; a comprehension variable and a caught exception end with their block |
| `unresolved-import` | use what the message names in its place, or see [stdlib.md](stdlib.md) |
| `missing-import` | run `--fix` |
| `invalid-import` | import a name of `contextlib` or `typethon` without `as`; break an import cycle; no `from .x` in a script |
| `deprecated-alias` | run `--fix`; it writes `list[...]` for `List[...]` |
| `forward-reference` | add `from __future__ import annotations`, or define the name above its use |
| `name-conflict` | rename one of the two; do not reuse the name of a builtin you call, an import or a constant |

## Structure

| code | do |
|---|---|
| `invalid-syntax` | fix what CPython's parser or compiler rejects |
| `unsupported-syntax` | write the construct the message names; the feature does not exist in typethon |
| `limit-exceeded` | build the large constant at run time in a function |
| `invalid-entry-point` | end the file with one guard, `if __name__ == "__main__":`, that runs the program |
| `invalid-top-level` | give each top-level name a value; take a name the module does not define out of `__all__` |
| `invalid-class-definition` | add `@dataclass` or an `__init__` that sets the fields; the message names other cases |
| `invalid-constant` | use a literal or an earlier constant as a default; for a list use `field(default_factory=list)` or `None` |
| `invalid-loop` | loop over a container or iterator with plain names as targets; `async for` only over an async iterator |
| `invalid-generator` | annotate `-> Iterator[T]` and end with a bare `return`, or annotate `-> Generator[T, None, R]` and end with `return value` |
| `invalid-raise` | raise a builtin exception the message lists, with at most one text, or a class of your own; put a bare `raise` inside `except` |
| `invalid-except` | write `except Exception:`, or `except BaseException:` to catch an exit and Ctrl-C too |
| `invalid-pattern` | use a pattern that fits the subject's type |
| `non-exhaustive-match` | add the missing case, or `case _:` |
| `unreachable-pattern` | remove the case, or move it up |
| `invalid-export` | see [extension-modules.md](extension-modules.md) |

## When one error comes back

1. Decide which place owns the object. Every other place holds its index or key.
2. If a deep copy in a hot loop is the only fix left, return names or indices instead of objects.
3. Do not wrap the value in another type or hide it behind `Any` to pass the check. The next use fails.
