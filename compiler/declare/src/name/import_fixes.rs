use std::collections::{BTreeMap, BTreeSet};
use types::syntax::diagnostics::{Edit, Fix, Span, small};
use types::syntax::{self as ast, ExprId, ExprKind as Ast, Import, ImportName, Name, StmtKind as Written};

use crate::read::flow::{each_expr, each_stmt};
use crate::read::given::stored_here;
use crate::world::{PROGRAM, World};

const CAST: &str = "cast";

const LEFT_OUT: &str =
    "leave out `cast`: it gives the value as it is, and the compiler checks the type where it is used";

struct Claims<'w> {
    world: &'w World<'w>,
    exprs: &'w ast::Exprs,
    edits: Vec<Edit>,
    told: BTreeSet<ExprId>,
}

impl Claims<'_> {
    fn claim(&self, id: ExprId) -> Option<(ExprId, ExprId)> {
        let Ast::Call(call) = &self.exprs[id].kind else { return None };
        let is_cast = self.exprs[call.callee].name().is_some_and(|name| **name == *CAST);
        let [of, value] = call.args[..] else { return None };
        (is_cast && call.keywords.is_empty()).then_some((of, value))
    }

    fn value(&self, id: ExprId) -> String {
        let text = self.world.text(0, id).to_owned();
        if text.contains('\n') { format!("({text})") } else { text }
    }

    fn taken_out(&mut self, id: ExprId, value: ExprId) {
        self.edits.push(Edit { span: self.exprs[id].span, text: self.value(value) });
        self.told.insert(id);
    }

    fn of_function(&mut self, body: &[ast::Stmt], (gives, params): (bool, &BTreeSet<Name>)) {
        let mut times: BTreeMap<Name, usize> = BTreeMap::new();
        each_stmt(body, &mut |stmt| {
            stored_here(self.exprs, stmt).into_iter().for_each(|name| *times.entry(name).or_default() += 1);
        });
        each_stmt(body, &mut |stmt| match &stmt.kind {
            Written::Return(Some(id)) if gives => {
                if let Some((_, value)) = self.claim(*id) {
                    self.taken_out(*id, value);
                }
            }
            Written::Annotated { value: Some(id), .. } => {
                if let Some((_, value)) = self.claim(*id) {
                    self.taken_out(*id, value);
                }
            }
            Written::Assign(targets, id) => {
                let target = targets.first().filter(|_| targets.len() == 1);
                let name = target.and_then(|target| self.exprs[*target].name());
                let is_once = name.is_some_and(|name| times.get(name) == Some(&1) && !params.contains(name));
                if let (Some((of, value)), Some(target), true) = (self.claim(*id), target, is_once) {
                    self.taken_out(*id, value);
                    let text = format!(": {}", self.world.text(0, of));
                    self.edits.push(Edit { span: self.exprs[*target].span.at_end(), text });
                }
            }
            _ => {}
        });
    }

    fn rest(&mut self, body: &[ast::Stmt]) -> bool {
        let mut left = Vec::new();
        each_expr(self.exprs, body, &mut |id| {
            left.extend(self.claim(id).filter(|_| !self.told.contains(&id)).map(|(_, value)| (id, value)));
        });
        for (id, value) in &left {
            let text = self.value(*value);
            let is_single = matches!(
                self.exprs[*value].kind,
                Ast::Name(_) | Ast::Attribute(..) | Ast::Subscript(..) | Ast::Call(_) | Ast::Literal(_)
            );
            let text = if is_single || text.starts_with('(') { text } else { format!("({text})") };
            self.edits.push(Edit { span: self.exprs[*id].span, text });
            self.told.insert(*id);
        }
        !left.is_empty()
    }
}

fn bodies<'b>(body: &'b [ast::Stmt], found: &mut Vec<&'b ast::Function>) {
    each_stmt(body, &mut |stmt| match &stmt.kind {
        Written::Function(function) => {
            found.push(function);
            bodies(&function.body, found);
        }
        Written::Class(class) => bodies(&class.body, found),
        _ => {}
    });
}

impl World<'_> {
    fn without_names(&self, (import, span): (&Import, Span), gone: &[&ImportName]) -> Edit {
        let kept = import.names.iter().filter(|one| gone.iter().all(|other| other.name != one.name));
        let kept: Vec<&str> = kept.map(|one| self.input.sources.text(one.span)).collect();
        if let (false, Some(from)) = (kept.is_empty(), &import.from) {
            return Edit { span, text: format!("from {from} import {}", kept.join(", ")) };
        }
        let after = self.input.sources.text(Span { start: span.end, end: span.end + 1, ..span });
        let end = span.end + small(after.len().min(usize::from(after == "\n")));
        Edit { span: Span { end, ..span }, text: String::new() }
    }

    pub(super) fn renamed_names(
        &self,
        import: (&Import, Span),
        renamed: &[(&ImportName, String, Option<&str>)],
    ) -> Option<Fix> {
        let (_, shown, _) = renamed.first()?;
        let text = format!("write `{shown}`");
        let gone: Vec<&ImportName> = renamed.iter().map(|(one, ..)| *one).collect();
        let mut edits = vec![self.without_names(import, &gone)];
        for (one, shown, builtin) in renamed {
            let Some(builtin) = builtin else {
                edits.extend(self.import_edit(0, shown));
                continue;
            };
            let bound = one.bound.as_ref().unwrap_or(&one.name);
            let uses = self.units[PROGRAM].module.exprs.iter().filter(|expr| expr.name() == Some(bound));
            edits.extend(uses.map(|expr| Edit { span: expr.span, text: (*builtin).to_owned() }));
        }
        Some(Fix::safe(text, edits))
    }

    pub(super) fn without_casts(&self, import: (&Import, Span)) -> Option<Fix> {
        let gone = import.0.names.iter().find(|one| &*one.name == CAST && one.bound.is_none())?;
        let module = self.units[PROGRAM].module;
        let mut claims =
            Claims { world: self, exprs: &module.exprs, edits: Vec::new(), told: BTreeSet::new() };
        claims.of_function(&module.body, (false, &BTreeSet::new()));
        let mut functions = Vec::new();
        bodies(&module.body, &mut functions);
        for function in functions {
            let params = function.params.iter().map(|param| param.name.clone()).collect();
            claims.of_function(&function.body, (function.result.is_some(), &params));
        }
        let mut is_sure = true;
        for body in functions_and_module(&module.body) {
            is_sure &= !claims.rest(body);
        }
        let uses = module.exprs.iter().filter(|expr| expr.name().is_some_and(|name| **name == *CAST));
        if uses.count() != claims.told.len() {
            return None;
        }
        claims.edits.push(self.without_names(import, &[gone]));
        let edits = claims.edits;
        Some(if is_sure { Fix::safe(LEFT_OUT, edits) } else { Fix::unsafe_one(LEFT_OUT, edits) })
    }
}

fn functions_and_module(body: &[ast::Stmt]) -> Vec<&[ast::Stmt]> {
    let mut functions = Vec::new();
    bodies(body, &mut functions);
    std::iter::once(body).chain(functions.into_iter().map(|one| &one.body[..])).collect()
}
