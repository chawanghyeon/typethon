from dataclasses import dataclass, field

from typethon import borrow, inout


@dataclass
class Upstream:
    address: str
    drained: bool = False
    weights: list[int] = field(default_factory=list)


@dataclass
class Route:
    upstreams: list[Upstream]
    named: dict[str, Upstream]


@dataclass
class Proxy:
    routes: list[Route]


def drain(proxy: inout[Proxy], address: str) -> bool:
    found = False
    for route in proxy.routes:
        for upstream in route.upstreams:
            if upstream.address == address:
                upstream.drained = True
                found = True
    return found


def number(routes: inout[list[Route]]) -> None:
    for i, route in enumerate(routes):
        for j, upstream in enumerate(route.upstreams):
            upstream.weights.append(i * 10 + j)
        for upstream in route.named.values():
            for k in range(len(upstream.weights)):
                upstream.weights[k] += 1


def first(route: Route) -> borrow[Upstream]:
    return route.upstreams[0]


def rename_first(proxy: inout[Proxy]) -> None:
    for route in proxy.routes:
        head = route.upstreams[0]
        head.address = head.address.upper()
        first(route).drained = False
        lent = first(route)
        lent.weights.append(99)


def total(proxy: Proxy) -> int:
    return sum(w for route in proxy.routes for upstream in route.upstreams for w in upstream.weights)


def main() -> None:
    proxy = Proxy(
        [
            Route([Upstream("a"), Upstream("b")], {"x": Upstream("x", weights=[1, 2])}),
            Route([Upstream("b")], {}),
        ]
    )
    print(drain(proxy, "b"), drain(proxy, "c"))
    number(proxy.routes)
    rename_first(proxy)
    print(total(proxy))
    print(proxy)


if __name__ == "__main__":
    main()
