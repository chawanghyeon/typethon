# Architecture

## Stages

Each stage is one module in `src/typethon/`, and a module imports only the modules below it. The front end, `check.py` down to `syntax.py`, fills `program.py`; the middle and back end read `program.py` and the modules below `syntax.py` (`conversions.py`, `format_spec.py`, `types.py`, `astutil.py`, `errors.py` and `codes.py`) and never a front-end module, as `rustc_codegen_ssa` depends on `rustc_middle` and not on `rustc_hir_typeck`. `driver.front_end` runs the front end as stages, each taking the output of the one before: `syntax.validate`, `lower.lower_module`, `resolve.resolve_module`, `check.check_types`, as `rustc_interface` runs lowering, resolution and type checking in turn. `lint-imports` fails
on any other import, and `tests/test_layout.py` fails on a module missing from the `layers` list in `pyproject.toml`.

| module | stage | modeled on |
|---|---|---|
| `cli.py` | command line | |
| `serve.py` | `typethon serve`: runs the built server, forwards signals to it, and with `--reload` builds and restarts it when a `.py` file changes | uvicorn `Server`, `StatReload` |
| `backend.py` | the PEP 517 build backend: wheels and sdists of a project with typethon modules | maturin |
| `driver.py` | runs the stages with one `Diagnostics` that collects each stage's errors, skips a function that failed and, when a stage fails for a class, signature, constant, route or model, runs the stages again without that item and the items that use it, calls the C compiler `CC` names | `rustc_interface`, `rustc_errors::DiagCtxt`, setuptools |
| `items.py` | which top-level item each error belongs to and which items mention the names a failed item defined, so the driver drops a failed item and the items that use it and runs the stages again on the rest | `rustc_errors` poisoned types (`ty::Error`), `rustc_resolve` error recovery |
| `openapi.py` | the bytes of `/openapi.json` and the pages of `/docs`, `/docs/oauth2-redirect` and `/redoc`, worked out at compile time from the collected `WebApp`: operations, parameters, request bodies, responses, the 422 response and security schemes, as `fastapi.openapi.utils` makes them | FastAPI `openapi/utils.py`, `openapi/docs.py` |
| `openapi_schema.py` | the JSON Schema of each type, field and model, in validation and serialization mode, with the `$ref` names, the `-Input`/`-Output` split of a model whose two schemas differ and the order of keys pydantic gives | pydantic `json_schema.py` |
| `openapi_order.py` | the key order and number types of FastAPI's `OpenAPI` pydantic models, applied to the finished document, and the removal of `None` values | FastAPI `openapi/models.py` |
| `stub.py` | the `.pyi` stub of a module: the types Python callers see, without `inout` and `own` | mypy `stubgen` |
| `extension.py` | an extension module: argument binding and conversions at the Python boundary, with `extension.h` | mypyc, PyO3 |
| `emit_c.py` | the whole C program in the order C needs it: runtime headers, types, helpers, functions and `main` | `rustc_codegen_ssa::base` |
| `emit_frames.py` | the emitters of generators, coroutines and async generators, whose locals live in a frame | `rustc_mir_transform::coroutine` |
| `emit_func.py` | MIR → C for one function, one label per basic block | `rustc_codegen_ssa::mir` |
| `generators.py` | each generator's state: a struct of its locals, the function that makes it, one that resumes it at the `yield` it stopped at, and one that closes it by unwinding from that `yield`; a generator that makes its own iterator, directly or through another, keeps its locals in a heap block its iterator points to, freed when it ends, unwinds or is closed | `rustc_mir_transform::coroutine`, CPython `gen_close`, `Box<dyn Iterator>` |
| `async_generators.py` | each async generator's frame: a heap-allocated struct of its locals and the item it last yielded, one step function that resumes it at the `yield` or `await` it stopped at (yields numbered first), the `anext` and `aclose` futures that step it from the awaiting task, and the drop that closes it at once or, when a `try` around a `yield` has cleanup, in a task of its own as `loop.call_soon_threadsafe(create_task, aclose())` does | CPython `asyncgen`, `rustc_mir_transform::coroutine` |
| `coroutines.py` | each coroutine's frame: a struct of its locals that embeds the frames it awaits, the function that polls it and resumes at the `await` it stopped at, the one that cancels it by unwinding from that `await`, and the glue that spawns, boxes and runs it, as the C of `asyncio.sleep`, `gather` and `create_task` | `rustc_mir_transform::coroutine`, Rust `Future::poll`, `Box::pin` |
| `callables.py` | each function value's C: a struct per `Callable[...]` type that holds the call, a struct per function passed as a value that adds the variables it reads, and a thunk that calls the function with them; for an owned function value (`BoxFnT`) a counted heap block that holds those variables with its release function, the one that makes it, and the drop, copy and equality of its pointer | `rustc_codegen_ssa::meth` closure vtables, C++ lambda closure types |
| `enums.py` | each enum's tables of names, texts and values, and the functions that print, look up, compare and hash its members; a `StrEnum` or `IntEnum` prints its value, and `build.py` reads a member of an enum that is also a `str` or `int` through its value where one is expected | CPython `Lib/enum.py` |
| `model_c.py` | `model_dump_json` and `model_validate_json` of each model: the validators a field and a model run after they are read, and the text of a `ValidationError` | pydantic-core `SchemaValidator`, `SchemaSerializer` |
| `web_c.py` | the C of a web program: each `$web_...` call that depends on a type, as a function that reads one parameter or writes one answer, the table of routes, pages and mounts, one per mounted app, the job that runs one request as a coroutine, and `main` | |
| `web_readers.py` | the C that reads a parameter from the path, query, headers, cookies, body or form into its type, or records the error FastAPI gives | FastAPI `dependencies/utils.py` |
| `web_files.py` | the C that guesses a file's type from its name with the tables of the running CPython's `mimetypes`, emitted only for a program that sends a file | CPython `Lib/mimetypes.py` |
| `openapi.py` | the OpenAPI document of the app and its documentation pages, made at compile time | FastAPI `openapi/utils.py`, `openapi/docs.py` |
| `openapi_schema.py` | the JSON schema of each parameter, model and enum | pydantic `GenerateJsonSchema` |
| `openapi_order.py` | the order of keys in the document, which is the order of the fields of FastAPI's OpenAPI models | FastAPI `openapi/models.py` |
| `json_c.py` | for each type that crosses the web boundary, the C that reads it from a parsed JSON tree with pydantic's lax conversions, messages and error locations, reads it from text and writes it as JSON; a registry where `date`, `datetime`, `Decimal` and `UUID` add their own | pydantic-core validators and serializers |
| `regex_c.py` | the C text of a compiled pattern: its words as a table and the Unicode category tables its matcher reads | Rust `regex` as pydantic-core uses it |
| `re_c.py` | the C of a program that imports `re`: `regex.h`, the table of its patterns and `re_module.h`, which runs a scan of a string for the prelude | CPython `Modules/_sre` |
| `intrinsics.py` | the C each intrinsic call becomes, as a template or a function of its argument types, and C literals | `rustc_codegen_ssa::mir::intrinsic` |
| `vtables.py` | one vtable per class whose objects stand in for a base: its number, field offsets and one slot per method, nested so it starts with its base's and is cast up or down as C++ single inheritance does, and the boxes, thunks and helpers each object needs | `rustc_codegen_ssa::meth`, the Itanium C++ ABI vtable |
| `dicts.py` | each dict type's entries in insertion order and an index into them probed linearly, as CPython's compact dict keeps entries apart from its index | CPython `Objects/dictobject.c` |
| `sets.py` | each set type's open-addressing table, probed, grown and copied as CPython's `setobject.c` does, so a set prints in CPython's order; a `frozenset[T]` has the C struct of `set[T]` and its own functions, as `tuple[T, ...]` has the struct of `list[T]`, and is copied as an exact clone of the table, as CPython shares the object | CPython `Objects/setobject.c` |
| `c_types.py` | C structs and the helper functions each list, dict, tuple, optional and class type needs | |
| `unicode.py` | Unicode property tables read from the running CPython, emitted before the C of `unicode.h` that reads them | |
| `headers.py` | the C headers of `runtime/`, one per concern, read by name in the order they are emitted, `decimal.h`, `decimal_io.h` and `uuid.h` only for a program whose C names `tt_Decimal` or `tt_UUID`, and the `list.h` and `set.h` templates whose `//// name` sections are instantiated per element type with `$name` values; `url.h` (percent decoding, query strings, cookies, route patterns) and `http_request.h`, `http.h` and `stream.h` (the parser of a request, the HTTP/1.1 server on the event loop, and the head, chunks and end of an answer sent while its coroutine runs, with the watch for the client that leaves) are emitted, in that order after the loop, only for a program that serves requests, before `form.h`, `web.h` and `webstream.h` (the futures that send the head, a chunk and the end); `regex.h` (the backtracking matcher of a pattern's words, for pydantic's `pattern` and for `re`) and `re_module.h` (the scan of a string that the `re` prelude calls); `weburl.h` parses pydantic's URL types as the `url` crate and pydantic-core do (normalization, punycode hosts, IPv4 and IPv6, pydantic-core's messages) and is emitted after `models.h`, only for a program that names a URL type | CPython `Include/`, `Objects/`; Cython `Utility/` |
| `drops.py` | each drop elaborated by what is initialized there: kept, removed, opened into fields or guarded by a flag; each unwind edge pointed into a shared drop chain | `rustc_mir_transform::elaborate_drops`, `rustc_mir_build::builder::scope::DropTree` |
| `borrowck.py` | moves, initialization, borrow conflicts | `rustc_borrowck` |
| `effects.py` | which module values each function reads and changes, through every call it makes, for the borrow checker to reject a call that changes one the caller still borrows | |
| `copies.py` | a move of an immutable value that is borrowed, a field or element, or used again becomes a copy | Mojo implicit copies, moved on last use |
| `ranges.py` | deletes each `assert` of the MIR that a forward dataflow analysis proves: an `int` operation that cannot overflow, a divisor that is not zero, a list index that is in range because of a loop bound, a condition or an earlier check of the same index; a fact about `len(xs)` ends at anything that may change the list, and no fact is kept about a list that is a module value | rustc `ConstProp`, LLVM `CorrelatedValuePropagation` |
| `bounds.py` | the facts `ranges.py` keeps: sparse difference constraints `x - y <= c` over `int` locals, the `len` of a list and zero, searched for the tightest bound, eliminated when a variable changes, joined and widened at loop headers | Miné's octagon and difference-bound domains |
| `dataflow.py` | forward and backward worklist solver, and liveness | `rustc_mir_dataflow` |
| `build.py` | typed AST → MIR | `rustc_mir_build` |
| `build_places.py` | the place each expression that names one stands for, a borrow of it, and the value a lending function returns by reference | `rustc_mir_build::builder::expr::as_place` |
| `build_raises.py` | `raise` as a terminator that carries the exception, and the cause of `raise X from err` as its last operand | `rustc_mir_build` |
| `build_await.py` | `await` as a terminator that polls a future in its own block, the future of `sleep`, `gather`, a task and `wait_for`, and the boxed frame of a recursive coroutine | `rustc_mir_build` `Await` lowering |
| `build_displays.py` | list, set, dict and tuple displays, comprehensions and f-strings into MIR | `rustc_mir_build::builder::expr::into` |
| `build_cursors.py` | `zip` and `enumerate` loops: one cursor per source that reports whether it has another item and binds it, tried in order as CPython's `zip` calls `next`, with the `strict=True` length check when the loop ends | CPython `zip_next`, `rustc_mir_build::builder` |
| `build_loops.py` | the builder's blocks, locals and temporaries, and `for` and `while` as counted loops | `rustc_mir_build::builder` |
| `mir.py` | places, operands, rvalues, statements, terminators, and what each reads, writes and moves | `rustc_middle::mir` |
| `check.py` | types and use modes as side tables; a method a subclass inherits is checked only when something calls it | `rustc_hir_typeck` |
| `places.py` | the type of each variable, field, element, slice and enum member an expression reads or changes, mixed into the checker | `rustc_hir_typeck::expr` `check_expr_field`, `check_expr_index` |
| `assignments.py` | what each assignment does to its target: binds, moves, borrows a field, element or `get` result, or fills a list, dict or set whose item type is not yet known, and which changes through `inout` reach the caller, mixed into the checker | `rustc_hir_typeck::expr_use_visitor` |
| `statements.py` | assignments, `if`, `while`, `try`, `return`, `del` and the other statements, mixed into the checker | `rustc_hir_typeck::fn_ctxt::checks` `check_stmt` |
| `dispatch.py` | which subclass objects stand in for a base: where an object is boxed or lent as its base, the fields each needs, the methods each call on a base reaches, and the subclass or union type each `isinstance` test narrows to, mixed into the checker | `rustc_hir_typeck::coercion` unsizing to `dyn Trait` |
| `displays.py` | list, set, dict and tuple displays and comprehensions, a display with `*` or `**` as steps that add each part to the new value, mixed into the checker | `rustc_hir_typeck::expr` `check_expr_array` |
| `patterns.py` | which values each `case` of a `match` covers: a pattern's type, a value no case covers, a case earlier cases cover and the union members that reach the last case, by the usefulness algorithm, mixed into the checker | `rustc_pattern_analysis` |
| `narrow.py` | which optional and union variables a condition narrows to one type, and which assignments end that, mixed into the checker | mypy `binder.py` |
| `library_objects.py` | an object of a `collections` class where the program iterates it or looks up a key its loop just gave: the list or dict it holds, read in its place, mixed into the checker | |
| `loops.py` | `for` loops and `next`: what each iterable or iterator yields and how the loop variables bind | |
| `generics.py` | generic functions, methods and classes: the type each call's arguments give each type variable, and the copy of the function, method or class lowered, resolved and checked for those types, so later stages see only plain functions and classes | rustc monomorphization, `rustc_infer` unification |
| `method_values.py` | a class, an enum, a builtin, `Class.method`, `str.upper` or `obj.method` where a `Callable[...]` is expected: a function of its own that calls it, made when the expression is checked, with the object a bound method belongs to as its first captured variable, mixed into the checker | `rustc_hir_typeck::closure`, Python bound methods |
| `function_values.py` | nested functions, lambdas and `Callable[...]` parameters: the signature of each lifted function, a function passed as a value and a call of a parameter, mixed into the checker | `rustc_hir_typeck::closure` |
| `collect.py` | class fields and function signatures, before any body is checked | `rustc_hir_analysis::collect` |
| `operators.py` | operators, comparisons and `in`, mixed into the checker | `rustc_hir_typeck::op` |
| `callee.py` | calls of functions, constructors, builtins and user methods, mixed into the checker | `rustc_hir_typeck::callee` |
| `temporals.py` | constructors, class methods and methods of `date`, `time`, `datetime`, `timedelta` and `timezone`, and an f-string spec on them read as `strftime`, mixed into the checker | CPython `Lib/datetime.py` |
| `math_calls.py` | the calls of `math`: the argument types each function takes, the lists of `prod`, `fsum` and `dist`, and the names it refuses with a reason, mixed into the checker | `rustc_hir_typeck::callee` |
| `awaits.py` | `await`, `anext` and `aclose` of an async generator, `asyncio.sleep`, `create_task`, `gather`, `wait_for` and the methods of a task: a coroutine is only awaited or handed to a task, and a task takes owned or copied parameters only, mixed into the checker | `rustc_hir_typeck` `check_expr_await` |
| `web_calls.py` | the types of the `$web_...` calls the web stages write, mixed into the checker | |
| `exception_values.py` | an exception as a value: one made without raising it, `isinstance` of one, its `args`, `__cause__`, `__context__`, `__suppress_context__` and `__notes__`, `add_note` on the name of a handler, a user exception object kept as an `Exception`, and the refusal to compare two, mixed into the checker | CPython `Objects/exceptions.c` |
| `exception_c.py` | the C of an exception value: its `repr`, `args`, notes, the exceptions a `__cause__` and `__context__` give, the exceptions made without a raise, and the name of each exception class, with `runtime/exceptions.h` holding the struct and its chain | CPython `Objects/exceptions.c` |
| `decimal_check.py` | the calls of `Decimal`, `UUID`, `uuid4` and `uuid5`, `quantize` with its rounding name, the other `Decimal` methods and `UUID.hex`, mixed into the checker | `rustc_hir_typeck::method` |
| `system_calls.py` | the calls of `os`, `os.path`, `sys.exit`, `time`, `random` and `logging`: the table of `system.py` read for each call, its arguments bound, typed and checked against the table, a list the call hands out items of checked as unshared, mixed into the checker | `rustc_hir_typeck::callee` |
| `fs_calls.py` | a `Path`: its `/`, constructor, properties and methods as calls of the library functions `Path__NAME` of `library/pathlib.py`, and the types of the `ttfs__...` calls those functions make, mixed into the checker | `rustc_hir_typeck::method` |
| `dataclass_calls.py` | the hidden calls of `replace`, `astuple`, `fields` and `is_dataclass`: `replace` as the constructor call with the old field read for each field not given, the others as calls of the functions `dataclass_funcs.py` wrote, mixed into the checker | `rustc_hir_typeck::callee` |
| `enum_calls.py` | a method, property or field of an enum member as a call of the function `enum_lower.py` lifted out of the class, and `str(m)`, `print(m)` and an f-string field of a member whose enum defines `__str__` as a call of it, mixed into the checker | `rustc_hir_typeck::method` |
| `methods.py` | the methods of `list`, `str`, `dict` and `set`: the arguments each takes, the type it gives and the change it makes to its receiver, mixed into the checker | `rustc_hir_typeck::method` |
| `byte_methods.py` | the `bytes` type's methods, `bytes.fromhex`, and `str.encode` and `bytes.decode` with the codec and error handler as literals the checker turns into constants, mixed into the checker | `rustc_hir_typeck::method` |
| `number_methods.py` | the methods of `int` and `float` (`bit_length`, `to_bytes`, `as_integer_ratio`, `hex` and the rest), `int.from_bytes`, `float.fromhex`, the reads of `real`, `imag`, `numerator` and `denominator`, and the refusal of `str.maketrans` outside `translate`, mixed into the checker | `rustc_hir_typeck::method` |
| `files.py` | `open`, `input` and the methods of a file: the modes, the types each method takes and gives, and a file kept in its variable, mixed into the checker | `rustc_hir_typeck::method`, Rust's `std::fs::File` |
| `context.py` | the checker state and methods each mixin reads, declared once so every mixin type-checks | `rustc_hir_typeck::FnCtxt` |
| `lower.py` | desugaring before names are resolved: each `match` into an `if`/`elif` chain of tests and capture assignments, each `key=` into a list comprehension of keys, a `map(f, xs)` or `filter(f, xs)` that a `for`, a comprehension or `list`, `sum` or `join` reads into the generator, loop or comprehension it means, `list(x)` and `dict(x)` into comprehensions whose loop variables each record the code they stand for and whether it copies, hands out or reads the items, so the checker states a broken rule in the program's words, `d.setdefault(k, v)` into the entry `d[k]` that adds `v` first, `a = b = v` into one temporary stored into each target, `a, *rest = xs` into a length check, an index for each name and a comprehension for `rest`, `(*xs, y)` into `tuple([*xs, y])`, `print(*xs)` into a `join`, and `@classmethod` into `@staticmethod` | `rustc_ast_lowering` |
| `walks.py` | a parameter that a function rebinds to a field or element of itself, as `node = node.after` while walking a structure, read through a local that borrows it, as `cur = node` first would | `rustc_ast_lowering` |
| `declared.py` | `x: T` without a value: the annotation moves to the first assignment of `x` that follows, so the borrow checker finds the paths that leave `x` unassigned | `rustc_ast_lowering` |
| `keywords.py` | calls of a function with `**kwargs: T`: the keywords no parameter takes as one `dict[str, T]` argument, a `**d` argument merged into it with CPython's `TypeError` for a name given twice, `f(*pair)` of a tuple of known length as its parts and `f(*xs)` of a list as `tuple(xs)` | CPython `PyEval_EvalCode` argument binding |
| `stores.py` | `d[item.id] = item` with its key read first, and a name used again after `d[k] = item`, `self.last = item` or `xs.append(item)` read back from where it was stored | `rustc_ast_lowering` |
| `key_arguments.py` | the `key=` of `sorted`, `min`, `max` and `list.sort` as a list comprehension of keys, a method such as `key=self.size` or `key=str.lower` as its call, and `key=d.get` over `d` as `d[k]` | `rustc_ast_lowering` |
| `choices.py` | `a or b` outside a condition into `a if a else b`, with `a` kept in a temporary unless reading it twice is free | `rustc_ast_lowering` |
| `async_loops.py` | each `async for` into a `while` that awaits `anext` and ends at `StopAsyncIteration`, dropping the iterator it made after the loop, and an async comprehension that is the whole value of an assignment, `return` or statement into that loop adding to a collection | `rustc_ast_lowering` |
| `unpacking.py` | `a, *rest = xs` into one assignment per target, after a test that `xs` holds enough items | `rustc_ast_lowering` destructuring assignment |
| `builtin_lowering.py` | `format(x, "spec")` into the f-string it means, `ascii(x)` into a native call over `repr(x)`, and a set operation or comparison of `d.keys()` views into the same operation on `set(d)` | `rustc_ast_lowering` |
| `templates.py` | each `str.format` and `str.format_map` call and `%` with a literal template rewritten into the f-string it means, its fields matched to its arguments with CPython's messages | CPython `Objects/stringlib/unicode_format.h`, `PyUnicode_Format` |
| `system_rewrite.py` | `sys.argv` as `sys.$argv()`, `os.environ[k]` and `k in os.environ` as calls, `logging.INFO`, `sys.maxsize` and `os.sep` as their values, `os.path.join` of more parts as nested calls, and each call of a logger, whether `logger = logging.getLogger(...)` of the module or `logging.getLogger(...)` written out, as one `logging.$log(name, level, message, root)` call whose message is the `%` of its template and values | `rustc_ast_lowering` |
| `closures.py` | each nested `def` and lambda lifted into a function of its own that takes the variables it reads from the functions around it as its first parameters, its calls passing them and its other uses made into function values, as lambda lifting does | `rustc_ast_lowering` closures, Johnsson's lambda lifting |
| `class_attributes.py` | each constant of a class body written as a `@property` that returns its value, before subclasses copy their base's methods, and each `Cls.NAME` read and each `self.NAME` read in `__init__` replaced by that value | `rustc_ast_lowering`, mypy `ClassVar` |
| `inherit.py` | each subclass given copies of its base's fields and methods, with the type arguments of a generic base in place of its type variables, each method compiled again for the subclass, `super().m()` turned into a hidden copy of the base's `m` and `super().__init__(...)` into the base's object unpacked into the subclass's fields | Rust's default trait methods, compiled for each implementing type; C++ class templates, whose member functions are instantiated only when used |
| `dataclass_init.py` | the `__init__` of a `@dataclass` that has a keyword-only field, a `default_factory` or a `__post_init__`, written from the fields, as the generated `__init__` of CPython's `dataclasses` | CPython `Lib/dataclasses.py` `_init_fn` |
| `contexts.py` | each `with` into the entry, a `try` that runs the exit on the exception path and a copy of the exit on every `return`, `break` and `continue` out of the body; the `__enter__` and `__exit__` of a class and each `@contextmanager` generator as plain functions; each `@asynccontextmanager` function written into the `async with` that enters it, around its body, and `aclosing(x)` as an `aclose` on exit | `rustc_mir_build::builder::scope` exit scopes, CPython `with` |
| `file_lowering.py` | `sys.stdin`, `sys.stdout` and `sys.stderr` as hidden locals, `print(..., file=f)` and `f.writelines(xs)` as calls of `write`, and `for line in f` as a loop of `readline` | `rustc_ast_lowering` |
| `resolve.py` | which variable each name refers to: one walk over a stack of comprehension, handler and loop scopes | `rustc_resolve` |
| `consteval.py` | module constants and default values, evaluated once at compile time | `rustc_const_eval` |
| `hashing.py` | the `hashlib`, `hmac`, `secrets` and `base64` imports of a program: each module written as typethon source that calls the typed C functions of `digest.h`, and each `hashlib.sha256` or `hmac.new` name in the program replaced by the function that stands for it | CPython `Lib/hashlib.py`, `Lib/hmac.py`, `Lib/base64.py` |
| `natives.py` | typed C functions the compiler's own typethon source calls by name, with the types each takes and gives, and the parsing of that source into nodes placed at the code it stands for | `rustc_codegen_ssa::mir::intrinsic` |
| `native_calls.py` | the types of the `$native_...` calls: the C function whose argument types fit, mixed into the checker | `rustc_hir_typeck::callee` |
| `auth_imports.py` | after `hashing.py`: the `jwt`, `jose`, `pwdlib`, `passlib` and `bcrypt` imports of a program, in every spelling (`import jwt`, `from jwt.exceptions import InvalidTokenError`, `from jose import JWTError, jwt`, `import x as y`): each name used is replaced by the function or class of the typethon source that stands for it, that source is added after the imports, a literal `algorithm` that is not HS256, HS384 or HS512 and a `PasswordHash` or `CryptContext` of a kind typethon lacks are rejected, and `exp`, `iat` and `nbf` given as a `datetime` are written as whole seconds; returns whether `JsonValue` is needed | PyJWT `api_jwt.py`, python-jose `jwt.py`, pwdlib `PasswordHash`, passlib `CryptContext`, `rustc_ast_lowering` |
| `jwt_prelude.py` | the typethon source of PyJWT and python-jose over the natives of `digest.h`: the compact signed token with PyJWT's separators and key order, `decode` with the order of PyJWT's checks (segments, header, signature, payload, `require`, `iat`, `nbf`, `exp`, `iss`, `aud`, `sub`, `jti`), its messages and its exception classes, and the `jwt_seconds` native that makes a `datetime` whole seconds | PyJWT `api_jws.py`, `api_jwt.py`, `exceptions.py`, python-jose `jwt.py` |
| `password_prelude.py` | the typethon source of `bcrypt`, `pwdlib` (`PasswordHash`, `Argon2Hasher`, `BcryptHasher`) and `passlib.context.CryptContext`: the `$2b$` and `$argon2id$` strings, their parsing and the constant-time comparison, over the natives of `bcrypt.h` and `argon2.h` | bcrypt, pwdlib `password_hash.py`, passlib `context.py`, argon2-cffi |
| `password_c.py` | the tables `bcrypt.h` and `argon2.h` read, computed when a program needs them: the 1042 words of the Blowfish P-array and S-boxes, which are the hexadecimal digits of pi by Machin's formula, and BLAKE2b's initial words from the square roots of the first primes; the headers are emitted only for a program that calls `tt_bcrypt_` or `tt_argon2_`, and `jwt_time.h` only where a `datetime` becomes seconds | OpenBSD `bcrypt.c`, `blowfish.c`, RFC 9106, RFC 7693 |
| `digest_c.py` | the tables `digest.h` reads, the SHA and MD5 constants computed from the first primes and from sines, emitted before the header and only for a program that calls it, and `gzip.h`, which includes `zlib.h` and makes the driver link `-lz`, emitted only for a program that calls `tt_gzip_compress`, and `gzip_stream.h`, which holds the deflater of a live answer behind the function pointers of `tt_deflate` and is emitted only for a program that calls `tt_gzip_live` | CPython `Modules/_hashopenssl.c`, `Modules/zlibmodule.c` |
| `web_mounts.py` | `app.mount` and `StaticFiles`: which app serves, which it mounts and at which path, and the route a served folder is, mixed into the scanner of `web.py` | starlette `routing.py` `Mount` |
| `web_routes.py` | the routers of a program while `web.py` reads it: the settings each merges into its routes and the routes that wait to be made, and which parameters a websocket route may have | FastAPI `routing.py` |
| `web_security.py` | `OAuth2PasswordBearer`, `HTTPBearer`, `HTTPBasic`, `APIKey*` and the classes of `fastapi.security`: the dependency function each scheme assigned at module level means, its 401 answer and the security scheme `openapi.py` lists | FastAPI `fastapi/security/` |
| `re_module.py` | `import re`: each pattern, given as a literal or a module constant, compiled once with its flags, and each call of `re` or of a pattern rewritten to the prelude function of its group count, the prelude added after the imports | CPython `Lib/re/__init__.py`, `rustc_ast_lowering` |
| `project.py` | the files of a program joined into one module before the front end reads it: each import of a project file read in CPython's import order, each file once, with the imports of other modules hoisted to the top, and a missing file, an import cycle that CPython breaks with `ImportError`, a name used in a file that does not define it and a type-only import used at run time rejected | CPython `importlib` `_find_and_load`, rustc's module tree before name resolution |
| `project_rename.py` | the walk over each file's statements that replaces a name imported from another file, and `mod.name` of an imported module, with the name of the definition, and gives a definition whose name another file also uses a name no source text uses, with the scopes of functions, classes and comprehensions it needs | `rustc_resolve` |
| `web.py` | the routes, routers, handlers and options of a FastAPI app, read from the module and taken out of it | FastAPI `applications.py`, `routing.py` |
| `web_rewrite.py` | each name of FastAPI in the program into the class or function of the prelude it stands for | |
| `web_state.py` | `app.state.NAME`, `request.app.state.NAME`, `request.state.NAME` and the state a lifespan yields, in the functions of the program and in the module's own statements: the type of each field from its assignments, one class `WebState` of the app and one `WebRequestState` in each request, a read that raises `AttributeError` where nothing has assigned the field yet, and the module's statements moved to the start of the lifespan | Starlette `State`, `Request.state` |
| `web_lower.py` | one `async` function per route that reads its parameters, runs its dependencies in FastAPI's order and calls the handler, and the functions that pick a route and answer an exception | FastAPI `solve_dependencies`, `get_request_handler` |
| `web_tasks.py` | each function a program passes to `BackgroundTasks.add_task` as a class of its arguments and a branch of the coroutine that runs them | Starlette `BackgroundTasks` |
| `web_handlers.py` | a copy of each handler whose every `return` writes the answer, a dict or list display as JSON text in place | |
| `web_stream.py` | a `return StreamingResponse(X, ...)` in a route function, which `web_rewrite.py` first writes as the chunks of `X` joined, written in the handler copy as the head sent, then each chunk of `X` sent as it is made, then the end, inside the route's own frame (as `try` or `with` around the `return` is left first, by a `while True` around the function), and which of the calls `X` makes are async generators | Starlette `StreamingResponse.stream_response` |
| `json_value.py` | `typing.Any` and the `json` module: the class `JsonValue` that holds a JSON text, written in typethon and added once to a program that names `Any`, imports `json`, calls `model_dump`, `model_validate` or `Model(**x)`, or serves requests, and each `json.dumps` and `json.loads` call as a call of its functions; the checker converts a typed value to it and it to a typed value with `web_calls.py`'s `json_conversion`, `web_c.py` writes the C of each conversion | pydantic `JsonValue`, CPython `json` |
| `web_inline.py` | a dependency that yields written into the route around the statements that follow it | `rustc_mir_transform::inline` |
| `web_prelude.py` | `Request`, `Response`, `HTTPException`, `UploadFile` and the rest, written in typethon | Starlette `requests.py`, `responses.py` |
| `web_ids.py` | a `generate_unique_id_function` evaluated at compile time for each route | FastAPI `generate_unique_id` |
| `re_prelude.py` | `Match`, `Pattern` and the functions that find, split and replace, written in typethon over the four functions of `re_module.h` | CPython `Lib/re/__init__.py`, `Modules/_sre` |
| `web_params.py` | what each parameter of a route or dependency is and the constraints on it | FastAPI `analyze_param` |
| `web_names.py` | the names the web stages and their C agree on | |
| `function_rules.py` | after `syntax.validate`: which functions may leave out the return annotation (`main` and `__init__` are given `-> None`, an extension module, a generator, a decorated, abstract or generic function keep the demand), and the `global NAME` statements of a function: checked, taken out and recorded for `resolve.py` | TypeScript return type inference, CPython `symtable` |
| `stdlib.py` | the standard library written in typethon: each `from itertools import chain` or `import itertools` is replaced by the definitions of `src/typethon/library/` the program names and those they use, renamed so none meets the program's names, with every position before line one so no message points into them; a call of `islice`, `accumulate`, `zip_longest`, `groupby` or `reduce` picks the definition for its arguments, and the forms below `stdlib_forms.py` make are written in place of the call; a name that cannot be given is refused with its reason | rustc's `std` crate, whose items a program reaches by `use` and which compiles with it |
| `stdlib_factories.py` | the factory of each `defaultdict(...)`: a builtin or library class, a class, a function or a lambda of the module, found before the rewrite so an annotation `defaultdict[K, V]` picks the factory whose value type it names, with a lambda's type read from its literal, class call or nested `defaultdict`, and the value type's free parts bound by matching | Python `defaultdict`, rustc's trait selection by type |
| `stdlib_forms.py` | the forms the library is not a plain function for: `itemgetter`, `attrgetter` and `partial` of literals as lambdas, a `@cache` or `@lru_cache(maxsize=None)` function as a wrapper over a table of its results and the function itself, and `defaultdict` as a copy of one template class for each kind of value, with the default written in place of `made()` | Rust `macro_rules!` expansion, C++ class templates |
| `decorators.py` | before everything else: each decorator written in the program applied at compile time, the wrapper copied once per decorated function with `*args: P.args, **kwargs: P.kwargs` written as the function's own parameters and `func(*args, **kwargs)` as a direct call of the original, which is kept under a name of its own; a decorator's arguments, `nonlocal` variables and `func.__name__` become values written in place, `@functools.wraps(func)` and `ParamSpec` leave no trace, and a decorator that is only used this way is removed | C++ template instantiation, Rust `macro_rules!` expansion |
| `context_forms.py` | before everything else: `with contextlib.suppress(...)`, `nullcontext`, `closing` and `redirect_stdout` into the `try` each means, and `io.StringIO`, `io.BytesIO` and `TextIO` read as the classes of the `io` library | CPython `Lib/contextlib.py`, `rustc_ast_lowering` |
| `struct_forms.py` | `struct.pack`, `unpack`, `unpack_from`, `iter_unpack`, `calcsize` and `Struct` with a format written out: the layout worked out at compile time with CPython's `struct`, and one typed function per format that reads and writes the bytes | CPython `Modules/_struct.c` |
| `enum_lower.py` | before the web stages: each method, `@property`, `@staticmethod` and `@classmethod` of an enum lifted into a function `Enum__name` after the class, `Enum.NAME = OTHER` aliases, the values of an enum with tuple, float or `__init__` values as one function per field that picks the member's constant, `len(Enum)`, `Enum["NAME"]` and `m in Enum` as constants and calls; a member stays a small integer | CPython `Lib/enum.py`, `rustc_ast_lowering` |
| `flag_lower.py` | before the web stages: each `class P(Flag)` into a plain class that holds the int `value`, checks it as `Flag`'s default `STRICT` boundary does, has `|`, `&`, `^`, `~`, `in`, truth, `==`, iteration, `name`, `str` and `repr` as methods, each `P.NAME` read as `P(value)` and a loop over `P` as a list | CPython `Lib/enum.py` `Flag` |
| `dataclass_funcs.py` | `replace`, `astuple`, `fields` and `is_dataclass` of `dataclasses`: each call becomes a hidden call the checker resolves by the class of its argument, with the functions `C__astuple` and `C__fields` written for each dataclass | CPython `Lib/dataclasses.py` |
| `total_ordering.py` | `@total_ordering` as the `__le__`, `__gt__` and `__ge__` that `functools` builds from `__lt__` and `==` | CPython `Lib/functools.py` |
| `fs_lower.py` | before everything else: `p.open(...)` into `open(p, ...)`, and a `csv` reader over a file into a reader over `f.readlines()`, a `csv` writer and its `writerow`, `writerows` and `writeheader` into `f.write(...)` of the formatted text | `rustc_ast_lowering` |
| `import_forms.py` | `from re import compile as rx` and `import re as regex` written as `re.compile` and `re` in every scope that does not define the name again, and the arguments a call gives matched to the names of its parameters | CPython `Python/compile.c` `compiler_from_import` |
| `fs.py` | the `ttfs__...` calls of the file system library modules, their types and the `tt_fs_` C each becomes | |
| `syntax.py` | top-level, class and signature shape, and the builtin and imported names a program may use, and each `math.pi`, `math.e`, `math.tau`, `math.inf` and `math.nan` written as the float it is | CPython `Python/ast.c` |
| `entry_guard.py` | the shape of the `if __name__ == "__main__"` guard: `main()` or `asyncio.run(main())`, once, at the end | |
| `imports.py` | the modules and names a program may import, and what to write for one typethon lacks | |
| `module_values.py` | module-level lists, dicts, sets and objects: which top-level assignments build a value when the module loads, the order they and what they call must be defined in, and the function that builds them all once before `main()`, whose locals become the static values every other function borrows read-only | CPython module execution; Rust `static` with a `LazyLock` |
| `markers.py` | the markers a class and its methods carry that only the checker of the source reads: `ABC`, `Protocol`, `@abstractmethod`, `@override` and `@name.setter` are erased, the abstract methods each class leaves are counted for the error at a call that builds it, a protocol becomes a type variable bound to it on each parameter that names it, and a setter becomes a method of its own | `abc`, `typing.Protocol`, mypy's protocol check |
| `exception_classes.py` | an exception class with fields into a class whose objects a `raise` throws, with the text CPython keeps in `args` computed where the object is made | CPython `BaseException_new` |
| `shared_attributes.py` | before `syntax.py`: a class constant that code assigns through its class, `Counter.count += 1` or `cls.count += 1`, into a module value `Counter__count` the assigning function declares `global`, which the constant's property returns | CPython class attribute lookup |
| `nested_classes.py` | before `syntax.py`: each class or enum written in a class body moved before its outer class under its own name, and `Outer.Inner` read as `Inner` | CPython class namespaces |
| `dataclass_tools.py` | `asdict(obj)` as the `JsonValue` that `pydantic_dumps` writes, and the check that the object's fields are ones CPython's `asdict` and the JSON writer agree on | CPython `Lib/dataclasses.py` `asdict` |
| `web.py` | a program with `app = FastAPI(...)`: collects the apps (the served one and those it mounts, as a tree of `web_model.WebApp`s with their `Mount`s), their routers, `include_router` calls, route decorators and exception handlers into a `web_model.WebApp` each, one `RouteSpec` per route with its prefixes, tags, dependencies and responses merged as FastAPI merges them, and removes them from the module | FastAPI `routing.py` |
| `web_rewrite.py` | the names of `fastapi` and `starlette` in the rest of the module: `Request` and the response classes become `WebRequest` and `WebResponse`, `status.HTTP_...` the number, a `JSONResponse(...)` call its intrinsic, `x: T = await request.json()` a read of `T`, and a route's parameters lose their `Annotated` markers and `Depends(...)` defaults | |
| `web_lower.py` | each route as a function `$web_routeN` that reads its parameters through `$web_...` intrinsics typed by the target annotation, solves dependencies in FastAPI's order with per-request caching, calls the handler and writes its response; one function per app that dispatches its routes with starlette's 404 and 405 and answers its own exception handlers; the entry `$web_entry` that picks the app whose routes decided the request | FastAPI `dependencies/utils.py`, starlette `routing.py` |
| `web_middleware.py` | each middleware as a function of its own that takes the request and gives the response of the layer inside it, outermost first: `@app.middleware("http")` and the `dispatch` of a `BaseHTTPMiddleware` class with `call_next` replaced by the layer inside, and `CORSMiddleware`, `TrustedHostMiddleware`, `HTTPSRedirectMiddleware`, `GZipMiddleware` and `SessionMiddleware` written as source from their options; the innermost layer runs the routes (a route that streams runs as a job of its own that `$web_run_inner` starts and polls up to its head, and that `tt_web_poll` keeps polling after the layers have returned) and takes their answer out of the request | starlette `applications.py` `build_middleware_stack`, `middleware/base.py` |
| `web_origin.py` | `CORSMiddleware(allow_origin_regex=...)`: before the `re` stage, each pattern written as the `re.fullmatch` function of the origin it means, so `re_module.py` compiles it, and the name of that function in the option | starlette `middleware/cors.py` |
| `web_urls.py` | `request.url_for`, `app.url_path_for` and `router.url_path_for` of a literal route name: the route that has the name and the path parameters, its path built with the convertors' checks, and `NoMatchFound` as a compile error | starlette `routing.py`, `datastructures.URLPath` |
| `web_session.py` | the `WebSession` class that `request.session` is, the signing and reading of its cookie as itsdangerous's `TimestampSigner` does it, written as typethon source over the natives of `digest.h`, and the layer of `SessionMiddleware` that reads the cookie before the request and sets or clears it after | starlette `middleware/sessions.py`, itsdangerous `signer.py` |
| `web_gzip.py` | the rules that decide whether an answer is compressed, the headers it gets, and the layer of `GZipMiddleware`; the bytes come from `tt_gzip_compress` in `runtime/gzip.h`, which calls the system zlib with the settings of CPython's `zlib.compressobj(level, DEFLATED, 31)`; for a live stream `ttw__gzip_open` sets a deflater on the connection (`tt_gzip_live`), which sync-flushes each chunk and finishes at the end | starlette `middleware/gzip.py` |
| `sync.py` | `asyncio.Lock`, `Event`, `Condition`, `Semaphore`, `BoundedSemaphore`, `Queue`, `QueueFull`, `QueueEmpty` and `timeout` before the web stages: each name written as the class of the prelude it stands for, `asyncio.timeout(s)` as `AsyncioTimeout(float(s))`, `gather(*[f(x) for x in xs])` as a `gather` of `create_task(f(x))` in a list, and the classes the program names put after the imports | CPython `Lib/asyncio/locks.py`, `queues.py`, `timeouts.py` |
| `sync_prelude.py` | the classes that port `locks.py`, `queues.py` and `timeouts.py` line by line over a few native calls on one shared block, `runtime/sync.h`: its waiter list, its two counters and the items of a queue; a waiter is a future of the loop that a wake-up, a cancel or the end of the wait marks | CPython `Lib/asyncio/locks.py`, `queues.py`, `timeouts.py` |
| `sync_c.py` | the C of `sync_push` and `sync_pop`, one pair for each item type of a queue: move the item into the block's ring buffer, with the drop of its type for the items left at the end, and out again | |
| `sqlite.py` | `import sqlite3` before the web stages: removes the import, writes each `sqlite3.NAME` as the class, function or exception the prelude holds, `with conn:` as `with SqliteScope(conn):`, and puts the prelude after the imports | PyO3's module registration |
| `sqlite_prelude.py` | `Connection`, `Cursor`, the exception hierarchy and `connect`, written in typethon over a few native handle calls | CPython `Modules/_sqlite` |
| `sqlite_calls.py` | the types of the `$sqlite_...` calls, the packing of SQL parameters into one `bytes`, and a row read as the type it is assigned to, mixed into the checker | `rustc_hir_typeck` expectation |
| `sqlite_c.py` | the C of a program that imports `sqlite3`: the `#define`s of its exception codes, the packing of each parameter type and the check and building of each row type | |
| `web_params.py` | the kind of each route parameter, as FastAPI's `analyze_param` decides it, its constraints, aliases and dependencies, and the types of annotations | FastAPI `dependencies/utils.py` |
| `web_names.py` | the names the web stages write into the program: the `$web_...` intrinsics and what each takes and gives, the classes `Request` and `Response` stand for, and their declarations | |
| `class_shape.py` | class, enum, named tuple and exception shape: the fields, methods and decorators a class body may hold | CPython `Python/ast.c` |
| `dataclass_shape.py` | the options of `@dataclass(...)`, each `field(...)` and the expression a `default_factory` makes | CPython `Lib/dataclasses.py` |
| `conversions.py` | builtin conversions such as `int`, `round` and `divmod`: the types each takes, the type it gives and the C that computes it, and the `math` functions (their arities, argument kinds and C) and `str` methods by name, read by the checker and the emitter | |
| `system.py` | the table of what `os`, `os.path`, `sys.exit`, `time`, `random` and `logging` give: the arguments, result and C of each call, the constants, the C that depends on a type, the headers a program needs, and the checks of a logger's name and a log format | CPython `Modules/posixmodule.c`, `Lib/random.py`, `Lib/logging/__init__.py` |
| `modes.py` | the mode of each parameter written without one, learned from the errors of the borrow check and checked again until nothing changes | Rust closures' capture inference |
| `special.py` | the special methods a class may define, their parameter counts and result types, and which classes show, compare and order by a method of their own, read by the checker, the builder and the emitter | CPython data model |
| `model_web.py` | after checking, each model's fields with their checked types for the web stages, and the errors for a model printed with `str`, a frozen model assigned to | `rustc_hir_typeck` after-checks, pydantic `BaseModel` |
| `url_prelude.py` | before `collect_web`: each name of pydantic's URL types (`HttpUrl`, `AnyUrl`, `PostgresDsn`, `RedisDsn` and the rest) a program imports into a class of its own that holds the normalized text and reads its parts, and each `Annotated[AnyUrl, UrlConstraints(...)]` into a class named for its constraints | pydantic `networks.py` |
| `url_types.py` | the constraints of each URL type (schemes, length, default host, port and path, whether it takes several hosts) and the names of the classes that stand for them, read by the JSON stage, the OpenAPI schema and the parameter kinds | pydantic `UrlConstraints` |
| `models.py` | before `syntax.py`: each `class M(BaseModel)` into a `@dataclass` class, each call of a model with its defaults filled in, and the `pydantic` imports removed | pydantic `_model_construction`, `rustc_ast_lowering` |
| `type_adapters.py` | `NAME = TypeAdapter(T)` at module level and each call of its `validate_json`, `validate_python`, `dump_json` and `dump_python` into a function of its own over `pydantic_loads` and `pydantic_dumps`, which take the title of an error from the type | pydantic `TypeAdapter` |
| `model_source.py` | the checking `__init__` of a model, its validators, `model_copy` and JSON methods, written as source text and parsed, and the helpers that print `ValidationError` as pydantic does | pydantic-core `ValidationError` |
| `model_aliases.py` | `NAME = Annotated[T, AfterValidator(f), ...]` at module level, taken out of the module and written into each model field whose whole annotation is `NAME`, and refused where `NAME` is used anywhere else | pydantic `Annotated` type aliases |
| `model_annotated.py` | `AfterValidator`, `BeforeValidator` and `PlainSerializer` in the `Annotated[...]` of a model field, each written as the method a `@field_validator` or `@field_serializer` would be, calling the function, lambda or `str` method it names, and the `str_to_lower`, `str_to_upper`, `str_min_length` and `str_max_length` of `model_config` as the checks of each `str` field | pydantic `functional_validators.py`, `functional_serializers.py` |
| `model_settings.py` | a `BaseSettings` class: the typethon source of the `.env` reader and of the object that gathers a settings model's JSON from the environment variables and the files, the method each class gets that lists its variables, and `Settings(...)` as `Settings.model_validate` of that JSON with the keywords merged over it | pydantic-settings `EnvSettingsSource`, `DotEnvSettingsSource`; python-dotenv `parser.py` |
| `model_computed.py` | the options of `@computed_field(alias=, repr=, return_type=, title=, description=)`, and the docstring that is its description | pydantic `ComputedFieldInfo` |
| `model_generics.py` | a generic model's type variables, the fields a child of `Page[int]` or `Page[T]` takes with the type argument in place of the variable, and `TypeVar(bound=BaseModel)` read as a plain type variable | pydantic `_generics.py` |
| `model_specs.py` | the `include=` and `exclude=` literals of `model_dump` and `model_dump_json` read into a `DumpSpec` and replaced by its number | pydantic-core `filter.rs` |
| `model_calls.py` | `Model.model_construct(...)` as a call that skips the checks, `Model.model_json_schema(...)` as a marked text, and `Model.model_fields` where only its keys are read | pydantic `BaseModel` |
| `model_schemas.py` | after checking, each marked `model_json_schema` text replaced by the schema `openapi_schema.py` makes of the model, in pydantic's `$defs` form | pydantic `json_schema.py` |
| `dump_specs.py` | the C tables of each `DumpSpec` and the functions that pick the entry a field's name leads to while a model is written | pydantic-core `filter.rs` |
| `model_extra.py` | `extra="allow"`: the hidden field `model_extra` of a model, `__pydantic_extra__` read as it, and the keywords of a call that name no field gathered into it | pydantic `BaseModel.__pydantic_extra__` |
| `model_classes.py` | a model field that names a plain class of the program, refused unless the model sets `arbitrary_types_allowed` | pydantic `GenerateSchema` for an arbitrary type |
| `model_fields.py` | what `Field(...)`, `Annotated[...]` and `model_config` say about a model, read once into plain data | pydantic `FieldInfo`, `ConfigDict` |
| `model_types.py` | `PositiveInt`, `NonNegativeInt` and the other limit aliases, `conint`, `confloat`, `constr`, `conlist` and `conset` read as the plain type and the `Field(...)` limits they stand for, on a model field and on a route parameter, and the same names as the plain type everywhere else | pydantic `types.py`, `annotated_types` |
| `model_info.py` | the `info: ValidationInfo` parameter of a `@field_validator`: `info.data["x"]`, `info.data.get("x")` and `"x" in info.data` as reads of the field `x` declared before the checked one, `info.field_name` as the checked field's name, and `info.context` as `None`, so the validator becomes a method of the model | pydantic `ValidationInfo` |
| `web_model.py` | the data the web stages share: models, fields, routes, apps and what each route reads and answers | rustc `rustc_middle::ty` |
| `decimals.py` | `Decimal` and `UUID`: the names `decimal` and `uuid` provide, the types of their operators and comparisons, the C of their conversions and methods, read by the checker, the builder and the emitter | CPython `Lib/_pydecimal.py`, `Lib/uuid.py` |
| `datetimes.py` | the types of `date`, `time`, `datetime`, `timedelta` and `timezone` as named tuples of ints, the names `from datetime import` gives, the signature of each constructor, method and operator, and the rewrite of `datetime.date` and `UTC` into the names later stages see; the C is `runtime/datetime.h` and `datetime_text.h`, which `emit_c.py` adds for a program that holds one of the types, and `datetime_json.h`, which `json_c.py` adds where one is read or written as JSON | CPython `Lib/datetime.py`, `Modules/_datetimemodule.c`, speedate |
| `program.py` | the typed program: functions, classes and side tables, with the bindings `resolve.py` and the keys `lower.py` fill | `rustc_middle::ty` |
| `format_spec.py` | f-string format specs, parsed once for checking and emitting | CPython `Python/formatter_unicode.c` |
| `types.py` | type model and the exception hierarchy; `LitT` and `NewT` are `Prim`s that compare equal to their base, so every stage below the checker sees `str` or `int`, and `refined_slot` is where the checker keeps the values and the distinct type | TypeScript literal types, mypy `NewType` |
| `astutil.py` | shape helpers on Python AST nodes every stage reads: call arguments, access paths, structural equality, the names and parts of an annotation | `rustc_ast::util` |
| `regex_compile.py` | a pattern parsed with CPython's own parser and compiled to the words `regex.h` runs: groups, back references, counted and lazy repeats, atomic groups, look-around, flags, and the template of a replacement | CPython `Lib/re/_compiler.py`, `_parser.py` |
| `errors.py` | `CompileError` and its diagnostics: code, span, notes and fix, printed as text or JSON | `rustc_errors` |
| `codes.py` | the error codes, one kebab-case name per rule, each explained in `explain/CODE.md` with a rejected and an accepted program that `tests/test_codes.py` compiles | ty and mypy error codes, `rustc_error_codes` |

