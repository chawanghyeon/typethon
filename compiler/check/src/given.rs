use std::collections::BTreeSet;
use types::syntax::{self as ast, Name};

use declare::flow::each_expr;
use declare::given::given_in;

pub(crate) fn given_by(exprs: &ast::Exprs, whole: &[ast::ExprId]) -> Vec<Name> {
    let mut found = BTreeSet::new();
    whole.iter().for_each(|id| declare::flow::walk(exprs, *id, &mut |id| given_in(exprs, id, &mut found)));
    found.into_iter().collect()
}

pub(crate) fn given_by_parts(exprs: &ast::Exprs, body: &[ast::Stmt], name: &Name) -> bool {
    let mut found = crate::nested::given_outside(body);
    each_expr(exprs, body, &mut |id| given_in(exprs, id, &mut found));
    found.contains(name)
}
