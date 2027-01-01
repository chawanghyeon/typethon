use types::syntax::diagnostics::{Code, Edit, Fix, Span, large};
use types::syntax::{self as ast, ExprKind, Name, Passing};
use types::{ClassId, Type};

use crate::context::FnCx;
use crate::data::Rule;
use crate::evidence::passed;
use crate::funcs::Scope;
use crate::joined_types::packed;
use crate::kinds;
use crate::signatures::literal_type;
use crate::world::World;

#[derive(Clone, Copy, PartialEq, Eq)]
enum Owner {
    Class(ClassId),
    Module(usize),
}

pub(crate) struct OpenField {
    owner: Owner,
    name: Name,
    target: Span,
    param: Option<usize>,
    written: Option<ast::ExprId>,
    passing: Passing,
    is_alone: bool,
    shape: &'static str,
    seen: Vec<Type>,
}

pub(crate) fn sides(
    exprs: &ast::Exprs,
    targets: &[ast::ExprId],
    value: ast::ExprId,
) -> Vec<(ast::ExprId, ast::ExprId, bool)> {
    let mut found = Vec::new();
    for target in targets {
        let parts = match &exprs[*target].kind {
            ExprKind::Tuple(parts) | ExprKind::List(parts) => parts,
            _ => {
                found.push((*target, value, targets.len() == 1));
                continue;
            }
        };
        let values = match &exprs[value].kind {
            ExprKind::Tuple(values) if values.len() == parts.len() => values.clone(),
            _ => parts.clone(),
        };
        found.extend(parts.iter().zip(values).map(|(part, value)| (*part, value, false)));
    }
    found
}

impl<'a> World<'a> {
    pub(crate) fn open_field(
        &mut self,
        (id, scope): (ClassId, &Scope),
        name: &Name,
        init: &'a ast::Function,
        (target, value, is_alone): (ast::ExprId, ast::ExprId, bool),
    ) {
        let exprs = &self.units[scope.unit].module.exprs;
        let (mut param, mut written) = (None, None);
        let shown = match &exprs[value].kind {
            ExprKind::Literal(value) => Some(literal_type(value)),
            ExprKind::Name(given) => {
                param = init.params.iter().position(|param| param.name == *given);
                written = param.and_then(|at| init.params[at].annotation);
                written.and_then(|of| kinds::contract(self, scope, of).ok()).map(|(_, kind)| kind)
            }
            _ => None,
        };
        let is_none = shown == Some(Type::None);
        let passing = param.map_or(Passing::Either, |at| init.params[at].passing);
        let open = OpenField {
            owner: Owner::Class(id),
            name: name.clone(),
            target: exprs[target].span,
            written,
            passing,
            is_alone,
            shape: "TYPE",
            param: param.filter(|_| shown.is_none()),
            seen: shown.iter().cloned().collect(),
        };
        self.open_fields.push(open);
        let rule = Rule::new(exprs, scope.unit, None, false);
        self.field(id, name, shown.filter(|_| !is_none).unwrap_or(Type::Unknown), rule);
    }

    pub(crate) fn told_open_fields(&mut self) {
        let mut done: Vec<Span> = Vec::new();
        let told = self.errors.len();
        for open in std::mem::take(&mut self.open_fields) {
            if done.contains(&open.target) || self.is_told_before(&open, told) {
                continue;
            }
            done.push(open.target);
            let fix = self.field_fix(&open);
            let text = match open.owner {
                Owner::Class(_) => format!("field `self.{}` needs a type annotation", open.name),
                Owner::Module(_) => format!("`{}` needs a type annotation", open.name),
            };
            self.error_with(Code::MissingAnnotation, open.target, text, fix);
        }
    }

    pub(crate) fn open_value(&mut self, at: usize, seen: Vec<Type>) {
        let value = &self.values[at];
        let unit = &self.units[value.unit];
        let written = &unit.found.values[value.at];
        let (target, given) =
            (unit.module.exprs[written.target].span, unit.module.exprs[written.written].span);
        let sources = self.input.sources;
        let between = sources.text(Span { start: target.end, end: given.start.max(target.end), ..target });
        let is_alone = sources.indent(target).is_some() && between.trim() == "=";
        let (owner, name) = (Owner::Module(at), written.name.clone());
        let shape = match sources.text(given) {
            "{}" | "dict()" => "dict[KEY, VALUE]",
            "[]" | "list()" => "list[ITEM]",
            "set()" => "set[ITEM]",
            _ => "TYPE",
        };
        let open = OpenField {
            owner,
            name,
            target,
            param: None,
            written: None,
            passing: Passing::Either,
            is_alone,
            shape,
            seen,
        };
        self.open_fields.push(open);
        self.values[at].kind = Some(Type::Unknown);
    }

    fn starts_wrong(&self, decl: usize, told: usize) -> bool {
        let inits = self.lineage(decl).into_iter().filter_map(|decl| {
            self.funcs.iter().find(|func| func.home == Some(decl) && &*func.name == "__init__")?.decl
        });
        inits.filter_map(|init| init.params.first().zip(init.body.last())).any(|(first, last)| {
            let (start, end) = (first.span.start, last.span.end);
            self.errors[..told]
                .iter()
                .any(|one| one.span.in_program() && start <= one.span.start && one.span.end <= end)
        })
    }

