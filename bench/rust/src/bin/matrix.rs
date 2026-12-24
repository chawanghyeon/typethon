type Matrix = Vec<Vec<f64>>;

fn make_matrix(size: usize, mut seed: i64) -> Matrix {
    let mut matrix = Vec::new();
    for _ in 0..size {
        let mut row = Vec::new();
        for _ in 0..size {
            seed = (seed * 1103515245 + 12345) % 2147483648;
            row.push((seed / 65536 % 1000 + 1) as f64 / 1000.0);
        }
        matrix.push(row);
    }
    matrix
}

fn normalized(matrix: &[Vec<f64>]) -> Matrix {
    let mut rows: Matrix = Vec::new();
    for row in matrix {
        let mut total: f64 = 0.0;
        for x in row {
            total += x;
        }
        rows.push(row.iter().map(|x| x / total).collect());
    }
    rows
}

fn transpose(matrix: &[Vec<f64>]) -> Matrix {
    (0..matrix[0].len()).map(|i| matrix.iter().map(|row| row[i]).collect()).collect()
}

fn multiply(a: &[Vec<f64>], b: &[Vec<f64>]) -> Matrix {
    let columns = transpose(b);
    let mut product = Vec::new();
    for row in a {
        let mut cells = Vec::new();
        for column in &columns {
            let mut total: f64 = 0.0;
            for (x, y) in row.iter().zip(column) {
                total += x * y;
            }
            cells.push(total);
        }
        product.push(cells);
    }
    product
}

fn main() {
    let n_rounds = 10;
    let size = 40;
    let mut state = make_matrix(size, 42);
    let step = normalized(&make_matrix(size, 7));
    let mut trace = 0.0;
    for _ in 0..n_rounds {
        state = transpose(&multiply(&state, &step));
        for i in 0..size {
            trace += state[i][i];
        }
    }
    println!("{:.6} {:.6} {:.6}", trace, state[0][size - 1], state[size - 1][0]);
}
