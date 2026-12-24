use regex::Regex;
use std::collections::HashMap;

fn make_log(n: i64, mut seed: i64) -> String {
    let methods = ["GET", "POST", "PUT", "HEAD", "GET"];
    let pages = ["items", "orders", "carts"];
    let statuses = [200, 201, 302, 404, 500, 200, 200];
    let mut lines: Vec<String> = Vec::new();
    for i in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        let method = methods[(seed % methods.len() as i64) as usize];
        let page = pages[(seed / 5 % pages.len() as i64) as usize];
        let status = statuses[(seed / 15 % statuses.len() as i64) as usize];
        let (minute, user, size) = (seed % 60, seed % 997, seed % 5003);
        lines.push(format!(
            "{:02}:{:02} user{} {} /{}/{} {} {}",
            i % 24, minute, user, method, page, i, status, size
        ));
    }
    lines.join("\n")
}

fn count_users(text: &str) -> HashMap<String, i64> {
    let user = Regex::new(r"user\d+").unwrap();
    let mut counts: HashMap<String, i64> = HashMap::new();
    for m in user.find_iter(text) {
        *counts.entry(m.as_str().to_string()).or_insert(0) += 1;
    }
    counts
}

fn sent_by_page(text: &str) -> HashMap<String, i64> {
    let request = Regex::new(r"(GET|POST|PUT) /(\w+)/(\d+) (\d{3}) (\d+)").unwrap();
    let mut sent: HashMap<String, i64> = HashMap::new();
    for m in request.captures_iter(text) {
        if &m[4] == "200" {
            let page = format!("{} {}", &m[1], &m[2]);
            *sent.entry(page).or_insert(0) += m[5].parse::<i64>().unwrap();
        }
    }
    sent
}

fn main() {
    let n_lines = 8000;
    let text = make_log(n_lines, 42);
    let counts = count_users(&text);
    println!("{} {} {}", text.len(), counts.len(), counts.values().max().unwrap());
    let sent = sent_by_page(&text);
    let mut pages: Vec<&String> = sent.keys().collect();
    pages.sort();
    for page in pages {
        println!("{} {}", page, sent[page]);
    }
}
