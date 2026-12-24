use std::collections::HashSet;

fn make_ids(n: i64, limit: i64, mut seed: i64) -> HashSet<i64> {
    let mut ids = HashSet::new();
    for _ in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        ids.insert(seed % limit);
    }
    ids
}

fn main() {
    let n_ids = 50000;
    let limit = n_ids * 2;
    let readers = make_ids(n_ids, limit, 42);
    let writers = make_ids(n_ids, limit, 7);
    let both = &readers & &writers;
    let either = &readers | &writers;
    let readers_only = &readers - &writers;
    println!("{} {}", readers.len(), writers.len());
    println!("{} {}", both.len(), both.iter().sum::<i64>());
    println!("{} {}", either.len(), either.iter().sum::<i64>());
    println!("{} {}", readers_only.len(), readers_only.iter().sum::<i64>());
    let mut quiet = 0;
    let mut writers_only = 0;
    for i in 0..limit {
        if !either.contains(&i) {
            quiet += 1;
        } else if writers.contains(&i) && !readers.contains(&i) {
            writers_only += 1;
        }
    }
    println!("{} {}", quiet, writers_only);
}
