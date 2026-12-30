fn two(values: &[u32]) {
    let start = 1;
    let first = values.iter().map(|v| v * 2).filter(|v| *v > 3).sum::<u32>();
    let second = values.iter().map(|v| v + 7).max().unwrap_or(0);
    println!("{} {}", first, second);
    drop(start);
}

fn other(values: &[u32]) {
    let a = values.iter().map(|v| v * 5).filter(|v| *v > 3).sum::<u32>();
    let b = values.iter().map(|v| v + 8).max().unwrap_or(0);
    println!("{} {}", a, b);
}
