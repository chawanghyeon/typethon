use types::syntax::diagnostics::{Code, Fix, large};
use types::syntax::{self as ast, ExprKind as Ast, Literal, Name, StmtKind as Written};
use types::{ClassId, Field, Type};

use crate::class::data::{Data, Rule};
use crate::func::funcs::{Scope, has};
use crate::kind::kinds;
use crate::name::names::classes;
use crate::world::World;

pub struct Keyed {
    pub class: ClassId,
    pub name: Name,
    pub fields: Vec<Field>,
    pub may_lack: Vec<bool>,
}

impl Keyed {
    pub fn at(&self, key: &str) -> Option<usize> {
        self.fields.iter().skip(1).position(|field| *field.name == *key).map(|at| at + 1)
    }

    pub fn known(&self, at: usize) -> Type {
        let kind = &self.fields[at].kind;
        if self.may_lack[at] { kind.without(|one| *one == Type::None) } else { kind.clone() }
    }

    pub fn listed(&self) -> String {
        let names: Vec<String> =
            self.fields.iter().skip(1).map(|field| format!("`{}`", field.name)).collect();
        names.join(", ")
    }
}

impl<'a> World<'a> {
    pub fn is_keyed(&self, decl: usize) -> bool {
        let class = &self.class_decls[decl];
        let exprs = &self.units[class.unit].module.exprs;
        class.decl.bases.iter().any(|base| {
            matches!(&exprs[*base].kind, Ast::Name(name) if self.special(class.unit, name).as_deref() == Some("TypedDict"))
                || self.class_decl(class.unit, *base).is_some_and(|above| above != decl && self.is_keyed(above))
        })
    }

    pub fn copies_keys(&self, name: &str) -> bool {
        self.library_class(classes::TYPED_KEYS).is_some_and(|decl| {
            let class = &self.class_decls[decl];
            let exprs = &self.units[class.unit].module.exprs;
            class.method(name).is_some_and(|(_, func, _)| has(exprs, &func.decorators, "whole"))
        })
    }

    pub fn keyed(&self, of: &Type) -> Option<Keyed> {
        let class = of.class()?;
        let info = &self.infos[large(class.0)];
        info.data.filter(|data| data.is_keyed)?;
        let known = &self.classes[class];
        Some(Keyed {
            class,
            name: known.name.clone(),
            fields: known.fields.clone(),
            may_lack: info.rules.iter().map(|rule| rule.may_lack).collect(),
        })
    }

    pub(super) fn shape_keys(&mut self, id: ClassId, scope: &Scope, decl: &'a ast::Class) {
        self.infos[large(id.0)].data =
            Some(Data { equals: true, shows: true, is_keyed: true, ..Data::default() });
        let exprs = &self.units[scope.unit].module.exprs;
        let order = Rule { is_inner: true, ..Rule::new(exprs, scope.unit, None, false).beside() };
        self.field(id, &Name::from(""), Type::Str, order);
        for base in &decl.bases {
            if let Some(above) = self.class_above(scope, *base) {
                self.mixed_in(id, above);
            }
        }
        let is_total = |word: &ast::Keyword| {
            word.name.as_deref() == Some("total")
                && matches!(exprs[word.value].kind, Ast::Literal(Literal::Bool(false)))
        };
        let may_lack = decl.keywords.iter().any(is_total);
        for stmt in &decl.body {
            if let Written::Annotated { target, annotation, value: None } = &stmt.kind
                && let Ast::Name(name) = &exprs[*target].kind
            {
                self.shape_key(id, scope, (name, *annotation, may_lack));
            }
        }
    }

    fn shape_key(
        &mut self,
        id: ClassId,
        scope: &Scope,
        (name, written, may_lack): (&Name, ast::ExprId, bool),
    ) {
        let exprs = &self.units[scope.unit].module.exprs;
        let marked = match &exprs[written].kind {
            Ast::Subscript(of, inside) => match &exprs[*of].kind {
                Ast::Name(mark) => self.special(scope.unit, mark).map(|mark| (mark, *inside)),
                _ => None,
            },
            _ => None,
        };
        let (annotation, may_lack) = match marked {
            Some((mark, inside)) if &*mark == "NotRequired" => (inside, true),
            Some((mark, inside)) if &*mark == "Required" => (inside, false),
            _ => (written, may_lack),
        };
        let kind = kinds::annotated(self, scope, annotation).unwrap_or(Type::Unknown);
        if may_lack && kind.members().contains(&Type::None) {
            let text = format!(
                "the key `{name}` may be missing and may hold None, which a missing key cannot tell from None"
            );
            let fix = Fix::help("make the key required, or leave None out of its type");
            self.error_with(Code::InvalidClassDefinition, exprs[written].span, text, fix);
        }
        let kind = if may_lack && !kind.is_unknown() { Type::union([kind, Type::None]) } else { kind };
        let rule = Rule { may_lack, is_inner: true, ..Rule::new(exprs, scope.unit, None, false) };
        self.field(id, name, kind, rule);
    }
}
