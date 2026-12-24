use std::collections::HashMap;

fn make_keys(n: i64, mut seed: i64) -> Vec<String> {
    let mut keys = Vec::new();
    for _ in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        keys.push(format!("user{}", seed));
    }
    keys
}

fn main() {
    let n_keys = 30000;
    let keys = make_keys(n_keys, 42);
    let mut visits: HashMap<String, i64> = HashMap::new();
    for (i, key) in keys.iter().enumerate() {
        visits.insert(key.clone(), i as i64);
    }
    println!("{}", visits.len());
    let mut total = 0;
    for (i, key) in keys.iter().enumerate() {
        total += visits[key] * (i % 3) as i64;
    }
    println!("{}", total);
    for key in keys.iter().step_by(2) {
        visits.remove(key);
    }
    println!("{} {}", visits.len(), visits.values().sum::<i64>());
    let mut left = 0;
    let mut present = 0;
    for key in &keys {
        left += visits.get(key).copied().unwrap_or(-1);
        if visits.contains_key(key) {
            present += 1;
        }
    }
    println!("{} {}", left, present);
}