A new language feature touches the stages in this order: `check.py` types it, `build.py` lowers it to existing MIR
constructs, `borrowck.py` learns a rule only if the feature adds a new kind of access, and `emit_c.py` prints it.
A new stage is a new module added to the `layers` list at its place in the pipeline.

## How it is built

1. `ast.parse` reads the file; `inout[T]` and `own[T]` are ordinary annotations. A file that imports `pydantic` goes through `models.py` first, which
   rewrites each model class into a `@dataclass` class with the `__init__` that checks its fields, so every later stage sees plain classes. `driver.py` runs the stages below
   and calls the C compiler; `cli.py` is the command line. When a stage that every later stage reads fails for an
   item (`syntax.validate`, a class or signature, a constant, a route or a model), `items.py` finds the items that name what it defined,
   and the driver runs the stages again on the file without them, so one run shows the errors of every item that
   does not depend on a failed one, as rustc keeps going past an item with `ty::Error`. A change of a parameter mode that
   `modes.py` learns ends the run first, so no error of a run that a later run replaces is shown.
2. `driver.py` runs the front end in turn, each stage taking the output of the one before. First `project.py` reads
   every project file the entry imports (`import pkg.mod`, `import mod as m`, `from pkg.mod import name` and the
   relative forms) where CPython would find it: the entry's folder when it is a script, the folder above its package
   when the entry is a module of one, a package with or without `__init__.py`, each file once, as CPython executes
   imports one statement at a time. It joins the files into one module in that order, before `web.py` and `models.py`
   read it, so they see the routers, models and dependencies of every file as one program. A definition whose name
   no other file, builtin or import uses keeps its name; a definition whose name is also used gets a name no source
   text uses, and `project_rename.py` replaces each `mod.name` and imported name with the name of the definition.
   Messages, fixes, the text literals of the generated C, the stub and the names a web route shows are written
   with the names the program has, and each diagnostic carries the file it is in (`Span.file`), which the text and
   JSON output and `--fix` use. An entry that imports no project file skips this stage. `stdlib.py` then takes
   each import of a library module out of the program and puts in its place the definitions the typethon files of
   `src/typethon/library/` hold for the names the program uses, with what they call. Each gets a name that starts
   with `_` and the module's name, so an extension module exports none and no name of the program meets it. Their
   positions lie before line one, so `Diagnostics` finds an error inside them, drops its notes and fixes there, and
   reports it at the call that made the copy, naming `chain` where the error text names the internal name. A generic
   definition is compiled only for the types a call passes, as any generic function is. `syntax.py` and `class_shape.py` reject
   top-level statements, classes and signatures outside the subset. `lower.py` rewrites each
   `key=` of `sorted`, `min`, `max` and `list.sort` into a list comprehension of keys, as rustc_ast_lowering desugars
   `for` before type checking; a key becomes a call, so the rewrite needs no types. `templates.py` turns each `"...".format(...)` and `"..." % values` with a literal template into
   the f-string it means. It also turns each `match`
   into an `if`/`elif` chain whose tests compare the subject or call `isinstance` and whose captures are assignments, so narrowing, moves
   and borrows of captures need no rule of their own. Last, `closures.py` lifts each nested `def` and lambda into a
   function of its own whose first parameters are the variables it reads from the functions around it, found by
   Python's own scoping rules, and passes them at each call, as lambda lifting does; any other use of a function's
   name becomes a function value that carries those variables. Before that, `inherit.py`
   copies each base's fields and methods into its subclass, so every later stage sees classes without bases and
   `self.area()` in an inherited method calls the subclass's `area`, as CPython's lookup does. After it, `dataclass_init.py` writes the `__init__` of each `@dataclass` that has a keyword-only field,
   a `default_factory` or a `__post_init__`, from its merged fields, so those options need no rule of their own
   below the front end; the factory's expression is the default of its parameter, evaluated at each call. `resolve.py` then walks each
   function once with a stack of scopes, as rustc_resolve keeps a stack of ribs: each generator of a comprehension,
   each handler's `as` name and each loop whose variable is used only inside it binds its own variable, and it
   replaces each module constant with its value. `consteval.py`
   evaluates module constants and default values once, at compile time, as CPython does when it loads the module
   or runs the `def`: a division by zero, a result outside 64 bits or a text or tuple of more than 2**20 items is
   a compile error. A module-level assignment that `consteval.py` cannot fold, such as a list, dict, set, comprehension
   or call, is a module value: `module_values.py` rejects one that CPython would build before a name it reads or calls
   exists, and gathers all of them, in the module's order, into the body of one function, `__module_values__`, that
   `main()` follows, as CPython runs a module before its entry point.
