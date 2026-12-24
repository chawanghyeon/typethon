use std::collections::HashMap;

fn make_source(n: i64, mut seed: i64) -> String {
    let names = ["alpha", "beta", "gamma", "delta", "x", "y"];
    let ops = ["+", "-", "*", "//", "%", "=="];
    let mut lines: Vec<String> = Vec::new();
    for _ in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        let name = names[(seed % names.len() as i64) as usize];
        let op = ops[(seed / 7 % ops.len() as i64) as usize];
        lines.push(format!("{}{} {} ({} + {})", name, seed % 13, op, seed % 1000, name));
    }
    lines.join("\n")
}

fn scan(src: &str) -> HashMap<String, usize> {
    let mut counts: HashMap<String, usize> = HashMap::new();
    for k in ["name", "number", "op", "paren"] {
        counts.insert(k.to_string(), 0);
    }
    let chars: Vec<char> = src.chars().collect();
    let mut longest = String::new();
    let n = chars.len();
    let mut i = 0;
    while i < n {
        let c = chars[i];
        let mut j = i + 1;
        if c.is_alphabetic() {
            while j < n && chars[j].is_alphanumeric() {
                j += 1;
            }
            *counts.get_mut("name").unwrap() += 1;
            if j - i > longest.chars().count() {
                longest = chars[i..j].iter().collect();
            }
        } else if c.is_ascii_digit() {
            while j < n && chars[j].is_ascii_digit() {
                j += 1;
            }
            *counts.get_mut("number").unwrap() += 1;
        } else if c == '(' || c == ')' {
            *counts.get_mut("paren").unwrap() += 1;
        } else if !c.is_whitespace() {
            while j < n && (chars[j] == '/' || chars[j] == '=') {
                j += 1;
            }
            *counts.get_mut("op").unwrap() += 1;
        }
        i = j;
    }
    let size = longest.chars().count();
    counts.insert(longest, size);
    counts
}

fn main() {
    let n_lines = 2000;
    let counts = scan(&make_source(n_lines, 7));
    let mut keys: Vec<&String> = counts.keys().collect();
    keys.sort();
    for k in keys {
        println!("{} {}", k, counts[k]);
    }
}
