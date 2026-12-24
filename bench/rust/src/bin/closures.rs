type Step = Box<dyn FnMut(i64) -> i64>;

fn add(amount: i64) -> Step {
    Box::new(move |x| x + amount)
}

fn scale(factor: i64, modulus: i64) -> Step {
    Box::new(move |x| x * factor % modulus)
}

fn compose(mut first: Step, mut second: Step) -> Step {
    Box::new(move |x| second(first(x)))
}

fn every_other(mut step: Step) -> Step {
    let mut calls = 0i64;
    Box::new(move |x| {
        calls += 1;
        if calls % 2 == 0 {
            step(x)
        } else {
            x
        }
    })
}

fn twice(f: &mut dyn FnMut(i64) -> i64, x: i64) -> i64 {
    let once = f(x);
    f(once)
}

fn make_stages(count: i64, mut seed: i64) -> Vec<Step> {
    let mut stages: Vec<Step> = Vec::new();
    for i in 0..count {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        let amount = seed % 1000 + 1;
        stages.push(match i % 4 {
            0 => add(amount),
            1 => scale(amount, 1000003),
            2 => compose(add(amount), scale(amount, 10007)),
            _ => every_other(add(amount)),
        });
    }
    stages
}

fn run_pipeline(stages: &mut [Step], n: i64) -> (i64, i64) {
    let mut total = 0;
    let mut largest = 0i64;
    for i in 0..n {
        let mut x = i;
        for stage in stages.iter_mut() {
            x = stage(x);
        }
        total = (total + twice(&mut *add(x % 10), i)) % 1000000007;
        largest = largest.max(x);
    }
    (total, largest)
}

fn main() {
    let n_values = 20000;
    let mut stages = make_stages(12, 42);
    let (total, largest) = run_pipeline(&mut stages, n_values);
    println!("{} {} {}", stages.len(), total, largest);
}
