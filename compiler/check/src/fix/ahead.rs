use types::syntax::diagnostics::{Edit, Fix, Sources, Span};
use types::syntax::{self as ast, ExprId, Exprs, Stmt, StmtKind};

use declare::read::ahead::Spot;
use declare::read::flow::{each_expr, each_stmt};
use declare::read::given::stored_here;

fn mentions(exprs: &Exprs, stmt: &Stmt, name: &str) -> bool {
    let mut found = false;
    each_expr(exprs, std::slice::from_ref(stmt), &mut |id| {
        found |= exprs[id].name().is_some_and(|one| **one == *name);
    });
    found
}

fn is_given_plainly(exprs: &Exprs, body: &[Stmt], name: &str, place: u32) -> bool {
    let (mut is_plain, mut is_before) = (true, false);
    each_stmt(body, &mut |stmt| {
        let is_it = |id: &ExprId| exprs[*id].name().is_some_and(|one| **one == *name);
        match &stmt.kind {
            StmtKind::Assign(targets, _) if matches!(targets.as_slice(), [one] if is_it(one)) => {
                is_before |= stmt.span.start < place;
            }
            StmtKind::Function(inside) => {
                is_plain &= !inside.body.iter().any(|stmt| mentions(exprs, stmt, name));
            }
            StmtKind::Class(_) => is_plain = false,
            _ => is_plain &= !stored_here(exprs, stmt).contains(name),
        }
    });
    is_plain && is_before
}

pub fn started(
    module: &ast::Module,
    sources: &Sources,
    (name, kind): (&str, &str),
    span: Span,
) -> Option<Fix> {
    let exprs = &module.exprs;
    let spot = Spot::of(module, sources, span)?;
    let top = spot.path.first()?;
    let first = top.block[..=top.at].iter().find(|stmt| mentions(exprs, stmt, name))?;
    let is_open = !first.blocks().is_empty() && is_given_plainly(exprs, top.block, name, span.start);
    let indent = sources.indent(first.span).filter(|_| is_open)?;
    let mut edits = spot.asserted(exprs, sources, name)?.edits;
    let text = format!("{name}: {kind} | None = None\n{indent}");
    edits.insert(0, Edit { span: first.span.at_start(), text });
    let told = format!(
        "start `{name}` as None and check it here: the program stops here when no path has assigned it"
    );
    Some(Fix::unsafe_one(told, edits))
}
