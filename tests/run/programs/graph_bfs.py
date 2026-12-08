from __future__ import annotations

from dataclasses import dataclass

from typethon import inout


@dataclass
class Graph:
    edges: list[list[int]]


def add_edge(g: inout[Graph], a: int, b: int) -> None:
    g.edges[a].append(b)
    g.edges[b].append(a)


def bfs(g: Graph, start: int) -> list[int]:
    dist: list[int] = []
    for _ in range(0, len(g.edges)):
        dist.append(-1)
    queue: list[int] = [start]
    dist[start] = 0
    head = 0
    while head < len(queue):
        node = queue[head]
        head += 1
        for nxt in g.edges[node]:
            if dist[nxt] == -1:
                dist[nxt] = dist[node] + 1
                queue.append(nxt)
    return dist


def main() -> None:
    rows: list[list[int]] = []
    for _ in range(0, 6):
        row: list[int] = []
        rows.append(row)
    g = Graph(rows)
    add_edge(g, 0, 1)
    add_edge(g, 1, 2)
    add_edge(g, 2, 3)
    add_edge(g, 0, 4)
    print(bfs(g, 0))


if __name__ == "__main__":
    main()