3. `check.py` types every expression and records how each one is used: read, inout or owned. A statement that fails is
   recorded and the next one is checked; the variables it would have bound are unknown, and a statement that reads an
   unknown variable is skipped without an error, as rustc treats `ty::Error`; a function that asks for another run of
   `modes.py` is not checked further. `collect.py` reads
   class fields and signatures before any body, `assignments.py` records what each assignment binds, moves or borrows, `narrow.py` narrows an optional after an `is None` test and a union after an `isinstance` test, `loops.py`
   types `for` loops, `generics.py` binds each type variable of a generic function from a call's argument types and
   checks a copy of the function for them, lowered and resolved from the source as it was before lowering, so a
   generic function or method compiles once per set of types as Rust monomorphizes one, and makes a copy of a generic class the
   same way for each set of type arguments an annotation or a call names, `function_values.py` gives each lifted function its signature, typing the variables it reads by
   the variables they are and a lambda's parameters by the `Callable[...]` it is passed to, `operators.py`, `callee.py` and `methods.py` type operators, calls and the methods of builtin types, `statements.py` types statements, `patterns.py` checks each `match`'s patterns against its subject and finds a value no case covers or a case that can never run, `displays.py` types list, set, dict
   and tuple displays and comprehensions, `conversions.py` lists each builtin
   conversion with its types and its C, `format_spec.py` parses f-string format specs, and `context.py` declares the
   checker state those mixins read. The result is the typed program in `program.py`, over the type model and
   exception hierarchy in `types.py`; `astutil.py` holds the AST shape helpers every stage reads. Rejections are
   `CompileError`s from `errors.py`, each diagnostic named by a code from `codes.py`.
