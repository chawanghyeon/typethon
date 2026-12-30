# FastAPI and pydantic

A file with `app = FastAPI(...)` at module level is a server. It needs no `main` and no guard. `/docs`, `/redoc` and
`/openapi.json` are served.

```text
typethon check --format json app/main.py
typethon serve app/main.py --port 8000 --reload
typethon build app/main.py -o server && ./server --host 0.0.0.0 --port 8000
```

`serve` listens on `127.0.0.1:8000`. The exit code is 3 when start-up raises or the port is taken. Compare with
`uvicorn app.main:app`.

## An app

```python
from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field

app = FastAPI()


class ItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=20)
    price: float = Field(ge=0)
    tags: list[str] = []


class ItemPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=20)
    price: float | None = Field(default=None, ge=0)


class Item(BaseModel):
    id: int
    name: str
    price: float
    tags: list[str] = []


db: dict[int, Item] = {}
counter: list[int] = [0]


@app.post("/items/", status_code=status.HTTP_201_CREATED)
async def create_item(item: ItemIn) -> Item:
    global counter, db
    counter[0] += 1
    created = Item(id=counter[0], name=item.name, price=item.price, tags=item.tags)
    key = created.id
    db[key] = created
    created = db[key]
    return created


@app.get("/items/")
async def list_items(limit: int = 10, tag: str | None = None) -> list[Item]:
    found = [item for item in db.values() if tag is None or tag in item.tags]
    return found[:limit]


@app.get("/items/{item_id}")
async def read_item(item_id: int) -> Item:
    if item_id not in db:
        raise HTTPException(status_code=404, detail=f"Item {item_id} not found")
    return db[item_id]


@app.patch("/items/{item_id}")
async def patch_item(item_id: int, patch: ItemPatch) -> Item:
    global db
    if item_id not in db:
        raise HTTPException(status_code=404, detail=f"Item {item_id} not found")
    changes = patch.model_dump(exclude_unset=True)
    stored = db[item_id].model_copy(update=changes)
    db[item_id] = stored
    return db[item_id]
```

- A route may return a stored object, a list of stored objects, or its own parameter without `borrow` and without a copy.
- A route that changes an object a dependency gives writes the contract around the alias: `repo: inout[RepoDep]`. Every
  other function follows [ownership.md](ownership.md).
- A route may leave out its result type. A route parameter without a type is a `str`, or has the type of its literal
  default.
- An item of a module value is not held across an `await`. `await` first, or read what you need into a local.
- All handlers run in one thread, `def` handlers too. A blocking call holds up every request: use `httpx.AsyncClient` and
  `asyncio.sleep`.

## Dependencies and SQLite

A dependency that yields is annotated `-> Iterator[T]` and yields once.

```python
import sqlite3
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException

app = FastAPI()


def get_db() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    try:
        conn.execute("CREATE TABLE items (name TEXT NOT NULL UNIQUE, price REAL)")
        conn.execute("INSERT INTO items VALUES (?, ?)", ("pen", 1.5))
        yield conn
    finally:
        conn.close()


Db = Annotated[sqlite3.Connection, Depends(get_db)]


@app.get("/price/{name}")
def price_of(name: str, db: Db) -> dict[str, float]:
    row: tuple[float] | None = db.execute("SELECT price FROM items WHERE name = ?", (name,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="no such item")
    return {"price": row[0]}
```

## State

`app.state.NAME` and `request.state.NAME` are fields, typed where they are first set.

```python
from fastapi import FastAPI, Request

app = FastAPI()
app.state.hits: int = 0
app.state.tags: list[str] = ["a"]


@app.post("/tags/{tag}")
async def add_tag(tag: str, request: Request) -> list[str]:
    request.app.state.hits += 1
    request.app.state.tags.append(tag)
    return request.app.state.tags
```

## An app made in a function

The function is called once, at the top level or as `uvicorn.run(create_app(...))` in the guard. It gives each local one
value, ends with `return app`, and takes an object that its routes read as `own[...]`. The lines that add routes, routers,
mounts and middleware stand in no `if`, loop or `try`.

```python
from typing import Self

from fastapi import FastAPI
from typethon import inout, own


class Store:
    def __init__(self) -> None:
        self.counts: dict[str, int] = {}

    def add(self: inout[Self], name: str) -> int:
        self.counts[name] = self.counts.get(name, 0) + 1
        return self.counts[name]


def create_app(store: own[Store], title: str = "Shop") -> FastAPI:
    app = FastAPI(title=title)

    @app.post("/count/{name}")
    def count(name: str) -> int:
        return store.add(name)

    return app


app = create_app(Store())
```

## Limits

- Paths, prefixes and the options of `FastAPI(...)`, routers and `Field(...)` are literals or module constants. The texts
  and urls of `FastAPI(...)` and the options of a middleware may also come from a `BaseSettings` object.
- A body without a model is read as `data: Any = await request.json()`, or as the type of the variable.
- Middleware is `@app.middleware("http")` or a `BaseHTTPMiddleware` class with `dispatch`, and the class keeps nothing in
  `self`. There is no plain ASGI middleware.
