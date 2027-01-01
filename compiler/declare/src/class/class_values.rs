use types::Type;
use types::syntax::diagnostics::{Code, Edit, Fix};
use types::syntax::{self as ast, ExprId, ExprKind, Literal, Name, Stmt, StmtKind};

use crate::class::bases::Decl;
use crate::func::funcs::has;
use crate::world::{PROGRAM, World};

#[derive(Clone, Copy, PartialEq, Eq)]
enum What {
    Constant,
    Field,
    Method,
    Property,
}

impl What {
    fn shown(self) -> &'static str {
        match self {
            Self::Constant => "class constant",
            Self::Field => "field",
            Self::Method => "method",
            Self::Property => "property",
        }
    }
}

fn plain_kind(exprs: &ast::Exprs, value: ExprId) -> Option<Type> {
    match &exprs[value].kind {
        ExprKind::Literal(Literal::Int(_)) => Some(Type::Int),
        ExprKind::Literal(Literal::Str(_)) => Some(Type::Str),
        ExprKind::Literal(Literal::Bool(_)) => Some(Type::Bool),
        ExprKind::Literal(Literal::Float(_)) => Some(Type::Float),
        _ => None,
    }
}

fn given(stmt: &Stmt) -> Option<(ExprId, Option<ExprId>, ExprId)> {
    match &stmt.kind {
        StmtKind::Assign(all, value) => Some((*all.first()?, None, *value)),
        StmtKind::Annotated { target, annotation, value } => Some((*target, Some(*annotation), (*value)?)),
        _ => None,
    }
}

fn holds(wanted: &Type, got: &Type) -> bool {
    wanted == got || wanted.is_unknown() || (*wanted == Type::Float && *got == Type::Int)
}

fn is_empty_tuple(kind: &ExprKind) -> bool {
    matches!(kind, ExprKind::Tuple(all) if all.is_empty())
}

