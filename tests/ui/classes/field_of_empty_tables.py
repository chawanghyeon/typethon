class Graph:
    def __init__(self, n, names):
        self.adj = [[] for _ in range(n)]
        self.rev = [set() for _ in range(n)]
        self.groups = {"odd": [], "even": []}
        self.grid = [[[] for _ in range(2)] for _ in range(n)]
        self.costs = {name: {} for name in names}
        self.pair = [[], []]

    def link(self, a, b, cost=1.5):
        self.adj[a].append((b, cost))
        self.rev[b].add(a)
        self.groups["odd" if a % 2 else "even"].append(b)
        self.grid[a][b % 2].append(str(b))
        self.pair[0].append(a)
        self.pair[1].extend([b, b])

    def price(self, name, day, cost):
        self.costs[name][day] = cost


def main():
    g = Graph(3, ["x", "y"])
    g.link(0, 1)
    g.link(1, 2, 2.0)
    g.price("x", 3, 1.25)
    g.price("y", 4, 2.5)
    print(g.adj, g.rev, g.groups, g.grid, g.costs, g.pair)


if __name__ == "__main__":
    main()
