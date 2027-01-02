use std::collections::BTreeMap;

use ruff_python_ast as py;

fn name(expr: &py::Expr) -> Option<&str> {
    expr.as_name_expr().map(|name| name.id.as_str())
}

fn is_plain(expr: &py::Expr) -> bool {
    match expr {
        py::Expr::Tuple(all) => all.elts.iter().all(is_plain),
        py::Expr::Name(_) => true,
        _ => expr.is_literal_expr(),
    }
}

fn given(one: &py::StmtAssign, target: &py::Expr, waiting: &mut BTreeMap<String, Box<py::Expr>>) -> py::Stmt {
    let told = name(target).and_then(|name| waiting.remove(name));
    match told {
        Some(annotation) => py::Stmt::AnnAssign(py::StmtAnnAssign {
            node_index: py::AtomicNodeIndex::NONE,
            range: one.range,
            target: Box::new(target.clone()),
            annotation,
            value: Some(one.value.clone()),
            simple: true,
        }),
        None => py::Stmt::Assign(py::StmtAssign { targets: vec![target.clone()], ..one.clone() }),
    }
}

pub(crate) fn declared(body: &mut py::Suite) {
    let mut waiting = BTreeMap::new();
    let mut out = py::Suite::new();
    let assigned: Vec<String> = body
        .iter()
        .filter_map(|stmt| stmt.as_assign_stmt())
        .flat_map(|one| one.targets.iter().filter_map(|target| name(target).map(ToOwned::to_owned)))
        .collect();
    for stmt in std::mem::take(body) {
        match stmt {
            py::Stmt::AnnAssign(one)
                if one.value.is_none()
                    && name(&one.target).is_some_and(|name| assigned.iter().any(|known| known == name)) =>
            {
                let name = name(&one.target).unwrap_or("").to_owned();
                waiting.insert(name, one.annotation);
            }
            py::Stmt::Assign(one)
                if one.targets.iter().filter_map(name).any(|name| waiting.contains_key(name))
                    && (one.targets.len() == 1 || is_plain(&one.value)) =>
            {
                out.extend(one.targets.iter().map(|target| given(&one, target, &mut waiting)));
            }
            _ => out.push(stmt),
        }
    }
    *body = out;
}
