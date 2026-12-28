from pydantic import BaseModel, Field


class Request(BaseModel):
    user_agent: str = Field("curl", alias="user-agent")
    path: str = "/"


def main() -> None:
    r = Request(user_agent="curl", path="/a")
    print(r.user_agent, r.path)


if __name__ == "__main__":
    main()
