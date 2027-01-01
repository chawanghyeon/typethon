use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{ExprId, ExprKind as Ast, Exprs, Function, Name, StmtKind as Written};

use crate::class::bases::Decl;
use crate::read::flow::each_expr;
use crate::world::{PROGRAM, World};

struct Read {
    name: Name,
    span: Span,
    is_call: bool,
}

fn named(exprs: &Exprs, id: ExprId, wanted: &str) -> bool {
    matches!(&exprs[id].kind, Ast::Name(name) if **name == *wanted)
}

fn own_class(exprs: &Exprs, id: ExprId, own: &str) -> bool {
    match &exprs[id].kind {
        Ast::Call(call) => {
            named(exprs, call.callee, "type") && call.args.first().is_some_and(|of| named(exprs, *of, own))
        }
        Ast::Attribute(of, name) => &**name == "__class__" && named(exprs, *of, own),
        _ => false,
    }
}

fn starts_base(exprs: &Exprs, method: &Function) -> bool {
    let mut found = false;
    each_expr(exprs, &method.body, &mut |id| {
        if let Ast::Attribute(of, name) = &exprs[id].kind
            && let Ast::Call(call) = &exprs[*of].kind
        {
            found |= &**name == "__init__" && named(exprs, call.callee, "super");
        }
    });
    found
}

fn read(exprs: &Exprs, id: ExprId, own: &str) -> Option<Read> {
    let (part, is_call) = match &exprs[id].kind {
        Ast::Call(call) => (call.callee, true),
        _ => (id, false),
    };
    let Ast::Attribute(of, name) = &exprs[part].kind else {
        return None;
    };
    let is_class = !is_call && &**name == "__name__" && own_class(exprs, *of, own);
    let is_own = is_class || named(exprs, *of, own);
    is_own.then(|| Read { name: name.clone(), span: exprs[id].span, is_call })
}

fn reads(exprs: &Exprs, method: &Function) -> Vec<Read> {
    let Some(own) = method.params.first().map(|param| param.name.clone()) else {
        return Vec::new();
    };
    let mut found = Vec::new();
    each_expr(exprs, &method.body, &mut |id| found.extend(read(exprs, id, &own)));
    let calls: Vec<u32> = found.iter().filter(|read| read.is_call).map(|read| read.span.start).collect();
    found.retain(|read| read.is_call || !calls.contains(&read.span.start));
    found
}

impl World<'_> {
    fn home_of_part(&self, class: usize, name: &str) -> Option<usize> {
        let exprs = &self.units[PROGRAM].module.exprs;
        self.lineage(class).into_iter().find(|at| {
            let decl = &self.class_decls[*at];
            decl.in_program()
                && decl.decl.body.iter().any(|stmt| match &stmt.kind {
                    Written::Function(function) => *function.name == *name,
                    Written::Assign(targets, _) => targets.iter().any(|id| named(exprs, *id, name)),
                    Written::Annotated { target, value: Some(_), .. } => named(exprs, *target, name),
                    _ => false,
                })
        })
    }

    pub(super) fn told_base_part(&mut self, of: &Decl) {
        let starts = of.method("__init__").is_some_and(|(init, _)| starts_base(of.exprs, init));
        let base = self.lineage(of.at).get(1).copied().filter(|at| self.class_decls[*at].in_program());
        let (Some(base), true) = (base, starts) else { return };
        let mut seen = vec![Name::from("__init__")];
        let mut waiting = seen.clone();
        while let Some(name) = waiting.pop() {
            let Some(home) = self.home_of_part(base, &name) else { continue };
            let Some((_, method, ..)) = self.class_decls[home].method(&name) else { continue };
            for read in reads(of.exprs, method) {
                if self.told_part(of, base, &read) || seen.contains(&read.name) {
                    continue;
                }
                seen.push(read.name.clone());
                waiting.push(read.name);
            }
        }
    }

    fn told_part(&mut self, of: &Decl, base: usize, read: &Read) -> bool {
        let (own, above) = (&of.decl.name, self.class_decls[base].decl.name.clone());
        let part = format!("`{above}.__init__` also runs for the `{above}` part of a `{own}`");
        let name = &read.name;
        let (text, help) = if &**name == "__name__" {
            let help = format!("give the name to `{above}.__init__` as an argument");
            (format!("{part}, where CPython gives `{own}`"), help)
        } else {
            if self.home_of_part(of.at, name) == self.home_of_part(base, name) {
                return false;
            }
            let (call, runs) = if read.is_call { ("call", "runs") } else { ("read", "reads") };
            let help = format!("{call} `{name}` in a method other than `__init__`");
            (format!("`{own}` overrides `{name}`, but {part}, where CPython {runs} the override"), help)
        };
        if self.errors.iter().all(|error| error.span != read.span) {
            self.error_with(Code::InvalidClassDefinition, read.span, text, Fix::help(help));
        }
        true
    }
}
