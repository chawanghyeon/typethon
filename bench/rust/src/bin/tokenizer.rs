#[derive(Clone, Copy)]
enum Token {
    Number(i64),
    Symbol(char),
}

fn tokenize(text: &str) -> Vec<Token> {
    let bytes = text.as_bytes();
    let mut tokens = Vec::new();
    let mut i = 0;
    while i < bytes.len() {
        let c = bytes[i];
        if c.is_ascii_digit() {
            let mut j = i + 1;
            while j < bytes.len() && bytes[j].is_ascii_digit() {
                j += 1;
            }
            tokens.push(Token::Number(text[i..j].parse().unwrap()));
            i = j;
        } else {
            if !c.is_ascii_whitespace() {
                tokens.push(Token::Symbol(char::from(c)));
            }
            i += 1;
        }
    }
    tokens
}

struct Parser {
    tokens: Vec<Token>,
    at: usize,
}

impl Parser {
    fn new(tokens: Vec<Token>) -> Self {
        Parser { tokens, at: 0 }
    }

    fn peek(&self) -> Option<Token> {
        self.tokens.get(self.at).copied()
    }

    fn expression(&mut self) -> i64 {
        let mut value = self.term();
        while let Some(Token::Symbol(operator @ ('+' | '-'))) = self.peek() {
            self.at += 1;
            let right = self.term();
            value = if operator == '+' { value + right } else { value - right };
        }
        value
    }

    fn term(&mut self) -> i64 {
        let mut value = self.factor();
        while let Some(Token::Symbol(operator @ ('*' | '/'))) = self.peek() {
            self.at += 1;
            let right = self.factor();
            value = if operator == '*' { value * right } else { value.div_euclid(right) };
        }
        value
    }

    fn factor(&mut self) -> i64 {
        let token = self.peek();
        self.at += 1;
        match token {
            Some(Token::Number(value)) => value,
            Some(Token::Symbol('-')) => -self.factor(),
            Some(Token::Symbol('(')) => {
                let value = self.expression();
                self.at += 1;
                value
            }
            Some(Token::Symbol(symbol)) => panic!("unexpected {symbol}"),
            None => panic!("unexpected end"),
        }
    }
}

fn make_lines(n: i64, mut seed: i64) -> Vec<String> {
    let operators = ["+", "-", "*"];
    let mut lines = Vec::new();
    for _ in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        let a = seed % 997;
        let b = seed / 7 % 89 + 1;
        let c = seed / 31 % 1000;
        let first = operators[(seed / 3 % 3) as usize];
        let second = operators[(seed / 11 % 3) as usize];
        lines.push(format!("({a} {first} {b}) * {c} {second} ({c} / {b} - {a}) * -{b}"));
    }
    lines
}

fn main() {
    let n_lines = 1500;
    let mut n_tokens = 0;
    let mut total = 0;
    let mut smallest = 0i64;
    for line in &make_lines(n_lines, 13) {
        let tokens = tokenize(line);
        n_tokens += tokens.len();
        let value = Parser::new(tokens).expression();
        total += value;
        smallest = smallest.min(value);
    }
    println!("{} {} {}", n_tokens, total, smallest);
}
