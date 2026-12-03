fn fill(xs: &mut Vec<i64>, mut seed: i64) -> i64 {
    for i in 0..xs.len() {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        xs[i] = seed;
    }
    seed
}

fn quicksort(xs: &mut Vec<i64>, lo: i64, hi: i64) {
    if lo >= hi {
        return;
    }
    let pivot = xs[((lo + hi) / 2) as usize];
    let mut i = lo;
    let mut j = hi;
    while i <= j {
        while xs[i as usize] < pivot {
            i += 1;
        }
        while xs[j as usize] > pivot {
            j -= 1;
        }
        if i <= j {
            xs.swap(i as usize, j as usize);
            i += 1;
            j -= 1;
        }
    }
    quicksort(xs, lo, j);
    quicksort(xs, i, hi);
}

fn main() {
    let rounds: usize = std::env::args().nth(1).map(|s| s.parse().unwrap()).unwrap_or(1);
    let n: i64 = 200000;
    let mut xs = vec![0i64; n as usize];
    let mut seed = 42;
    let mut check = 0;
    for _ in 0..rounds {
        seed = fill(&mut xs, seed);
        quicksort(&mut xs, 0, n - 1);
        check = (check + xs[0] + xs[(n / 2) as usize] + xs[(n - 1) as usize]) % 1000000007;
    }
    println!("{}", check);
}