4. `build.py` lowers each function to MIR (`mir.py`): basic blocks of places, operands, explicit borrows and drops,
   in the shape of Rust's MIR. `build_loops.py` holds the blocks, locals and temporaries and lowers loops, and `build_displays.py` lowers displays, comprehensions and f-strings. An `int`
   operation that can fail is preceded by an `assert` that its divisor is not zero, its shift count is not negative
   and its result fits in 64 bits, as rustc's MIR asserts before an overflowing operation, so the operation itself
   is plain C arithmetic. A subscript turns a negative index into a position once, and after lowering a pass puts an
   `assert` that the position is below the list's length right before every statement that reaches into a list, as
   rustc's MIR checks bounds next to the access; nothing runs between the check and the access, so a list that
   changed length in between cannot be read out of bounds. A loop's own element access and a dict lookup's slot are
   in range by construction and carry no check, as Rust's slice iterators carry none.
   `copies.py` turns a move of a `str`, or of a tuple or optional of scalars and strings, into a copy where the
   moved place is borrowed, a field or an element, or is used again later by a liveness analysis; a move the borrow
   checker accepts stays a move, so no program that compiled before gains a copy.
   `borrowck.py` runs dataflow analyses over it (`dataflow.py`) and rejects use after a move, changes through a
   read-only borrow, aliasing inout arguments and changes to a list during a loop over it. `ranges.py` then deletes
   each `assert` it proves: a forward dataflow over the `int` locals keeps differences `x - y <= c` between locals, the
   `len` of a list and zero, learns them from each comparison a `switchInt` branches on, from an earlier `assert` that
   passed and from `len`, forgets those about a local when it is assigned and those about a list's `len` when the
   list, or a reference that reaches it, is assigned, moved, borrowed mutably or passed on, and at every `await` and
   `yield`, and widens them at loop headers, so a counted loop reads `xs[i]` and steps its counter without a check, as
   LLVM's range analysis removes the checks rustc emits. A list that is a module value is never assumed unchanged,
   because any call may change it. `drops.py` then keeps,
   removes or opens each drop by what is initialized there, and guards a drop with a flag where a value is moved on
   one path only, as rustc's drop elaboration does. Every call and `assert` has an unwind edge to a cleanup block
   that drops every owned local and ends in `resume`, as rustc's MIR does; dataflow treats a call's result as
   assigned only on its return edge, and the emitted C checks a raised flag after each call. `drops.py` points each
   unwind edge into a drop tree instead: a chain of one drop per local initialized at that edge, ordered by when each
   local first holds a value, so edges that leave the same locals initialized share their chain, as rustc's
   `DropTree` shares unwind paths and no drop on an unwind path needs a flag that only joining paths would add.
   Inside `try`, the unwind edges land in that `try`'s own block instead, which drops the temporaries made inside
   it and runs one catch per handler: a catch tests the raised class against every class the handler covers,
   takes the exception into the handler's local and clears the raised flag, or keeps unwinding to the next handler
   and then outward, as CPython's handler tests `CHECK_EXC_MATCH` and ends in `RERAISE`.
   A generator's body is MIR like any other, with a `yield` terminator that moves its value out and, like a call,
   has an unwind edge. A call of a generator gives an iterator that keeps every loan its arguments hold, and a
   reference to the iterator keeps them too, as `impl Iterator + 'a` carries the lifetimes of its arguments in Rust,
   so the caller cannot change what a live iterator reads. A function whose result type is a list or dict of objects,
   alone or in a tuple with owned parts, and whose `return` gives a list of borrows is marked `viewing` by the same
   learning loop that marks a lender: its return local is shallow, so the caller frees only the buffer, and the result
   keeps the loans of the arguments and module values the function read, as a lent value does. A function value is an aggregate of the variables its
   function reads and keeps their loans in the same way, so the call it is lent to cannot change them through
   another argument.
