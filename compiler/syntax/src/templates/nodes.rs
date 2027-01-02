use std::cell::RefCell;
use std::collections::BTreeSet;

use ruff_python_ast as py;
use ruff_python_ast::name::Name;
use ruff_python_ast::visitor::transformer::{Transformer, walk_expr};
use ruff_python_ast::{AtomicNodeIndex, ExprContext, Identifier};
use ruff_text_size::TextRange;

pub(crate) fn name(text: &str, range: TextRange) -> py::Expr {
    py::Expr::Name(py::ExprName {
        node_index: AtomicNodeIndex::NONE,
        range,
        id: Name::new(text),
        ctx: ExprContext::Load,
    })
}

pub(crate) fn attribute(of: py::Expr, text: &str, range: TextRange) -> py::Expr {
    py::Expr::Attribute(py::ExprAttribute {
        node_index: AtomicNodeIndex::NONE,
        range,
        value: Box::new(of),
        attr: Identifier::new(text, range),
        ctx: ExprContext::Load,
    })
}

pub(super) fn call(func: py::Expr, args: Vec<py::Expr>, range: TextRange) -> py::Expr {
    py::Expr::Call(py::ExprCall {
        node_index: AtomicNodeIndex::NONE,
        range_start: range.start(),
        func: Box::new(func),
        arguments: py::Arguments {
            range,
            node_index: AtomicNodeIndex::NONE,
            args: args.into_iter().collect(),
            keywords: std::iter::empty().collect(),
        },
    })
}

pub(super) fn subscript(of: &str, parts: Vec<py::Expr>, range: TextRange) -> py::Expr {
    let slice = match <[py::Expr; 1]>::try_from(parts) {
        Ok([only]) => only,
        Err(parts) => tuple(parts, range),
    };
    py::Expr::Subscript(py::ExprSubscript {
        node_index: AtomicNodeIndex::NONE,
        range,
        value: Box::new(name(of, range)),
        slice: Box::new(slice),
        ctx: ExprContext::Load,
    })
}

pub(super) fn tuple(elts: Vec<py::Expr>, range: TextRange) -> py::Expr {
    py::Expr::Tuple(py::ExprTuple {
        node_index: AtomicNodeIndex::NONE,
        range,
        elts,
        ctx: ExprContext::Load,
        parenthesized: false,
    })
}

pub(super) fn list(elts: Vec<py::Expr>, range: TextRange) -> py::Expr {
    py::Expr::List(py::ExprList { node_index: AtomicNodeIndex::NONE, range, elts, ctx: ExprContext::Load })
}

pub(super) fn dots(range: TextRange) -> py::Expr {
    py::Expr::EllipsisLiteral(py::ExprEllipsisLiteral { node_index: AtomicNodeIndex::NONE, range })
}

pub(crate) fn text(value: &str, range: TextRange) -> py::Expr {
    let literal = py::StringLiteral {
        range,
        node_index: AtomicNodeIndex::NONE,
        value: value.into(),
        flags: py::StringLiteralFlags::empty(),
    };
    py::Expr::StringLiteral(py::ExprStringLiteral {
        node_index: AtomicNodeIndex::NONE,
        range,
        value: py::StringLiteralValue::single(literal),
    })
}

pub(super) fn awaited(value: py::Expr, range: TextRange) -> py::Expr {
    py::Expr::Await(py::ExprAwait { node_index: AtomicNodeIndex::NONE, range, value: Box::new(value) })
}

pub(super) fn returned(value: py::Expr, range: TextRange) -> py::Stmt {
    py::Stmt::Return(py::StmtReturn {
        node_index: AtomicNodeIndex::NONE,
        range,
        value: Some(Box::new(value)),
    })
}

pub(super) fn done(value: py::Expr, range: TextRange) -> py::Stmt {
    py::Stmt::Expr(py::StmtExpr { node_index: AtomicNodeIndex::NONE, range, value: Box::new(value) })
}

pub(super) fn assigned(target: &str, value: py::Expr, range: TextRange) -> py::Stmt {
    let mut target = name(target, range);
    if let py::Expr::Name(one) = &mut target {
        one.ctx = ExprContext::Store;
    }
    py::Stmt::Assign(py::StmtAssign {
        node_index: AtomicNodeIndex::NONE,
        range,
        targets: vec![target],
        value: Box::new(value),
    })
}

pub(super) fn param(text: &str, annotation: Option<py::Expr>, range: TextRange) -> py::ParameterWithDefault {
    py::ParameterWithDefault {
        range,
        node_index: AtomicNodeIndex::NONE,
        parameter: py::Parameter {
            range,
            node_index: AtomicNodeIndex::NONE,
            name: Identifier::new(text, range),
            annotation: annotation.map(Box::new),
        },
        default: None,
    }
}

pub(super) fn called(of: &py::Expr) -> Option<&str> {
    match of {
        py::Expr::Call(call) => called(&call.func),
        py::Expr::Name(name) => Some(name.id.as_str()),
        _ => None,
    }
}

pub(super) fn renamed(mut of: py::Expr, text: &str) -> py::Expr {
    let mut at = &mut of;
    while let py::Expr::Call(call) = at {
        at = &mut call.func;
    }
    if let py::Expr::Name(name) = at {
        name.id = Name::new(text);
    }
    of
}

pub(super) fn last_word(of: &py::Expr) -> Option<&str> {
    match of {
        py::Expr::Call(call) => last_word(&call.func),
        py::Expr::Name(name) => Some(name.id.as_str()),
        py::Expr::Attribute(attribute) => Some(attribute.attr.as_str()),
        _ => None,
    }
}

pub(super) fn parts_of<'e>(of: &'e py::Expr, words: &[&str]) -> Option<Vec<&'e py::Expr>> {
    let py::Expr::Subscript(of) = of else { return None };
    last_word(&of.value).filter(|word| words.contains(word))?;
    Some(match &*of.slice {
        py::Expr::Tuple(parts) => parts.elts.iter().collect(),
        only => vec![only],
    })
}

struct Used(RefCell<BTreeSet<String>>);

impl Transformer for Used {
    fn visit_expr(&self, expr: &mut py::Expr) {
        if let py::Expr::Name(name) = expr {
            self.0.borrow_mut().insert(name.id.to_string());
        }
        walk_expr(self, expr);
    }
}

pub(crate) fn names_in<'s>(body: impl Iterator<Item = &'s py::Stmt>) -> BTreeSet<String> {
    let used = Used(RefCell::default());
    body.for_each(|stmt| used.visit_stmt(&mut stmt.clone()));
    used.0.into_inner()
}
