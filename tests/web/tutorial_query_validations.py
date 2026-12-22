from typing import Annotated, Optional, Union

from fastapi import FastAPI, Query

app = FastAPI()


@app.get("/max/")
async def read_max(q: Annotated[str | None, Query(max_length=50)] = None):
    results = {"items": [{"item_id": "Foo"}, {"item_id": "Bar"}]}
    if q:
        return {"items": results["items"], "q": q}
    return results


@app.get("/min-max-pattern/")
async def read_min_max_pattern(
    q: Annotated[str | None, Query(min_length=3, max_length=50, pattern="^fixedquery$")] = None,
):
    if q:
        return {"q": q}
    return {"q": "none"}


@app.get("/default/")
async def read_default(q: Annotated[str, Query(min_length=3)] = "fixedquery"):
    return {"q": q}


@app.get("/required/")
async def read_required(q: Annotated[str, Query(min_length=3)]):
    return {"q": q}


@app.get("/multiple/")
async def read_multiple(q: Annotated[list[str] | None, Query()] = None):
    query_items = {"q": q}
    return query_items


@app.get("/multiple-default/")
async def read_multiple_default(q: Annotated[list[str], Query()] = ["foo", "bar"]):
    return {"q": q}


@app.get("/title-description/")
async def read_title_description(
    q: Annotated[
        str | None,
        Query(
            title="Query string",
            description="Query string for the items to search in the database that have a good match",
            min_length=3,
        ),
    ] = None,
):
    return {"q": q}


@app.get("/alias/")
async def read_alias(q: Annotated[str | None, Query(alias="item-query")] = None):
    return {"q": q}


@app.get("/deprecated/")
async def read_deprecated(
    q: Annotated[
        str | None,
        Query(
            alias="item-query",
            title="Query string",
            description="Query string for the items to search in the database that have a good match",
            min_length=3,
            max_length=50,
            pattern="^fixedquery$",
            deprecated=True,
        ),
    ] = None,
):
    return {"q": q}


@app.get("/hidden/")
async def read_hidden(hidden_query: Annotated[str | None, Query(include_in_schema=False)] = None):
    if hidden_query:
        return {"hidden_query": hidden_query}
    return {"hidden_query": "Not found"}


@app.get("/old-max/")
async def read_old_max(q: Union[str, None] = Query(default=None, max_length=50)):
    return {"q": q}


@app.get("/old-optional/")
async def read_old_optional(q: Optional[str] = Query(default=None, min_length=3, max_length=50)):
    return {"q": q}


@app.get("/old-positional/")
async def read_old_positional(q: str | None = Query(None, min_length=3)):
    return {"q": q}


@app.get("/old-default/")
async def read_old_default(q: str = Query(default="rick", min_length=3)):
    return {"q": q}


@app.get("/old-required/")
async def read_old_required(q: str = Query(min_length=3)):
    return {"q": q}


@app.get("/old-required-ellipsis/")
async def read_old_required_ellipsis(q: str = Query(default=..., min_length=3)):
    return {"q": q}


@app.get("/old-multiple/")
async def read_old_multiple(q: Union[list[str], None] = Query(default=None)):
    return {"q": q}


@app.get("/old-multiple-default/")
async def read_old_multiple_default(q: list[str] = Query(default=["foo", "bar"])):
    return {"q": q}


@app.get("/old-alias/")
async def read_old_alias(q: Union[str, None] = Query(default=None, alias="item-query")):
    return {"q": q}


@app.get("/old-metadata/")
async def read_old_metadata(
    q: Union[str, None] = Query(
        default=None,
        title="Query string",
        description="Query string for the items to search in the database that have a good match",
        min_length=3,
        deprecated=True,
    ),
):
    return {"q": q}


@app.get("/old-hidden/")
async def read_old_hidden(hidden_query: Union[str, None] = Query(default=None, include_in_schema=False)):
    return {"hidden_query": hidden_query}