5. `emit_c.py` writes C from MIR: a label per basic block, by-pointer borrows, and a drop at each point where an
   owner lets go; the locals of `__module_values__` become `static` variables that it fills before `main()` and drops
   after it, while every other function reads them through a shared borrow, so a change to one is a `readonly-global`
   error; `intrinsics.py` gives the C of each builtin operation it calls. `generators.py` turns each
   generator into a struct of its locals and a function that jumps to the `yield` it stopped at, as rustc's coroutine
   transform does; closing it jumps to that `yield`'s unwind edge with `GeneratorExit` raised, which no handler
   catches, so the drop tree drops what is initialized there, as CPython's `gen_close` does.
   `coroutines.py` does the same for each `async def`, with an `Await` terminator in place of `yield`: it polls the
   future in a local of the frame and, if that is pending, stores the state and returns false; when it is
   done, its result is moved out, and a failure unwinds through the terminator's unwind edge as a call's does. A
   frame moves only while its state is 0, when `create_task` copies it into the heap handle that `loop.h` runs, or
   a recursive call boxes it; after its first poll nothing holds it by value, because the checker lets a coroutine
   be only the operand of `await` or an argument of `create_task`, `gather` or `wait_for`, never a variable, a field
   or a result. The borrows a frame holds are loans of the future's local, so a list it reads cannot change until
   the `await` ends, and a task takes only owned or copied parameters, so no two tasks reach one value.
   `runtime/coroutines.h` holds the handle that owns a task and its frame, and the futures of `sleep`, a task and
   `gather` over `loop.h`. `callables.py` writes
   each function value as a struct that starts with the call and holds the variables its function reads, passed as
   a pointer to that first member, as Rust passes `&dyn Fn`. `c_types.py` writes a struct and helper functions per class, list, tuple and optional type,
   `dicts.py` writes each dict type's entries in insertion order with an open-addressing index over them; a
   deleted key leaves a marked hole in the entries and a deleted slot in the index, and the entries are compacted
   when holes outnumber keys or the index grows, as CPython's `dictobject.c` leaves `DKIX_DUMMY`, so `pop` takes
   constant time,
   `sets.py` writes each set type's table as CPython's `setobject.c` lays it out: the same int hash, linear probes
   of ten slots, perturbed jumps, deleted slots reused, and growth at three fifths full, so a set of ints prints in
   CPython's order, and `unicode.py` writes the Unicode tables read from the running CPython. `headers.py` lists
   the hand-written C of the `runtime/` folder in the order it is emitted, one header per concern as CPython
   keeps one file per object type: output and panics, exceptions, memory, `str`, hashing, indexing, `str`
   methods, arithmetic, builtins, substring search, float formatting, `bytes` and files, then `extension.h` for extension modules
   and `unicode.h` for the Unicode tables. `tasks.h`, `pool.h` and `loop.h`, the single-threaded event loop, and
   `coroutines.h`, the coroutines that run on it, are emitted only for a program with an `async def`: tasks, a first-in first-out ready queue, timers in a binary heap, `kqueue` or `epoll`
   readiness, SIGINT and SIGTERM through a self-pipe and a small thread pool for blocking calls, as asyncio's
   `_run_once` orders them. `list.h` and `set.h` hold the per-type list and set functions as C
   templates, as Cython keeps its utility code in `Cython/Utility/`: each `//// name` section is filled in for one
   element type, so the C reads as C and only the parts that differ by type stay in Python.
