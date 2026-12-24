from collections import deque
from heapq import heappop, heappush

UNREACHED = 1 << 60


def make_graph(n: int, degree: int, seed: int) -> list[list[tuple[int, int]]]:
    graph: list[list[tuple[int, int]]] = []
    for node in range(n):
        edges = [((node + 1) % n, 100)]
        for _ in range(degree):
            seed = (seed * 1103515245 + 12345) % 2147483648
            target = seed // 8 % n
            seed = (seed * 1103515245 + 12345) % 2147483648
            edges.append((target, seed // 64 % 100 + 1))
        graph.append(edges)
    return graph


def shortest_paths(graph: list[list[tuple[int, int]]], start: int) -> list[int]:
    distances = [UNREACHED] * len(graph)
    distances[start] = 0
    heap = [(0, start)]
    while heap:
        distance, node = heappop(heap)
        if distance > distances[node]:
            continue
        for target, weight in graph[node]:
            candidate = distance + weight
            if candidate < distances[target]:
                distances[target] = candidate
                heappush(heap, (candidate, target))
    return distances


def count_hops(graph: list[list[tuple[int, int]]], start: int) -> list[int]:
    hops = [-1] * len(graph)
    hops[start] = 0
    queue: deque[int] = deque([start])
    while queue:
        node = queue.popleft()
        for target, _ in graph[node]:
            if hops[target] == -1:
                hops[target] = hops[node] + 1
                queue.append(target)
    return hops


def main() -> None:
    n_nodes = 5000
    graph = make_graph(n_nodes, 4, 9)
    distances = shortest_paths(graph, 0)
    hops = count_hops(graph, 0)
    print(sum(distances), max(distances))
    print(sum(hops), max(hops))


if __name__ == "__main__":
    main()
