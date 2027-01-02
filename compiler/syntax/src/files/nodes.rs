use std::collections::BTreeSet;

use ruff_python_ast as py;
use ruff_python_ast::name::Name;
use ruff_python_ast::{AtomicNodeIndex, ExprContext};
use ruff_text_size::{Ranged, TextRange};

pub(super) fn named(name: &str, of: &py::Expr) -> py::Expr {
    let ctx = match of {
        py::Expr::Name(one) => one.ctx,
        py::Expr::Attribute(one) => one.ctx,
        _ => ExprContext::Load,
    };
    py::Expr::Name(py::ExprName {
        node_index: AtomicNodeIndex::NONE,
        range: of.range(),
        id: Name::new(name),
        ctx,
    })
}

pub(super) fn text(value: &str, of: &py::Expr) -> py::Expr {
    crate::templates::nodes::text(value, of.range())
}

pub(super) fn nothing(of: &py::Expr) -> py::Expr {
    py::Expr::NoneLiteral(py::ExprNoneLiteral { node_index: AtomicNodeIndex::NONE, range: of.range() })
}

pub(super) fn global(names: &BTreeSet<String>, range: TextRange) -> py::Stmt {
    py::Stmt::Global(py::StmtGlobal {
        node_index: AtomicNodeIndex::NONE,
        range,
        names: names.iter().map(|name| py::Identifier::new(name.as_str(), range)).collect(),
    })
}

pub(super) fn pass(of: &py::Stmt) -> py::Stmt {
    py::Stmt::Pass(py::StmtPass { node_index: AtomicNodeIndex::NONE, range: of.range() })
}

pub(super) fn given(owns: &[(String, String)], range: TextRange) -> py::Stmt {
    let name = |text: &str, ctx: ExprContext| {
        py::Expr::Name(py::ExprName { node_index: AtomicNodeIndex::NONE, range, id: Name::new(text), ctx })
    };
    let whole = |ctx: ExprContext, texts: Vec<&str>| {
        let mut all: Vec<py::Expr> = texts.into_iter().map(|text| name(text, ctx)).collect();
        if all.len() == 1 {
            return all.remove(0);
        }
        let node_index = AtomicNodeIndex::NONE;
        py::Expr::Tuple(py::ExprTuple { node_index, range, elts: all, ctx, parenthesized: true })
    };
    py::Stmt::Assign(py::StmtAssign {
        node_index: AtomicNodeIndex::NONE,
        range,
        targets: vec![whole(ExprContext::Store, owns.iter().map(|(name, _)| name.as_str()).collect())],
        value: Box::new(whole(ExprContext::Load, owns.iter().map(|(_, own)| own.as_str()).collect())),
    })
}