- `@app.get("/pages/{name}", response_model=Page)` may return `Page | RedirectResponse`, also `Page | Response`: a response is
  sent as it is. Without a model such a route needs `response_model=None`, as in FastAPI.
- `response_model_include` and `response_model_exclude` are a literal or a module constant of the same form. The answer of a
  route that gives a list is picked by `{"__all__": {"id", "name"}}`.
- `request.query_params` is a dict with the last value of each name. `request.query_params.multi_items()` and
  `request.query_params.getlist("tag")` give them all, written in one expression.
- A `StreamingResponse` is sent piece by piece when the route itself returns it.
- `BackgroundTasks` is a route parameter. `background=` is written where the response is returned.
- `uvicorn.run(app, ...)` stands in the guard or in a function the program calls. It takes `host`, `port`,
  `log_level` and `access_log` and no other option. `host` and `port` may be worked out when the server starts, as
  `port=int(os.getenv("PORT", "8000"))`; the others are literals.
  `reload=False` and `workers=1` change nothing and may stay. The app is the variable, never a text such as `"main:app"`,
  which `check --fix --unsafe-fixes` replaces by the app and its import.
  With nothing beside that call, the built server takes `--host` and `--port` itself. A guard that does more, as
  `args = parser.parse_args()` before `uvicorn.run(app, host=args.host, port=args.port)`, runs as written: the program
  takes its own arguments, all four options may be expressions, and `typethon serve` does not take it. Put state on the app
  in the `lifespan` there, not at the top level.
- Functions that use `TestClient` or `pytest` are left out of the server. Run them with CPython.
- One process serves HTTP/1.1. Put a proxy in front for TLS.
- Not supported: `Jinja2Templates`, `run_in_threadpool`, `route_class`, `app.openapi`, `app.routes`, subclasses of `Request`,
  `OAuth2` (use `OAuth2PasswordBearer`), `anyio` except `sleep`.
- A subclass of `Response` is only a `response_class` whose `render` returns `orjson.dumps(...)`, or a `StreamingResponse`
  that sets `media_type`.

## Several files

Use a package: `app/main.py`, `app/models.py`, `app/routers/items.py`. `main.py` writes `from .routers import items` and
`app.include_router(items.router)`. Give only `main.py` to the compiler. A name is imported from the file that defines it,
an import cycle that CPython refuses is refused, and two models of one name in two files are rejected.

## pydantic

- Version 2 only. A model takes keyword arguments: `Item(id=1, name="pen")`.
- `model_dump()` needs `mode="json"` when a field is a set, tuple, `bytes`, date, `Decimal`, `UUID` or enum, unless a `field_serializer`
  turns it into another type.
- `include=` and `exclude=` are literals: names, indexes of a list, or a dict of them, as
  `exclude={"boats": {0: {"name"}, "__all__": {"log"}}}`. `json.dumps` does not take a model: use `model_dump_json()`.
- A field of a frozen model is not assigned. Build a copy with `model_copy(update={...})`.
- A URL field takes `HttpUrl("https://example.com")`, a `SecretStr` field `SecretStr("...")`,
  whose length `Field(min_length=8)` checks.
- `list[PositiveInt]` and `dict[str, Annotated[float, Field(gt=0)]]` check each item. An item with a limit is an `int`,
  a `float` or a `str`.
- `Field(gt=timedelta(0))`, `Field(ge=date(2025, 1, 1))` and `Field(multiple_of=Decimal("0.25"))` limit a field of that type; test
  a `datetime` or a `time` in a `field_validator`.
- `AwareDatetime` and `NaiveDatetime` work as the type of a whole field, not of the items of a list.
- A `field_validator` and a `model_validator` run `before` or `after`; a `before` one that takes `Any` gets the raw JSON
  value, so test it with `isinstance` and return `Any` or the type it makes. There is no `strict`, no `use_enum_values`
  and no `validate_assignment` together with a `model_validator`.
- Code for pydantic 1 that pydantic 2 still runs compiles: `@validator`, `@root_validator(pre=True)`, `class Config:`,
  `.dict()`, `.json()`, `.copy()`, `parse_obj`, `parse_raw`. Type the value of a `pre=True` validator as `Any`. In new code
  write `field_validator`, `model_validator`, `model_config` and the `model_` methods.
- A field with a default must not have the name of its type: before the class write `EntryDate = date`, then
  `date: EntryDate | None = None`.
- A `TypeAdapter` is made once at module level: `NUMBERS = TypeAdapter(list[int])`.
- Settings come from `pydantic_settings`. A nested model is given as JSON in one variable, and as a dict in a call:
  `Settings(db={"token": "abc"})`.
- `pydantic.v1` is refused; `typethon check --fix --unsafe-fixes` writes the import from `pydantic`, and ` = None` after a
  `T | None` field without a default, which pydantic 1 does not require.
- Not supported: `Json`, `FilePath`, `Color`, `InstanceOf`, `SkipValidation`, `WrapValidator`. Write the plain
  type and check it in a `field_validator`.
