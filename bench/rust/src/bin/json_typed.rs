use serde::de::{Deserialize, Deserializer, Error, Visitor};
use std::collections::HashMap;
use std::fmt;

enum Field {
    Int(i64),
    Text(String),
}

struct FieldVisitor;

impl Visitor<'_> for FieldVisitor {
    type Value = Field;

    fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result {
        f.write_str("an integer or a string")
    }

    fn visit_i64<E: Error>(self, n: i64) -> Result<Field, E> {
        Ok(Field::Int(n))
    }

    fn visit_u64<E: Error>(self, n: u64) -> Result<Field, E> {
        i64::try_from(n).map(Field::Int).map_err(E::custom)
    }

    fn visit_str<E: Error>(self, s: &str) -> Result<Field, E> {
        Ok(Field::Text(s.to_string()))
    }
}

impl<'de> Deserialize<'de> for Field {
    fn deserialize<D: Deserializer<'de>>(deserializer: D) -> Result<Field, D::Error> {
        deserializer.deserialize_any(FieldVisitor)
    }
}

impl fmt::Display for Field {
    fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result {
        match self {
            Field::Int(n) => write!(f, "{}", n),
            Field::Text(s) => write!(f, "{}", s),
        }
    }
}

fn make_players(n: i64, mut seed: i64) -> String {
    let teams = ["red", "blue", "green", "white", "black"];
    let mut rows: Vec<String> = Vec::new();
    for i in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        let team = teams[(seed % teams.len() as i64) as usize];
        let (score, level) = (seed % 10007, seed / 7 % 60);
        rows.push(format!(
            r#"{{"name": "player{}", "team": "{}", "score": {}, "level": {}}}"#,
            i, team, score, level
        ));
    }
    format!("[{}]", rows.join(", "))
}

fn points_by_team(players: &[HashMap<String, Field>]) -> HashMap<String, i64> {
    let mut points: HashMap<String, i64> = HashMap::new();
    for player in players {
        if let (Field::Text(team), Field::Int(score)) = (&player["team"], &player["score"]) {
            *points.entry(team.clone()).or_insert(0) += score;
        }
    }
    points
}

fn main() {
    let n_players = 10000;
    let text = make_players(n_players, 42);
    let players: Vec<HashMap<String, Field>> = serde_json::from_str(&text).unwrap();
    let points = points_by_team(&players);
    let mut teams: Vec<&String> = points.keys().collect();
    teams.sort();
    for team in teams {
        println!("{} {}", team, points[team]);
    }
    let last = &players[players.len() - 1];
    println!("{} {} {} {}", text.len(), players.len(), last["name"], last["level"]);
}
