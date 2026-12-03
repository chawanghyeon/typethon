use std::collections::HashMap;

fn make_text(n: i64, mut seed: i64) -> String {
    let vocab: Vec<&str> = "the quick brown fox jumps over lazy dog and cat with hat in a box".split_whitespace().collect();
    let mut words: Vec<String> = Vec::new();
    for _ in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        let w = vocab[(seed % vocab.len() as i64) as usize];
        words.push(format!("{}{}", w, seed % 97));
    }
    words.join(" ")
}

fn count(text: &str) -> HashMap<String, i64> {
    let mut counts: HashMap<String, i64> = HashMap::new();
    for w in text.split_whitespace() {
        *counts.entry(w.to_string()).or_insert(0) += 1;
    }
    counts
}

fn main() {
    let n: i64 = std::env::args().nth(1).unwrap().parse().unwrap();
    let counts = count(&make_text(n, 42));
    let mut total = 0;
    let mut best = String::new();
    let mut best_n = 0;
    for (k, v) in &counts {
        total += v;
        if *v > best_n || (*v == best_n && *k < best) {
            best_n = *v;
            best = k.clone();
        }
    }
    println!("{} {} {} {}", counts.len(), total, best, best_n);
}
