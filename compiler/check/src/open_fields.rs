use types::syntax::diagnostics::{Code, Edit, Fix, Span, large};
use types::syntax::{self as ast, ExprKind, Name};
use types::{ClassId, Type};

use crate::context::FnCx;
use crate::data::Rule;
use crate::evidence::passed;
use crate::funcs::Scope;
use crate::kinds;
use crate::signatures::literal_type;
use crate::world::World;

pub(crate) struct OpenField {
    class: ClassId,
    name: Name,
    target: Span,
    param: Option<usize>,
    written: Option<ast::ExprId>,
    seen: Vec<Type>,
}

impl<'a> World<'a> {
    pub(crate) fn open_field(
        &mut self,
        (id, scope): (ClassId, &Scope),
        name: &Name,
        init: &'a ast::Function,
        (target, value): (ast::ExprId, ast::ExprId),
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
        let open = OpenField {
            class: id,
            name: name.clone(),
            target: exprs[target].span,
            written,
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
            let decl = self.infos[large(open.class.0)].decl;
            let is_wrong = open.seen.is_empty() && self.starts_wrong(decl, told);
            if done.contains(&open.target) || self.refused.contains(&decl) || is_wrong {
                continue;
            }
            done.push(open.target);
            let fix = self.field_fix(&open);
            let text = format!("field `self.{}` needs a type annotation", open.name);
            self.error_with(Code::MissingAnnotation, open.target, text, fix);
        }
    }

    fn starts_wrong(&self, decl: usize, told: usize) -> bool {
        let inits = self.lineage(decl).into_iter().filter_map(|decl| {
            self.funcs.iter().find(|func| func.home == Some(decl) && &*func.name == "__init__")?.decl
        });
        inits.filter_map(|init| init.params.first().zip(init.body.last())).any(|(first, last)| {
            let (start, end) = (first.span.start, last.span.end);
            self.errors[..told]
                .iter()
                .any(|one| one.span.file == 0 && start <= one.span.start && one.span.end <= end)
        })
    }

    fn field_fix(&self, open: &OpenField) -> Fix {
        let decl = self.infos[large(open.class.0)].decl;
        let unit = self.class_decls[decl].unit;
        let written = open.written.map(|id| match &self.units[unit].module.exprs[id].kind {
            ExprKind::Subscript(of, inside) if matches!(self.text(unit, *of), "own" | "inout") => {
                self.text(unit, *inside).to_owned()
            }
            _ => self.text(unit, id).to_owned(),
        });
        let init = open.param.and_then(|at| {
            let func = self.funcs.iter().position(|func| {
                func.home == Some(decl) && func.decl.is_some_and(|decl| &*decl.name == "__init__")
            });
            passed(self, func?, at)
        });
        let mut seen = open.seen.clone();
        let is_none = seen.contains(&Type::None);
        seen.retain(|kind| *kind != Type::None);
        let kind = written.or(init).or_else(|| match (seen.as_slice(), is_none) {
            ([], _) => None,
            (all, _) => {
                let none = is_none.then(|| "None".to_owned());
                let all: Vec<String> = all.iter().map(ToString::to_string).chain(none).collect();
                Some(all.join(" | "))
            }
        });
        match kind {
            Some(kind) => {
                let edit = Edit { span: open.target.at_end(), text: format!(": {kind}") };
                Fix::safe(format!("write the type it holds: `: {kind}`"), vec![edit])
            }
            None => {
                let none = if is_none { " | None" } else { "" };
                Fix::help(format!("write its type after the name, as `self.{}: TYPE{none}`", open.name))
            }
        }
    }

    fn field_shows(&mut self, class: ClassId, name: &Name, kind: Type) {
        let is_open = kind.is_unknown() || self.is_open_type(&kind);
        for open in self.open_fields.iter_mut().filter(|open| open.class == class && open.name == *name) {
            if !is_open && !open.seen.contains(&kind) {
                open.seen.push(kind.clone());
            }
        }
    }
}

impl FnCx<'_, '_> {
    fn open_field_at(&mut self, id: ast::ExprId) -> Option<(ClassId, Name)> {
        let ExprKind::Attribute(of, name) = &self.exprs[id].kind else {
            return None;
        };
        let errors = self.world.errors.len();
        let made = self.expr(*of);
        self.world.errors.truncate(errors);
        let class = self.of(made.ok()?).class()?;
        let is_it = |open: &OpenField| open.class == class && open.name == *name;
        self.world.open_fields.iter().any(is_it).then(|| (class, name.clone()))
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
        if self.world.open_fields.is_empty() || self.scope.unit > 0 {
            return;
        }
        let Some((at, class, parts)) = self.part_given(stmt) else {
            return;
        };
        let Some((owner, name)) = self.open_field_at(at) else {
            return;
        };
        let kinds: Vec<Type> = parts.iter().map(|part| self.quiet_type(*part).plain().clone()).collect();
        if kinds.iter().any(Type::is_unknown) {
            return;
        }
        let kind = match self.world.library_class(class) {
            Some(decl) => self.world.class_type(decl, kinds),
            None => kinds.first().cloned().unwrap_or(Type::Unknown),
        };
        self.world.field_shows(owner, &name, kind);
    }
}
