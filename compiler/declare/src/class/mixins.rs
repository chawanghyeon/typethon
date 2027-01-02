use types::syntax::diagnostics::{Code, Fix, Span, large, small};
use types::syntax::{self as ast, ExprKind as Ast, Name};
use types::{ClassId, Field, Type};

use crate::class::data::Data;
use crate::class::protocols::PARTS;
use crate::func::funcs::Scope;
use crate::kind::kinds::annotated;
use crate::world::{World, in_program};

impl World<'_> {
    fn mixin_of(&self, decl: usize, base: ast::ExprId) -> Option<usize> {
        let unit = self.class_decls[decl].unit;
        let exprs = &self.units[unit].module.exprs;
        let head = match &exprs[base].kind {
            Ast::Subscript(head, _) if in_program(unit) => *head,
            _ => return None,
        };
        let name = self.special(unit, exprs[head].name()?)?;
        PARTS.iter().find(|(known, _)| *known == &*name)?;
        let lent = self.library_class(&format!("{name}Lent")).filter(|_| self.lends_items(decl));
        lent.or_else(|| self.library_class(&format!("{name}Parts")))
    }

    pub(super) fn shape_base(&mut self, id: ClassId, scope: &Scope, bases: &[ast::ExprId]) {
        let mut above: Vec<ClassId> =
            bases.iter().filter_map(|base| self.class_above(scope, *base)).collect();
        let Some(first) = self.holder_of(id, &above) else {
            return;
        };
        let info = &self.infos[large(first.0)];
        let (rules, data) = (info.rules.clone(), info.data);
        let is_apart = self.is_apart_from(self.infos[large(id.0)].decl);
        self.infos[large(id.0)].apart = is_apart.then_some(first);
        self.classes.0[large(id.0)].base = (!is_apart).then_some(first);
        self.classes.0[large(id.0)].fields = self.classes[first].fields.clone();
        let info = &mut self.infos[large(id.0)];
        (info.rules, info.data) = (rules, data);
        above.retain(|one| *one != first);
        let direct = self.classes.lines_above(first);
        for one in above.iter().rev() {
            for line in self.classes.lines_above(*one).into_iter().filter(|line| !direct.contains(line)) {
                self.classes.0[large(line.0)].is_mixed = true;
            }
            self.mixed_in(id, *one);
        }
        self.classes.0[large(id.0)].mixes = above;
    }

    fn other_field(&self, class: ClassId) -> Option<(ClassId, usize, Type)> {
        let fields = &self.classes[class].fields;
        let is_known = |kind: &Type| !kind.is_unknown();
        self.classes.lines_above(class).into_iter().skip(1).find_map(|above| {
            let theirs = self.classes[above].fields.iter();
            let found = theirs.filter(|one| is_known(&one.kind)).find_map(|one| {
                let at = fields.iter().position(|field| field.name == one.name)?;
                (is_known(&fields[at].kind) && fields[at].kind != one.kind).then(|| (at, one.kind.clone()))
            });
            found.map(|(at, kind)| (above, at, kind))
        })
    }

    pub(crate) fn told_other_fields(&mut self) {
        for at in 0..self.infos.len() {
            let class = ClassId(small(at));
            let decl = self.infos[at].decl;
            if !self.class_decls[decl].in_program() {
                continue;
            }
            let Some((above, field, wanted)) = self.other_field(class) else {
                continue;
            };
            let Field { name, kind } = self.classes[class].fields[field].clone();
            let [own, base] = [class, above].map(|id| self.infos[large(id.0)].shown.clone());
            let text = format!(
                "`{name}` of `{own}` is {kind}, but `{base}.{name}` is {wanted}, and a `{own}` stands in for a `{base}`"
            );
            let help = Fix::help("give both one type, or give one of them another name");
            let Some(span) = self.field_span(decl, &name) else { continue };
            self.error_with(Code::InvalidClassDefinition, span, text, help);
        }
    }

    fn field_span(&self, decl: usize, name: &Name) -> Option<Span> {
        let class = &self.class_decls[decl];
        let exprs = &self.units[class.unit].module.exprs;
        let written = class.decl.body.iter().find_map(|stmt| match &stmt.kind {
            ast::StmtKind::Annotated { target, .. } => {
                exprs[*target].name().filter(|known| *known == name).map(|_| stmt.span)
            }
            _ => None,
        });
        let bases = class.decl.bases.first().map(|base| exprs[*base].span);
        written.or(bases)
    }

    pub fn is_data_class(&self, decl: usize) -> bool {
        let class = &self.class_decls[decl];
        Data::of(&self.units[class.unit].module.exprs, class.decl).is_some()
    }

    fn holder_of(&self, id: ClassId, above: &[ClassId]) -> Option<ClassId> {
        let decl = |one: ClassId| self.infos[large(one.0)].decl;
        let holds = |one: &&ClassId| !self.classes[**one].fields.is_empty();
        let builds = |one: &&ClassId| holds(one) || self.find_method(**one, "__init__").is_some();
        let found = if self.is_error_class(decl(id)) {
            above.iter().find(|one| self.is_error_class(decl(**one)))
        } else if self.is_data_class(decl(id)) {
            above.iter().rev().find(holds)
        } else {
            above.iter().find(builds)
        };
        found.or(above.first()).copied()
    }

    pub(super) fn mixed_in(&mut self, id: ClassId, above: ClassId) {
        let info = &self.infos[large(above.0)];
        let (rules, is_data) = (info.rules.clone(), info.data.is_some_and(|data| !data.is_keyed));
        for (field, rule) in self.classes[above].fields.clone().into_iter().zip(rules) {
            let is_known = self.classes[id].fields.iter().any(|known| known.name == field.name);
            if !is_known || (is_data && rule.is_given) {
                self.field(id, &field.name, field.kind, rule);
            }
        }
    }

    pub fn lineage(&self, decl: usize) -> Vec<usize> {
        let class = &self.class_decls[decl];
        let mut found = vec![decl];
        for base in &class.decl.bases {
            if let Some(base) = self.class_decl(class.unit, *base).filter(|base| *base != decl) {
                let above = self.lineage(base);
                found.retain(|one| !above.contains(one));
                found.extend(above);
            } else if let Some(mixin) = self.mixin_of(decl, *base) {
                found.extend(
                    self.lineage(mixin).into_iter().filter(|one| !found.contains(one)).collect::<Vec<_>>(),
                );
            }
        }
        found
    }

    fn lends_items(&self, decl: usize) -> bool {
        let class = &self.class_decls[decl];
        let exprs = &self.units[class.unit].module.exprs;
        let result = class.method("__getitem__").and_then(|(_, made, _)| made.result);
        let head = result.and_then(|id| match &exprs[id].kind {
            Ast::Subscript(head, _) => exprs[*head].name(),
            _ => None,
        });
        head.is_some_and(|name| &**name == "borrow")
    }

    pub fn takes_part(&self, of: &Type, name: &str) -> bool {
        let own = of.class().map(|class| self.lineage(self.infos[large(class.0)].decl));
        let part = self.library_class(&format!("{name}Parts"));
        part.is_some_and(|part| own.is_some_and(|own| own.contains(&part)))
    }

    fn mixed_at(&self, owner: ClassId, home: usize) -> Option<(usize, ast::ExprId)> {
        let own = self.lineage(self.infos[large(owner.0)].decl);
        own.into_iter().find_map(|decl| {
            let class = &self.class_decls[decl];
            let mut bases = class.decl.bases.iter();
            let holds = |base: &&ast::ExprId| {
                self.mixin_of(decl, **base).is_some_and(|mixin| self.lineage(mixin).contains(&home))
            };
            bases.find(holds).map(|base| (decl, *base))
        })
    }

    pub fn scope_for(&mut self, owner: ClassId, home: usize) -> Scope {
        let scope = self.scope_of(owner, home);
        let Some((decl, base)) = self.mixed_at(owner, home) else {
            return scope;
        };
        let outer = self.scope_of(owner, decl);
        let exprs = &self.units[outer.unit].module.exprs;
        let args = match &exprs[base].kind {
            Ast::Subscript(_, inside) => match &exprs[*inside].kind {
                Ast::Tuple(all) => all.clone(),
                _ => vec![*inside],
            },
            _ => Vec::new(),
        };
        let kinds = args.into_iter().map(|arg| annotated(self, &outer, arg).unwrap_or(Type::Unknown));
        let kinds: Vec<Type> = kinds.collect();
        Scope { vars: self.class_vars(home).into_iter().zip(kinds).collect(), ..scope }
    }
}
