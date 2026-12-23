from typethon.codegen.headers import NET, NET_ASYNC, header

PREFIX = "tt_net_"


def net_definitions(functions: list[str], asynchronous: bool) -> list[str]:
    if not any(PREFIX in text for text in functions):
        return []
    return [*map(header, NET), *([header(NET_ASYNC)] if asynchronous else [])]
