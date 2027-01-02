use std::collections::BTreeMap;

use ruff_python_ast as py;
use ruff_text_size::Ranged;

use crate::imported::{Imported, is_language};

pub struct Around<'a> {
    pub text_of: &'a dyn Fn(&str) -> Option<String>,
    pub is_program: bool,
    pub files: Option<&'a crate::Files>,
}

#[derive(Clone, PartialEq, PartialOrd)]
enum Held {
    Bool(bool),
    Int(i64),
    Text(String),
    Tuple(Vec<Held>),
}

type Facts = BTreeMap<String, Held>;

struct Decided<'a> {
    around: &'a Around<'a>,
    imported: Imported,
    known: Facts,
    facts: BTreeMap<String, Facts>,
}

type Clause = (Option<py::Expr>, py::Suite);

fn literal(expr: &py::Expr) -> Option<Held> {
    match expr {
        py::Expr::BooleanLiteral(e) => Some(Held::Bool(e.value)),
        py::Expr::StringLiteral(e) => Some(Held::Text(e.value.to_str().to_owned())),
        py::Expr::NumberLiteral(e) => match &e.value {
            py::Number::Int(value) => value.as_i64().map(Held::Int),
            _ => None,
        },
        py::Expr::Tuple(e) => e.elts.iter().map(literal).collect::<Option<_>>().map(Held::Tuple),
        _ => None,
    }
}

fn facts_in(text: &str) -> Facts {
    let parsed = ruff_python_parser::parse_module(text).ok();
    let body = parsed.iter().flat_map(|parsed| &parsed.syntax().body);
    let table = body.filter_map(|stmt| match stmt {
        py::Stmt::Assign(one) if one.targets[0].as_name_expr().is_some_and(|n| &*n.id == "__facts__") => {
            one.value.as_dict_expr()
        }
        _ => None,
    });
    let named = |item: &py::DictItem| match (literal(item.key.as_ref()?)?, literal(&item.value)?) {
        (Held::Text(name), Held::Text(value)) => {
            let here = name
                .split_once('@')
                .map_or(Some(&*name), |(name, system)| (system == std::env::consts::OS).then_some(name))?;
            let value = ruff_python_parser::parse_expression(&value).ok()?;
            Some((here.to_owned(), literal(value.expr())?))
        }
        _ => None,
    };
    table.flat_map(|table| table.items.iter().filter_map(named)).collect()
}

fn part(of: &Held, slice: &py::Expr) -> Option<Held> {
    let Held::Tuple(items) = of else { return None };
    let py::Expr::Slice(slice) = slice else {
        let Held::Int(at) = literal(slice)? else { return None };
        return items.get(usize::try_from(at).ok()?).cloned();
    };
    let Held::Int(end) = literal(slice.upper.as_ref()?)? else { return None };
    let is_front = slice.lower.is_none() && slice.step.is_none();
    let end = usize::try_from(end).ok().filter(|_| is_front)?;
    Some(Held::Tuple(items[..end.min(items.len())].to_vec()))
}

fn compared(one: &Held, op: py::CmpOp, other: &Held) -> Option<bool> {
    if let (py::CmpOp::In | py::CmpOp::NotIn, Held::Tuple(items)) = (op, other) {
        return Some(items.contains(one) == (op == py::CmpOp::In));
    }
    if std::mem::discriminant(one) != std::mem::discriminant(other) {
        return None;
    }
    match op {
        py::CmpOp::Eq => Some(one == other),
        py::CmpOp::NotEq => Some(one != other),
        py::CmpOp::Lt => Some(one < other),
        py::CmpOp::LtE => Some(one <= other),
        py::CmpOp::Gt => Some(one > other),
        py::CmpOp::GtE => Some(one >= other),
        _ => None,
    }
}

fn is_import(stmt: &py::Stmt) -> bool {
    matches!(stmt, py::Stmt::Import(_) | py::Stmt::ImportFrom(_))
}