6. `extension.py` turns the same C into an extension module for `build --module`, as mypyc and PyO3 do: one
   wrapper per top-level function and method binds positional and keyword arguments with CPython's messages, copies
   or lends each argument into a typethon value and the result back into a Python object, each class becomes a type
   whose objects hold its value, and `extension.h` holds those conversions. `print` inside the module calls
   `sys.stdout.write` for each argument, separator and end as CPython's `print` does, at the `print`, so its output
   keeps its order with the caller's. A write that raises stops the call there with that exception; `except` inside
   the module does not catch it, as the module knows only the exceptions it names. The module holds the GIL, as it
   does not declare free-threading support, and a panic is taken out of the runtime before any Python code runs, so
   a call made from `sys.stdout.write` or from another thread never sees another call's panic.
7. `stub.py` writes `NAME.pyi` next to the module, as mypy's `stubgen` does: each public function and class with
   the types Python passes, without `inout` and `own`, so a type checker such as mypy, pyright or ty checks the caller.
8. A module with a FastAPI `app` becomes a server. `web.py` takes the app, its routers and decorators out of the module,
   and the other `web_*` stages write ordinary typethon functions in their place before the module is validated: one
   per route, a copy of its handler, and the classes of `web_prelude.py`. So the checker, the borrow checker and the drops
   treat a handler as any other `async def`. `web_c.py` gives each `$web_...` call its C, `runtime/web.h` holds the state of
   one request and `runtime/form.h` reads forms, and `http.h` runs each request's coroutine inside its connection's task. A `return StreamingResponse(...)` in a route function is not collected: `web_stream.py` writes it into the handler as `await` of the head, of each chunk and of the end, so the connection sends each chunk as the generator makes it, and `stream.h` reads the socket meanwhile, so a client that leaves cancels the coroutine at its next `await` as Starlette's task group does. A `StreamingResponse` anywhere else, or in a program with middleware, is still collected before it is sent.
9. `backend.py` is a PEP 517 build backend, as maturin is for PyO3: it compiles the files `[tool.typethon] modules`
   lists and packs them with the rest of their package into a wheel, or the sources into an sdist.
