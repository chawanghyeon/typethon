use std::collections::BTreeMap;

use crate::Reader;
use crate::tree::{Class, ExprKind, Literal, Name, Stmt, StmtKind};

const DOC: &str = "__doc__";
const TAB: usize = 8;

fn untabbed(text: &str) -> String {
    let (mut out, mut column) = (String::new(), 0);
    for letter in text.chars() {
        let size = if letter == '\t' { TAB - column % TAB } else { 1 };
        if letter == '\t' {
            out.push_str(&" ".repeat(size));
        } else {
            out.push(letter);
        }
        column = if letter == '\n' { 0 } else { column + size };
    }
    out
}

pub(crate) fn cleaned(text: &str) -> String {
    let text = untabbed(text);
    let lines: Vec<&str> = text.split('\n').collect();
    let indent = |line: &str| line.len() - line.trim_start_matches(' ').len();
    let margin = lines.iter().skip(1).filter(|line| indent(line) < line.len()).map(|line| indent(line)).min();
    let cut = |line: &&str| line.get(margin.unwrap_or(0)..).unwrap_or("").to_owned();
    let first = lines.first().map(|line| line.trim_start_matches(' ').to_owned());
    first.into_iter().chain(lines.iter().skip(1).map(cut)).collect::<Vec<_>>().join("\n")
}

impl Reader<'_> {
    pub(crate) fn docs_read(&mut self, body: &[Stmt]) {
        let told: BTreeMap<Name, Option<Literal>> =
            body.iter().filter_map(|stmt| self.told_by(stmt)).collect();
        let own = self.text_first(body);
        let is_given = body.iter().any(|stmt| match &stmt.kind {
            StmtKind::Assign(all, _) => {
                all.iter().any(|id| self.exprs[*id].name().is_some_and(|name| &**name == DOC))
            }
            _ => false,
        });
        for id in self.exprs.since(0) {
            if !is_given && matches!(&self.exprs[id].kind, ExprKind::Name(name) if &**name == DOC) {
                self.exprs.swap(id, ExprKind::Literal(own.clone().unwrap_or(Literal::None)));
                continue;
            }
            let ExprKind::Attribute(of, name) = &self.exprs[id].kind else { continue };
            let known = self.exprs[*of].name().filter(|_| &**name == DOC).and_then(|of| told.get(of));
            if let Some(text) = known.cloned() {
                self.exprs.swap(id, ExprKind::Literal(text.unwrap_or(Literal::None)));
            }
        }
    }

    fn told_by(&self, stmt: &Stmt) -> Option<(Name, Option<Literal>)> {
        let (name, body) = match &stmt.kind {
            StmtKind::Function(made) => (&made.name, &made.body),
            StmtKind::Class(class) => (&class.name, &class.body),
            _ => return None,
        };
        let text = self.text_first(body);
        match &stmt.kind {
            StmtKind::Class(class) if text.is_none() => self.doc_made(class).map(|made| (name.clone(), made)),
            _ => Some((name.clone(), text)),
        }
    }

    fn text_first(&self, body: &[Stmt]) -> Option<Literal> {
        let StmtKind::Expr(id) = &body.first()?.kind else { return None };
        match &self.exprs[*id].kind {
            ExprKind::Literal(Literal::Str(text)) => Some(Literal::Str(cleaned(text).into())),
            _ => None,
        }
    }

    fn doc_made(&self, class: &Class) -> Option<Option<Literal>> {
        let is_record =
            class.bases.iter().any(|id| self.exprs[*id].name().is_some_and(|name| &**name == "NamedTuple"));
        if !is_record {
            return (class.bases.is_empty() && class.decorators.is_empty()).then_some(None);
        }
        let fields = class.body.iter().filter_map(|stmt| match &stmt.kind {
            StmtKind::Annotated { target, .. } => self.exprs[*target].name().map(|name| name.to_string()),
            _ => None,
        });
        let fields: Vec<String> = fields.collect();
        Some(Some(Literal::Str(format!("{}({})", class.own_name(), fields.join(", ")).into())))
    }
}
