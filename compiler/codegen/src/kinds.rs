use std::fmt::Write;

use mir::types::Type;
use mir::types::syntax::Literal;

pub(crate) fn held(of: &Type) -> &'static str {
    match of {
        Type::Int => "i64",
        Type::Float => "double",
        Type::Bool | Type::None => "i1",
        Type::Str => "{ ptr, i64 }",
        Type::Unknown => "void",
    }
}

pub(crate) fn answer(of: &Type) -> String {
    if *of == Type::None { "i1".to_owned() } else { format!("{{ i1, {} }}", held(of)) }
}

pub(crate) fn text(value: &str) -> String {
    let mut out = String::from("c\"");
    for byte in value.bytes() {
        if (0x20..0x7f).contains(&byte) && byte != b'"' && byte != b'\\' {
            out.push(char::from(byte));
        } else {
            let _ = write!(out, "\\{byte:02X}");
        }
    }
    out.push('"');
    out
}

pub(crate) struct Texts {
    known: std::collections::HashMap<String, usize>,
    pub(crate) out: String,
}

impl Texts {
    pub(crate) fn new() -> Self {
        Self { known: std::collections::HashMap::new(), out: String::new() }
    }

    pub(crate) fn name(&mut self, value: &str) -> String {
        if let Some(at) = self.known.get(value) {
            return format!("@text{at}");
        }
        let at = self.known.len();
        self.known.insert(value.to_owned(), at);
        let _ = writeln!(
            self.out,
            "@text{at} = private unnamed_addr constant [{} x i8] {}",
            value.len(),
            text(value)
        );
        format!("@text{at}")
    }

    pub(crate) fn literal(&mut self, value: &Literal) -> String {
        match value {
            Literal::None | Literal::HugeInt => "false".to_owned(),
            Literal::Bool(b) => b.to_string(),
            Literal::Int(n) => n.to_string(),
            Literal::Float(x) => format!("0x{:016X}", x.to_bits()),
            Literal::Str(s) => format!("{{ ptr {}, i64 {} }}", self.name(s), s.len()),
        }
    }
}
