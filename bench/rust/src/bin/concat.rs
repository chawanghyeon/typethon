fn make_word(parts: &[&str], mut seed: i64) -> String {
    let mut word = String::new();
    for _ in 0..4 {
        word += parts[(seed % parts.len() as i64) as usize];
        seed /= 7;
    }
    word
}

fn make_text(n: i64, mut seed: i64) -> String {
    let parts = ["a", "ka", "tro", "li", "stra", "mo", "en"];
    let mut text = String::new();
    for i in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        if i > 0 {
            text += " ";
        }
        text += &make_word(&parts, seed);
    }
    text
}

fn main() {
    let n_words = 40000;
    let text = make_text(n_words, 42);
    println!("{} {} {}", text.len(), text.matches("ka").count(), text.matches("stra").count());
    println!("{}", &text[..30]);
}
