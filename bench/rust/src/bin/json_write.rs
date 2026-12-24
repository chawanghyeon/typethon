use serde::Serialize;
use std::collections::BTreeMap;

#[derive(Serialize)]
#[serde(untagged)]
enum Field {
    Int(i64),
    Text(String),
}

fn make_users(n: i64, mut seed: i64) -> Vec<BTreeMap<&'static str, Field>> {
    let cities = ["Seoul", "Paris", "Lima", "Oslo", "Cairo"];
    let mut users: Vec<BTreeMap<&'static str, Field>> = Vec::new();
    for i in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        let city = cities[(seed % cities.len() as i64) as usize];
        users.push(BTreeMap::from([
            ("city", Field::Text(city.to_string())),
            ("id", Field::Int(i)),
            ("name", Field::Text(format!("user{}", seed % 1000))),
            ("score", Field::Int(seed % 10007)),
        ]));
    }
    users
}

fn make_grid(n: i64, mut seed: i64) -> Vec<Vec<f64>> {
    let mut grid: Vec<Vec<f64>> = Vec::new();
    for _ in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        grid.push(vec![
            (seed % 1000) as f64 / 8.0,
            (seed % 100003) as f64 / 7.0,
            (seed % 4001) as f64 / 100.0,
        ]);
    }
    grid
}

fn main() {
    let n_rows = 5000;
    let users = serde_json::to_string(&make_users(n_rows, 42)).unwrap();
    let grid = serde_json::to_string(&make_grid(n_rows, 7)).unwrap();
    println!("{} {} {}", users.len(), users.matches('7').count(), &users[..50]);
    println!("{} {} {}", grid.len(), grid.matches('7').count(), &grid[..50]);
}
