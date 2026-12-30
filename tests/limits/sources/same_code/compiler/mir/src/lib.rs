fn one(values: &[u32]) {
    let a = values.iter().map(|v| v * 2).filter(|v| *v > 3).sum::<u32>();
    let b = values.iter().map(|v| v + 7).max().unwrap_or(0);
    println!("{} {}", a, b);
}