    fn field_fix(&self, open: &OpenField) -> Fix {
        let owner = match open.owner {
            Owner::Class(class) => Some(self.infos[large(class.0)].decl),
            Owner::Module(_) => None,
        };
        let unit = owner.map_or(0, |decl| self.class_decls[decl].unit);
        let written = open.written.map(|id| match &self.units[unit].module.exprs[id].kind {
            ExprKind::Subscript(of, inside) if matches!(self.text(unit, *of), "own" | "inout") => {
                self.text(unit, *inside).to_owned()
            }
            _ => self.text(unit, id).to_owned(),
        });
        let init = open.param.and_then(|at| {
            let func = self.funcs.iter().position(|func| {
                func.home == owner && func.decl.is_some_and(|decl| &*decl.name == "__init__")
            });
            passed(self, func?, at)
        });
        let is_none = open.seen.contains(&Type::None);
        let given = written.or(init).map(|kind| packed(open.passing, kind));
        let kind = given.or_else(|| self.joined_text(&open.seen, true));
        match kind {
            Some(kind) if !open.is_alone => Fix::help(format!(
                "give it a line of its own, as `{}: {kind} = ...`",
                self.input.sources.text(open.target)
            )),
            Some(kind) => {
                let edit = Edit { span: open.target.at_end(), text: format!(": {kind}") };
                let edits = [edit].into_iter().chain(self.type_imports(unit, &kind)).collect();
                Fix::safe(format!("write the type it holds: `: {kind}`"), edits)
            }
            None => {
                let none = if is_none { " | None" } else { "" };
                let (own, shape) = (self.input.sources.text(open.target), open.shape);
                Fix::help(format!("write its type after the name, as `{own}: {shape}{none}`"))
            }
        }
    }

    fn is_told_before(&self, open: &OpenField, told: usize) -> bool {
        let Owner::Class(class) = open.owner else {
            return false;
        };
        let decl = self.infos[large(class.0)].decl;
        self.refused.contains(&decl) || open.seen.is_empty() && self.starts_wrong(decl, told)
    }

    fn field_shows(&mut self, owner: Owner, name: &Name, kind: Type) {
        let is_open = kind.is_unknown() || self.is_open_type(&kind) || self.holds_nothing(&kind);
        for open in self.open_fields.iter_mut().filter(|open| open.owner == owner && open.name == *name) {
            if !is_open && !open.seen.contains(&kind) {
                open.seen.push(kind.clone());
            }
        }
    }
}

impl FnCx<'_, '_> {
    fn open_field_at(&mut self, id: ast::ExprId) -> Option<(Owner, Name)> {
        let (of, name) = match &self.exprs[id].kind {
            ExprKind::Attribute(of, name) => (of, name),
            ExprKind::Name(name) if !self.names.contains_key(name) => {
                return self.module_value(name).map(|at| (Owner::Module(at), name.clone()));
            }
            _ => return None,
        };
        let errors = self.world.errors.len();
        let made = self.expr(*of);
        self.world.errors.truncate(errors);
        let owner = Owner::Class(self.of(made.ok()?).class()?);
        let is_it = |open: &OpenField| open.owner == owner && open.name == *name;
        self.world.open_fields.iter().any(is_it).then(|| (owner, name.clone()))
    }

    fn quiet_type(&mut self, id: ast::ExprId) -> Type {
        let errors = self.world.errors.len();
        let made = self.expr(id);
        self.world.errors.truncate(errors);
        made.map_or(Type::Unknown, |made| self.of(made))
    }

    fn part_called(&self, id: ast::ExprId) -> Option<(ast::ExprId, &'static str, Vec<ast::ExprId>)> {
        let ExprKind::Call(call) = &self.exprs[id].kind else {
            return None;
        };
        let ExprKind::Attribute(of, name) = &self.exprs[call.callee].kind else {
            return None;
        };
        let class = match &**name {
            "append" => "list",
            "add" => "set",
            _ => return None,
        };
        (call.args.len() == 1).then(|| (*of, class, call.args.clone()))
    }

    fn part_given(&self, stmt: &ast::Stmt) -> Option<(ast::ExprId, &'static str, Vec<ast::ExprId>)> {
        match &stmt.kind {
            ast::StmtKind::Assign(targets, value) => match (&targets[..], &self.exprs[targets[0]].kind) {
                ([_], ExprKind::Subscript(of, key)) => Some((*of, "dict", vec![*key, *value])),
                ([target], _) if !self.is_empty_display(*value) => Some((*target, "", vec![*value])),
                _ => None,
            },
            ast::StmtKind::Expr(id) => self.part_called(*id),
            _ => None,
        }
    }

    pub(crate) fn shows_field(&mut self, stmt: &ast::Stmt) {
        if self.world.open_fields.is_empty() || !self.scope.in_program() {
            return;
        }
        let Some((at, class, parts)) = self.part_given(stmt) else {
            return;
        };
        let Some((owner, name)) = self.open_field_at(at) else {
            return;
        };
        let kinds: Vec<Type> = parts.iter().map(|part| self.quiet_type(*part).plain().clone()).collect();
        let is_open = |kind: &Type| kind.is_unknown() || !class.is_empty() && self.world.is_any(kind);
        if kinds.iter().any(is_open) {
            return;
        }
        let kind = match self.world.library_class(class) {
            Some(decl) => self.world.class_type(decl, kinds),
            None => kinds.first().cloned().unwrap_or(Type::Unknown),
        };
        self.world.field_shows(owner, &name, kind);
    }
}