impl<'a> World<'a> {
    fn member_in<'b>(&self, of: &Decl<'b>, stmt: &'b Stmt) -> Option<(&'b Name, What)> {
        let named = |id: ExprId| of.exprs[id].name();
        match &stmt.kind {
            StmtKind::Function(method) => {
                let is_property = has(of.exprs, &method.decorators, "property");
                let is_plain = method.decorators.is_empty() || is_property;
                let what = if is_property { What::Property } else { What::Method };
                is_plain.then_some((&method.name, what))
            }
            StmtKind::Annotated { target, annotation, value } => {
                let is_field = !self.is_shared_value(0, *annotation) && (of.is_data() || value.is_none());
                Some((named(*target)?, if is_field { What::Field } else { What::Constant }))
            }
            StmtKind::Assign(all, _) => Some((named(*all.first()?)?, What::Constant)),
            _ => None,
        }
    }

    fn above(&self, of: &Decl) -> Vec<Decl<'a>> {
        let lineage =
            self.lineage(of.at).into_iter().filter(|at| *at != of.at && *at < self.classes_of(PROGRAM));
        let exprs = &self.units[PROGRAM].module.exprs;
        lineage
            .map(|at| Decl {
                at,
                decl: self.class_decls[at].decl,
                exprs,
                header: self.units[PROGRAM].found.classes[at].1,
            })
            .collect()
    }

    pub(super) fn told_conflicts(&mut self, of: &Decl) {
        if self.is_members(of.at) || self.is_keyed(of.at) || has(of.exprs, &of.decl.bases, "NamedTuple") {
            return;
        }
        let above = self.above(of);
        for (at, stmt) in of.decl.body.iter().enumerate() {
            let Some((name, what)) = self.member_in(of, stmt).filter(|(name, _)| !name.starts_with("__"))
            else {
                continue;
            };
            if self.is_taken(of, (at, stmt), (name, what)) {
                self.told_taken(of, stmt, (name, what));
            } else if let Some((base, other)) =
                above.iter().find_map(|base| self.other_kind(base, name, what))
            {
                let text = format!("`{}.{name}` is also a {} of `{base}`", of.decl.name, other.shown());
                self.error_with(Code::NameConflict, stmt.span, text, Fix::help("rename one"));
            } else if what == What::Constant {
                self.told_constant(of, &above, (name, stmt));
            }
        }
    }

    fn is_taken(&self, of: &Decl, (at, stmt): (usize, &Stmt), (name, what): (&Name, What)) -> bool {
        of.decl.body.iter().enumerate().any(|(other_at, one)| {
            let Some((_, other)) = self.member_in(of, one).filter(|(known, _)| *known == name) else {
                return false;
            };
            let is_before = other_at < at && matches!(other, What::Constant | What::Field);
            one.span != stmt.span
                && match what {
                    What::Constant => is_before || matches!(other, What::Method | What::Property),
                    What::Method => is_before && other == What::Field,
                    _ => false,
                }
        })
    }

    fn told_taken(&mut self, of: &Decl, stmt: &Stmt, (name, what): (&Name, What)) {
        let own = &of.decl.name;
        if what == What::Method {
            let text = format!("`{name}` is already a field of `{own}`");
            self.error_with(Code::NameConflict, stmt.span, text, Fix::help("choose another method name"));
        } else {
            self.error(Code::NameConflict, stmt.span, format!("`{own}` already has `{name}`"));
        }
    }

    fn other_kind(&self, base: &Decl<'a>, name: &Name, what: What) -> Option<(Name, What)> {
        let mut all = base.decl.body.iter().filter_map(|stmt| self.member_in(base, stmt));
        let known = all.find(|(known, _)| *known == name).map(|(_, known)| known);
        let stored = || self.stored_by(base.at).contains(name).then_some(What::Field);
        let known = known.or_else(stored)?;
        let is_apart = matches!(
            (what, known),
            (What::Constant, What::Field | What::Method) | (What::Field, What::Constant)
        );
        is_apart.then(|| (base.decl.name.clone(), known))
    }

    fn told_constant(&mut self, of: &Decl, above: &[Decl<'a>], (name, stmt): (&Name, &Stmt)) {
        let Some((target, annotation, value)) = given(stmt) else { return };
        let kind = &of.exprs[value].kind;
        let is_bare = |is: bool| annotation.is_none() && is;
        if is_bare(is_empty_tuple(kind)) && **name != *"__slots__" {
            let text = "an empty tuple has no type to infer";
            let fix = Fix::help("write `NAME: ClassVar[tuple[int, ...]] = ()`");
            self.error_with(Code::MissingAnnotation, stmt.span, text, fix);
        } else if is_bare(matches!(kind, ExprKind::Literal(Literal::None)))
            && !self.is_typed_above(above, name)
        {
            self.told_none(of, target, name);
        } else if let Some(got) = plain_kind(of.exprs, value) {
            let wanted = match annotation {
                Some(annotation) => self.told_kind(of.exprs, annotation),
                None => above.iter().find_map(|base| self.kind_above(base, name)),
            };
            if let Some(wanted) = wanted.filter(|wanted| !holds(wanted, &got)) {
                let text = format!("`{}.{name}` must return {wanted}, got {got}", of.decl.name);
                self.error(Code::InvalidReturnType, of.exprs[value].span, text);
            }
        }
    }

    fn told_none(&mut self, of: &Decl, target: ExprId, name: &Name) {
        let own = &of.decl.name;
        let span = of.exprs[target].span;
        let text = format!("`{own}.{name}` starts as None, so its type must say what else it holds");
        let fix = if let Some(held) = self.held_below(of, name) {
            let edit = Edit { span: span.at_end(), text: format!(": {held}") };
            Fix::safe(format!("write the type of what it holds: `: {held}`"), vec![edit])
        } else {
            let sample = format!("`{own}.{name}: int | None = None`");
            Fix::help(format!("write the type of that value before `| None`, as {sample}"))
        };
        self.error_with(Code::MissingAnnotation, span, text, fix);
    }

    fn told_kind(&self, exprs: &ast::Exprs, annotation: ExprId) -> Option<Type> {
        let ExprKind::Subscript(_, inside) = &exprs[annotation].kind else { return None };
        match &**exprs[*inside].name()? {
            "int" => Some(Type::Int),
            "str" => Some(Type::Str),
            "bool" => Some(Type::Bool),
            "float" => Some(Type::Float),
            _ => None,
        }
    }

    fn constants_in<'b>(
        &self,
        base: &'b Decl<'a>,
        name: &'b Name,
    ) -> impl Iterator<Item = (Option<ExprId>, ExprId)> + use<'a, 'b> {
        let exprs = base.exprs;
        let all = base.decl.body.iter().filter_map(given);
        all.filter(move |(target, ..)| exprs[*target].name() == Some(name))
            .map(|(_, told, value)| (told, value))
    }

    fn kind_above(&self, base: &Decl<'a>, name: &Name) -> Option<Type> {
        let (told, value) = self.constants_in(base, name).next()?;
        match told {
            Some(told) => Some(self.told_kind(base.exprs, told).unwrap_or(Type::Unknown)),
            None => Some(plain_kind(base.exprs, value).unwrap_or(Type::Unknown)),
        }
    }

    fn is_typed_above(&self, above: &[Decl<'a>], name: &Name) -> bool {
        let is_property = |base: &Decl<'a>| {
            base.decl.body.iter().any(
                |stmt| matches!(self.member_in(base, stmt), Some((known, What::Property)) if known == name),
            )
        };
        above
            .iter()
            .any(|base| is_property(base) || self.constants_in(base, name).any(|(told, _)| told.is_some()))
    }

    fn held_below(&self, of: &Decl, name: &Name) -> Option<Type> {
        let exprs = &self.units[PROGRAM].module.exprs;
        (0..self.classes_of(PROGRAM))
            .filter(|at| *at != of.at && self.lineage(*at).contains(&of.at))
            .find_map(|at| {
                let base = Decl { at, decl: self.class_decls[at].decl, exprs, header: of.header };
                let held = self.constants_in(&base, name).find_map(|(_, value)| plain_kind(exprs, value))?;
                Some(Type::union([held, Type::None]))
            })
    }
}
