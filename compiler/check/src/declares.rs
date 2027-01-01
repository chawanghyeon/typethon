use types::syntax::diagnostics::{Code, Edit, Fix, Span};
use types::syntax::{self as ast, ExprKind, Literal, Name, Stmt, StmtKind};
use types::{FuncId, Type};

use crate::ahead::path_to;
use crate::flow::each_expr;
use crate::world::{PROGRAM, World};

type Group<'a> = (&'a Stmt, Vec<(usize, Span, Name)>);

impl<'a> World<'a> {
    pub(crate) fn is_declared_around(&self, span: Span, name: &Name) -> bool {
        let module = self.units[PROGRAM].module;
        let declares = |stmt: &Stmt| matches!(&stmt.kind, StmtKind::Global(names) if names.contains(name));
        path_to(&module.body, span.start)
            .iter()
            .any(|step| matches!(&step.stmt().kind, StmtKind::Function(f) if f.body.iter().any(declares)))
    }

    pub(crate) fn declare_globals_together(&mut self) {
        let module: &'a ast::Module = self.units[PROGRAM].module;
        let all = std::mem::take(&mut self.undeclared);
        let owner = |span: Span| {
            let path = path_to(&module.body, span.start);
            let of = path.iter().position(|step| matches!(step.stmt().kind, StmtKind::Function(_)))?;
            let depth = path.iter().filter(|s| matches!(s.stmt().kind, StmtKind::Function(_))).count();
            Some((path[of].stmt(), depth))
        };
        let mut groups: Vec<Group> = Vec::new();
        for (span, name) in all {
            let Some((stmt, depth)) = owner(span) else {
                continue;
            };
            match groups.iter_mut().find(|(known, _)| known.span == stmt.span) {
                Some((_, names)) => names.push((depth, span, name)),
                None => groups.push((stmt, vec![(depth, span, name)])),
            }
        }
        for (stmt, mut names) in groups {
            names.sort();
            let StmtKind::Function(function) = &stmt.kind else {
                continue;
            };
            let mut listed: Vec<&Name> = Vec::new();
            for (_, _, name) in &names {
                if !listed.contains(&name) {
                    listed.push(name);
                }
            }
            let fix = self.global_fix(function, &listed);
            let spans: Vec<Span> = names.iter().map(|(_, span, _)| *span).collect();
            let all = self.errors.iter_mut().chain(&mut self.lasting);
            let open = all.filter(|e| e.code == Code::ReadonlyGlobal && spans.contains(&e.span));
            open.for_each(|error| error.fix = Some(fix.clone()));
        }
    }

    pub(crate) fn none_at_end(&self, id: FuncId, result: &Type) -> Option<Fix> {
        let func = self.func(id);
        let body = &func.decl.filter(|_| func.scope.in_program())?.body;
        let sources = self.input.sources;
        let (first, last) = body.first().zip(body.last())?;
        let indent = sources.indent(first.span).filter(|_| result.members().contains(&Type::None))?;
        let edit = Edit { span: sources.line_end(last.span), text: format!("\n{indent}return None") };
        Some(Fix::safe("write `return None` as its last line", vec![edit]))
    }

    fn global_fix(&self, function: &ast::Function, names: &[&Name]) -> Fix {
        let (exprs, sources) = (&self.units[PROGRAM].module.exprs, self.input.sources);
        let all = names.iter().map(|name| name.to_string()).collect::<Vec<_>>().join(", ");
        let is_text = |stmt: &Stmt| match &stmt.kind {
            StmtKind::Expr(id) => matches!(exprs[*id].kind, ExprKind::Literal(Literal::Str(_))),
            _ => false,
        };
        let listed = function.body.iter().position(|stmt| matches!(stmt.kind, StmtKind::Global(_)));
        let is_read = |at: usize| {
            let mut found = false;
            each_expr(exprs, &function.body[..at], &mut |id| {
                found |= exprs[id].name().is_some_and(|name| names.contains(&name));
            });
            found
        };
        let title = format!("declare `global {all}` in it");
        let edit = match listed.filter(|at| !is_read(*at)) {
            Some(at) => Some(Edit { span: function.body[at].span.at_end(), text: format!(", {all}") }),
            None => function.body.iter().find(|stmt| !is_text(stmt)).map(|first| {
                let after =
                    sources.indent(first.span).map_or("; ".to_owned(), |indent| format!("\n{indent}"));
                Edit { span: first.span.at_start(), text: format!("global {all}{after}") }
            }),
        };
        edit.map_or_else(|| Fix::help(title.clone()), |edit| Fix::safe(title.clone(), vec![edit]))
    }
}
