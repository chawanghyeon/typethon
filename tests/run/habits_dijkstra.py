from __future__ import annotations


def shortest(graph: dict[int, list[tuple[int, int]]], start: int, n: int) -> tuple[list[int], list[int]]:
    inf = 1 << 60
    dist = [inf] * n
    prev = [-1] * n
    done = [False] * n
    dist[start] = 0
    for _ in range(n):
        best = -1
        for v in range(n):
            if not done[v] and (best == -1 or dist[v] < dist[best]):
                best = v
        if best == -1 or dist[best] == inf:
            break
        done[best] = True
        if best not in graph:
            continue
        for nxt, w in graph[best]:
            if dist[best] + w < dist[nxt]:
                dist[nxt] = dist[best] + w
                prev[nxt] = best
    return dist, prev


def path(prev: list[int], end: int) -> list[int]:
    out: list[int] = []
    node = end
    while node != -1:
        out.append(node)
        node = prev[node]
    out.reverse()
    return out


def main() -> None:
    graph: dict[int, list[tuple[int, int]]] = {}
    edges = [(0, 1, 4), (0, 2, 1), (2, 1, 2), (1, 3, 1), (2, 3, 5)]
    for a, b, w in edges:
        if a not in graph:
            graph[a] = []
        graph[a].append((b, w))
    dist, prev = shortest(graph, 0, 4)
    print(dist)
    print(path(prev, 3))


if __name__ == "__main__":
    main()
