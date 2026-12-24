struct Person {
    name: String,
    age: i64,
    score: f64,
}

fn make_people(n: i64, mut seed: i64) -> Vec<Person> {
    let names = ["ann", "bob", "carol", "dave", "erin", "frank", "grace"];
    let mut people = Vec::new();
    for _ in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        people.push(Person {
            name: format!("{}{}", names[seed as usize % names.len()], seed / 7 % 10007),
            age: 18 + seed / 65536 % 60,
            score: (seed / 11 % 100000) as f64 / 100.0,
        });
    }
    people
}

fn age_check(people: &[Person]) -> i64 {
    let mut check: i64 = 0;
    for person in people {
        check = (check * 31 + person.age + person.name.len() as i64) % 1000000007;
    }
    check
}

fn weighted_score(people: &[Person]) -> f64 {
    let mut total = 0.0;
    for (i, person) in people.iter().enumerate() {
        total += person.score * (i % 10) as f64;
    }
    total
}

fn main() {
    let n_people = 10000;
    let middle = n_people as usize / 2;
    let last = n_people as usize - 1;
    let mut people = make_people(n_people, 42);
    people.sort_by(|a, b| (a.age, &a.name).cmp(&(b.age, &b.name)));
    println!("{} {} {} {}", people[0].name, people[middle].name, people[last].name, age_check(&people));
    people.sort_by(|a, b| a.score.total_cmp(&b.score));
    println!("{} {} {} {:.2}", people[0].name, people[middle].name, people[last].name, weighted_score(&people));
}
