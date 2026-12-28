from typing import Annotated

import strawberry
from fastapi import Depends, FastAPI
from strawberry.fastapi import BaseContext, GraphQLRouter


def make_context() -> dict[str, str]:
    return {}


Context = Annotated[BaseContext, Depends(make_context)]
schema = strawberry.Schema(query=str)
graphql_app = GraphQLRouter(schema)

app = FastAPI()
app.include_router(graphql_app, prefix="/graphql")


@app.get("/")
async def root(context: Context) -> dict[str, str]:
    return {}
