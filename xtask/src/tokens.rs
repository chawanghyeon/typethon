use std::ops::Range;
use std::str::FromStr;

use proc_macro2::{Delimiter, TokenStream, TokenTree};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub(crate) enum Kind {
    Name,
    Literal,
    Sign,
}

#[derive(Debug, Clone)]
pub(crate) struct Token {
    pub(crate) kind: Kind,
    pub(crate) text: String,
    pub(crate) line: usize,
    pub(crate) start: usize,
}

pub(crate) struct Tokens(pub(crate) Vec<Token>);

impl Tokens {
    pub(crate) fn within(&self, bytes: &Range<usize>) -> &[Token] {
        let first = self.0.partition_point(|t| t.start < bytes.start);
        let last = self.0.partition_point(|t| t.start < bytes.end);
        self.0.get(first..last).unwrap_or(&[])
    }

    pub(crate) fn names(&self) -> impl Iterator<Item = &Token> {
        self.0.iter().filter(|t| t.kind == Kind::Name)
    }

    pub(crate) fn literals(&self) -> impl Iterator<Item = &Token> {
        self.0.iter().filter(|t| t.kind == Kind::Literal)
    }
}

pub(crate) fn tokens(text: &str) -> syn::Result<Tokens> {
    let mut found = Vec::new();
    add(TokenStream::from_str(text)?, &mut found);
    let is_doc = |at: usize| {
        let before = at.checked_sub(2).and_then(|from| found.get(from..at));
        before.is_some_and(|two| two.iter().map(|t| t.text.as_str()).eq(["doc", "="]))
    };
    let kept: Vec<bool> = (0..found.len()).map(|at| !is_doc(at)).collect();
    let mut kept = kept.into_iter();
    found.retain(|_| kept.next().unwrap_or(true));
    Ok(Tokens(found))
}

fn add(stream: TokenStream, found: &mut Vec<Token>) {
    for tree in stream {
        let span = tree.span();
        let mut push = |kind, text: String, span: proc_macro2::Span| {
            found.push(Token { kind, text, line: span.start().line, start: span.byte_range().start });
        };
        match tree {
            TokenTree::Ident(name) => push(Kind::Name, name.to_string(), span),
            TokenTree::Literal(value) => push(Kind::Literal, value.to_string(), span),
            TokenTree::Punct(sign) => push(Kind::Sign, sign.to_string(), span),
            TokenTree::Group(group) => {
                let (open, close) = signs(group.delimiter());
                push(Kind::Sign, open.to_owned(), group.span_open());
                add(group.stream(), found);
                found.push(Token {
                    kind: Kind::Sign,
                    text: close.to_owned(),
                    line: group.span_close().start().line,
                    start: group.span_close().byte_range().start,
                });
            }
        }
    }
}

fn signs(delimiter: Delimiter) -> (&'static str, &'static str) {
    match delimiter {
        Delimiter::Parenthesis => ("(", ")"),
        Delimiter::Brace => ("{", "}"),
        Delimiter::Bracket => ("[", "]"),
        Delimiter::None => ("", ""),
    }
}