fn blocks(stmt: &mut py::Stmt) -> Vec<&mut py::Suite> {
    match stmt {
        py::Stmt::FunctionDef(one) => vec![&mut one.body],
        py::Stmt::ClassDef(one) => vec![&mut one.body],
        py::Stmt::If(one) => {
            let others = one.elif_else_clauses.iter_mut().map(|clause| &mut clause.body);
            std::iter::once(&mut one.body).chain(others).collect()
        }
        py::Stmt::For(one) => vec![&mut one.body, &mut one.orelse],
        py::Stmt::While(one) => vec![&mut one.body, &mut one.orelse],
        py::Stmt::With(one) => vec![&mut one.body],
        py::Stmt::Match(one) => one.cases.iter_mut().map(|case| &mut case.body).collect(),
        py::Stmt::Try(one) => {
            let handlers = one.handlers.iter_mut().map(|py::ExceptHandler::ExceptHandler(one)| &mut one.body);
            [&mut one.body, &mut one.orelse, &mut one.finalbody].into_iter().chain(handlers).collect()
        }
        _ => Vec::new(),
    }
}

impl Decided<'_> {
    fn fact(&mut self, expr: &py::Expr) -> Option<Held> {
        if let Some(name) = expr.as_name_expr()
            && let Some(known) = self.known.get(name.id.as_str())
        {
            return Some(known.clone());
        }
        let (module, name) = self.imported.home(expr)?;
        if module == "typing" {
            return (name == "TYPE_CHECKING").then_some(Held::Bool(false));
        }
        let text_of = self.around.text_of;
        let read = || text_of(&module).map(|text| facts_in(&text)).unwrap_or_default();
        self.facts.entry(module.clone()).or_insert_with(read).get(&name).cloned()
    }

    fn held(&mut self, expr: &py::Expr) -> Option<Held> {
        match expr {
            py::Expr::Name(_) | py::Expr::Attribute(_) => self.fact(expr),
            py::Expr::Subscript(e) => part(&self.held(&e.value)?, &e.slice),
            py::Expr::Call(e) => {
                let (of, name) = e.func.as_attribute_expr().map(|func| (&func.value, &func.attr))?;
                let given = e.arguments.args.first().filter(|_| e.arguments.len() == 1)?;
                match (name.as_str(), self.held(of)?, literal(given)?) {
                    ("startswith", Held::Text(of), Held::Text(start)) => {
                        Some(Held::Bool(of.starts_with(&start)))
                    }
                    _ => None,
                }
            }
            py::Expr::Compare(_) | py::Expr::UnaryOp(_) | py::Expr::BoolOp(_) => {
                self.answer(expr).map(Held::Bool)
            }
            _ => literal(expr),
        }
    }

    fn answer(&mut self, test: &py::Expr) -> Option<bool> {
        match test {
            py::Expr::UnaryOp(e) if e.op == py::UnaryOp::Not => self.answer(&e.operand).map(|answer| !answer),
            py::Expr::BoolOp(e) => {
                let ends = e.op == py::BoolOp::Or;
                let answers: Vec<Option<bool>> = e.values.iter().map(|one| self.answer(one)).collect();
                if answers.contains(&Some(ends)) {
                    Some(ends)
                } else {
                    (!answers.contains(&None)).then_some(!ends)
                }
            }
            py::Expr::Compare(e) => {
                let [op] = *e.ops else { return None };
                let one = self.held(&e.operands[0])?;
                compared(&one, op, &self.held(&e.operands[1])?)
            }
            py::Expr::Name(_) | py::Expr::Attribute(_) | py::Expr::Call(_) => match self.held(test)? {
                Held::Bool(answer) => Some(answer),
                _ => None,
            },
            _ => None,
        }
    }

    fn for_types(&mut self, clauses: &[Clause]) -> bool {
        let [(Some(test), body)] = clauses else { return false };
        let is_types = self.imported.home(test).is_some_and(|(_, name)| name == "TYPE_CHECKING");
        let is_kind = |stmt: &py::Stmt| {
            is_import(stmt)
                || matches!(stmt, py::Stmt::Assign(_) | py::Stmt::AnnAssign(_) | py::Stmt::ClassDef(_))
        };
        is_types && body.iter().all(is_kind)
    }

    fn chosen(&mut self, one: py::StmtIf, is_top: bool, into: &mut py::Suite) {
        let others = one.elif_else_clauses.into_iter().map(|clause| (clause.test, clause.body));
        let clauses: Vec<Clause> = std::iter::once((Some(*one.test), one.body)).chain(others).collect();
        if is_top && self.for_types(&clauses) {
            return into.extend(clauses.into_iter().flat_map(|(_, body)| body));
        }
        let mut kept: Vec<Clause> = Vec::new();
        for (test, body) in clauses {
            match test.as_ref().map(|test| self.answer(test)) {
                Some(Some(false)) => {}
                Some(None) => kept.push((test, body)),
                _ => {
                    kept.push((None, body));
                    break;
                }
            }
        }
        let mut kept = kept.into_iter();
        match kept.next() {
            Some((Some(test), body)) => {
                let (range, node_index) = (one.range, one.node_index);
                let clause = |(test, body): Clause| {
                    let node_index = py::AtomicNodeIndex::default();
                    py::ElifElseClause { range, node_index, test, body }
                };
                let elif_else_clauses = kept.map(clause).collect();
                let test = Box::new(test);
                into.push(py::Stmt::If(py::StmtIf { node_index, range, test, body, elif_else_clauses }));
            }
            Some((None, body)) => into.extend(body),
            None => {}
        }
    }

    fn is_held(&self, stmt: &py::Stmt) -> bool {
        let has = |module: &str| is_language(module) || (self.around.text_of)(module).is_some();
        match stmt {
            py::Stmt::Import(one) => one.names.iter().all(|one| has(&one.name)),
            py::Stmt::ImportFrom(one) => one.level == 0 && one.module.as_ref().is_some_and(|name| has(name)),
            _ => false,
        }
    }

    fn is_import_tried(&self, one: &py::StmtTry) -> bool {
        let [py::ExceptHandler::ExceptHandler(handler)] = one.handlers.as_slice() else { return false };
        let class = handler.type_.as_ref().and_then(|class| class.as_name_expr());
        let is_absent =
            class.is_some_and(|class| matches!(&*class.id, "ImportError" | "ModuleNotFoundError"));
        let is_settled = |stmt| is_import(stmt) && (self.around.is_program || self.is_held(stmt));
        is_absent && one.finalbody.is_empty() && one.body.iter().all(is_settled)
    }

    fn remember(&mut self, stmt: &py::Stmt) {
        let py::Stmt::Assign(one) = stmt else { return };
        let [py::Expr::Name(name)] = one.targets.as_slice() else { return };
        if self.imported.is_bound_once(&name.id)
            && let Some(held) = self.held(&one.value)
        {
            self.known.insert(name.id.to_string(), held);
        }
    }

    fn block(&mut self, body: &mut py::Suite, is_top: bool) {
        let whole = body.first().zip(body.last()).map(|(one, last)| one.range().cover(last.range()));
        for mut stmt in std::mem::take(body) {
            blocks(&mut stmt).into_iter().for_each(|block| self.block(block, false));
            if is_top {
                self.remember(&stmt);
            }
            match stmt {
                py::Stmt::If(one) => self.chosen(one, is_top, body),
                py::Stmt::Try(one) if self.is_import_tried(&one) => {
                    body.extend(one.body.into_iter().chain(one.orelse));
                }
                _ => body.push(stmt),
            }
        }
        if let Some(range) = whole.filter(|_| body.is_empty()) {
            let node_index = py::AtomicNodeIndex::default();
            body.push(py::Stmt::Pass(py::StmtPass { node_index, range }));
        }
    }
}

pub(crate) fn decided(body: &mut py::Suite, around: &Around) {
    let imported = Imported::of(body);
    let mut all = Decided { around, imported, known: Facts::new(), facts: BTreeMap::new() };
    all.block(body, true);
}
