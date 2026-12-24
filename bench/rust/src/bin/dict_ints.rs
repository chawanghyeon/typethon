use std::collections::HashMap;

fn make_values(n: i64, mut seed: i64) -> Vec<i64> {
    let mut values = Vec::new();
    for _ in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        values.push(seed % 100003);
    }
    values
}

fn count(values: &[i64]) -> HashMap<i64, i64> {
    let mut counts: HashMap<i64, i64> = HashMap::new();
    for value in values {
        *counts.entry(*value).or_insert(0) += 1;
    }
    counts
}

fn group(values: &[i64]) -> HashMap<i64, Vec<i64>> {
    let mut groups: HashMap<i64, Vec<i64>> = HashMap::new();
    for value in values {
        groups.entry(value % 5003).or_default().push(*value);
    }
    groups
}

fn main() {
    let n_values = 50000;
    let values = make_values(n_values, 42);
    let counts = count(&values);
    let mut repeated = 0;
    for value in &values {
        if counts[value] > 1 {
            repeated += 1;
        }
    }
    println!("{} {}", counts.len(), repeated);
    let groups = group(&values);
    let mut keys: Vec<i64> = groups.keys().copied().collect();
    keys.sort();
    let mut largest: usize = 0;
    let mut check: i64 = 0;
    for key in &keys {
        let members = &groups[key];
        largest = largest.max(members.len());
        check = (check * 31 + members.len() as i64 + members.iter().sum::<i64>()) % 1000000007;
    }
    println!("{} {} {}", groups.len(), largest, check);
}
