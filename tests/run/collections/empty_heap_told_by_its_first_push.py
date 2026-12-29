import heapq


def main() -> None:
    heap = []
    heapq.heappush(heap, (2, "b"))
    heapq.heappush(heap, (1, "a"))
    print(heapq.heappop(heap))


if __name__ == "__main__":
    main()
