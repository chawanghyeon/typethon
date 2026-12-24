use serde_json::Value;
use std::collections::HashMap;

fn make_orders(n: i64, mut seed: i64) -> String {
    let cities = ["Seoul", "Paris", "Lima", "Oslo", "Cairo"];
    let mut lines: Vec<String> = Vec::new();
    for i in 0..n {
        let mut items: Vec<String> = Vec::new();
        for _ in 0..i % 4 + 2 {
            seed = (seed * 1103515245 + 12345) % 2147483648;
            let price = (seed % 90000) as f64 / 100.0;
            let count = seed / 9 % 9 + 1;
            items.push(format!(r#"{{"sku": "p{}", "price": {:.2}, "count": {}}}"#, seed % 500, price, count));
        }
        let city = cities[(seed % cities.len() as i64) as usize];
        let paid = if seed % 3 > 0 { "true" } else { "false" };
        let joined = items.join(", ");
        lines.push(format!(
            r#"{{"id": {}, "to": {{"city": "{}", "zip": null}}, "paid": {}, "items": [{}]}}"#,
            i, city, paid, joined
        ));
    }
    lines.join("\n")
}

fn paid_by_city(text: &str) -> HashMap<String, f64> {
    let mut totals: HashMap<String, f64> = HashMap::new();
    for line in text.split('\n') {
        let order: Value = serde_json::from_str(line).unwrap();
        if !order["paid"].as_bool().unwrap() {
            continue;
        }
        let city = order["to"]["city"].as_str().unwrap();
        let mut amount = 0.0;
        for item in order["items"].as_array().unwrap() {
            let price = item["price"].as_f64().unwrap();
            let count = item["count"].as_i64().unwrap();
            amount += price * count as f64;
        }
        *totals.entry(city.to_string()).or_insert(0.0) += amount;
    }
    totals
}

fn edges(text: &str) -> (usize, usize) {
    let mut n_items = 0;
    let mut letters = 0;
    for line in text.split('\n') {
        let order: Value = serde_json::from_str(line).unwrap();
        let items = order["items"].as_array().unwrap();
        n_items += items.len();
        let first = items[0]["sku"].as_str().unwrap();
        let last = items[items.len() - 1]["sku"].as_str().unwrap();
        letters += first.len() + last.len();
    }
    (n_items, letters)
}

fn main() {
    let n_orders = 2000;
    let text = make_orders(n_orders, 42);
    let totals = paid_by_city(&text);
    let mut cities: Vec<&String> = totals.keys().collect();
    cities.sort();
    for city in cities {
        println!("{} {:.2}", city, totals[city]);
    }
    let (n_items, letters) = edges(&text);
    println!("{} {} {}", text.len(), n_items, letters);
}
