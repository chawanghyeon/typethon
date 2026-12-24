def make_matrix(size: int, seed: int) -> list[list[float]]:
    matrix: list[list[float]] = []
    for _ in range(size):
        row: list[float] = []
        for _ in range(size):
            seed = (seed * 1103515245 + 12345) % 2147483648
            row.append((seed // 65536 % 1000 + 1) / 1000)
        matrix.append(row)
    return matrix


def normalized(matrix: list[list[float]]) -> list[list[float]]:
    rows: list[list[float]] = []
    for row in matrix:
        total = 0.0
        for x in row:
            total += x
        rows.append([x / total for x in row])
    return rows


def transpose(matrix: list[list[float]]) -> list[list[float]]:
    return [[row[i] for row in matrix] for i in range(len(matrix[0]))]


def multiply(a: list[list[float]], b: list[list[float]]) -> list[list[float]]:
    columns = transpose(b)
    product: list[list[float]] = []
    for row in a:
        cells: list[float] = []
        for column in columns:
            total = 0.0
            for x, y in zip(row, column, strict=True):
                total += x * y
            cells.append(total)
        product.append(cells)
    return product


def main() -> None:
    n_rounds = 10
    size = 40
    state = make_matrix(size, 42)
    step = normalized(make_matrix(size, 7))
    trace = 0.0
    for _ in range(n_rounds):
        state = transpose(multiply(state, step))
        for i in range(size):
            trace += state[i][i]
    print(f"{trace:.6f} {state[0][size - 1]:.6f} {state[size - 1][0]:.6f}")


if __name__ == "__main__":
    main()
