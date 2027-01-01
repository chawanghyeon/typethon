use types::syntax::diagnostics::{Code, Edit, Fix, Span, large};
use types::syntax::{self as ast, ExprKind as Ast, Literal, Name, StmtKind as Written};
use types::{ClassId, ExprId, ExprKind, Field, StmtKind, Type};

use crate::context::FnCx;
use crate::data::{Data, Rule};
use crate::funcs::{Scope, has};
use crate::kinds;
use crate::names::{Helper, classes, functions};
use crate::near::near;
use crate::sources::{Gives, wrapped};
use crate::world::World;
use crate::{Checked, Failed};

pub(crate) struct Keyed {
    pub(crate) class: ClassId,
    pub(crate) name: Name,
    pub(crate) fields: Vec<Field>,
    pub(crate) may_lack: Vec<bool>,
}

impl Keyed {
    pub(crate) fn at(&self, key: &str) -> Option<usize> {
        self.fields.iter().skip(1).position(|field| *field.name == *key).map(|at| at + 1)
    }

    pub(crate) fn known(&self, at: usize) -> Type {
        let kind = &self.fields[at].kind;
        if self.may_lack[at] { kind.without(|one| *one == Type::None) } else { kind.clone() }
    }

    fn listed(&self) -> String {
        let names: Vec<String> =
            self.fields.iter().skip(1).map(|field| format!("`{}`", field.name)).collect();
        names.join(", ")
    }
}

impl<'a> World<'a> {
    pub(crate) fn is_keyed(&self, decl: usize) -> bool {
        let class = &self.class_decls[decl];
        let exprs = &self.units[class.unit].module.exprs;
        class.decl.bases.iter().any(|base| {
            matches!(&exprs[*base].kind, Ast::Name(name) if self.special(class.unit, name).as_deref() == Some("TypedDict"))
                || self.class_decl(class.unit, *base).is_some_and(|above| above != decl && self.is_keyed(above))
        })
    }

    pub(crate) fn copies_keys(&self, name: &str) -> bool {
        self.library_class(classes::TYPED_KEYS).is_some_and(|decl| {
            let class = &self.class_decls[decl];
            let exprs = &self.units[class.unit].module.exprs;
            class.method(name).is_some_and(|(_, func, _)| has(exprs, &func.decorators, "whole"))
        })
    }

    pub(crate) fn keyed(&self, of: &Type) -> Option<Keyed> {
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

    pub(crate) fn shape_keys(&mut self, id: ClassId, scope: &Scope, decl: &'a ast::Class) {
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

impl FnCx<'_, '_> {
    pub(crate) fn key_place(&mut self, read: ExprId, keyed: &Keyed, at: usize, span: Span) -> ExprId {
        self.add(ExprKind::Field(read, at), keyed.fields[at].kind.clone(), span)
    }

    pub(crate) fn key_named(&mut self, keyed: &Keyed, key: ast::ExprId, whole: Span) -> Checked<usize> {
        let span = self.exprs[key].span;
        let Some(text) = self.literal_text(key) else {
            let text = format!(
                "the keys of `{}` are strings written in the code, as `m[\"name\"]`, so each access names one field",
                keyed.name
            );
            let fix = Fix::help(
                "to visit every key, loop over `m.items()` where all the values share a type, or read each key by name",
            );
            return self.fail_with(Code::InvalidIndex, whole, text, fix);
        };
        match keyed.at(&text) {
            Some(at) => Ok(at),
            None => {
                let known: Vec<String> =
                    keyed.fields.iter().skip(1).map(|one| one.name.to_string()).collect();
                let Some(close) = near(&text, &known, (3, 5)) else {
                    let shown = format!("`{}` has no key `{text}`.", keyed.name);
                    let fix = Fix::help(format!("the keys are {}", keyed.listed()));
                    return self.fail_with(Code::InvalidIndex, span, shown, fix);
                };
                let shown = format!("`{}` has no key `{text}`. Did you mean `{close}`?", keyed.name);
                let fix = self.key_instead(&text, &close, span);
                self.fail_with(Code::InvalidIndex, span, shown, fix)
            }
        }
    }

    fn key_instead(&self, key: &str, close: &str, span: Span) -> Fix {
        let written = self.world.input.sources.text(span);
        if key.starts_with("__") && close.ends_with(key) {
            let text = format!(
                "rename `{key}`: in a class Python reads a name that starts with `__` as a name of that class alone"
            );
            return Fix::help(text);
        }
        let edit = Edit { span, text: written.replacen(key, close, 1) };
        Fix::unsafe_one(format!("use the key `{close}`"), vec![edit])
    }

    pub(crate) fn key_read(&mut self, made: ExprId, key: ast::ExprId, span: Span) -> Checked<Option<ExprId>> {
        let Some(keyed) = self.world.keyed(&self.of(made)) else {
            return Ok(None);
        };
        let at = self.key_named(&keyed, key, span)?;
        let place = self.key_place(made, &keyed, at, span);
        let read = self.read(place);
        if keyed.may_lack[at] && self.of(read).members().contains(&Type::None) {
            let name = &keyed.fields[at].name;
            let text = format!("the key `{name}` of `{}` may be missing, so reading it can fail", keyed.name);
            let fix = Fix::help(format!(
                "test `\"{name}\" in` the value first, or read it with `.get(\"{name}\")`"
            ));
            return self.fail_with(Code::InvalidIndex, span, text, fix);
        }
        Ok(Some(self.counted_part(read)))
    }

    pub(crate) fn key_copy(&mut self, (read, at): (ExprId, usize), keyed: &Keyed, span: Span) -> ExprId {
        let part = self.key_place(read, keyed, at, span);
        let part = self.add(ExprKind::Copy(part), keyed.fields[at].kind.clone(), span);
        if keyed.may_lack[at] { self.seen_as(part, keyed.known(at)) } else { part }
    }

    pub(crate) fn key_kept(&mut self, made: ExprId, out: &mut Vec<StmtKind>) -> ExprId {
        if self.spot(made).is_some() {
            return made;
        }
        let (local, read) = self.lent(made);
        out.push(self.starts(local, made));
        read
    }

    fn key_order(
        &mut self,
        read: ExprId,
        (how, key): (Helper, &str),
        keyed: &Keyed,
        span: Span,
    ) -> Checked<StmtKind> {
        let (order, before) = (self.key_place(read, keyed, 0, span), self.key_place(read, keyed, 0, span));
        let key = self.text_literal(key, span);
        let now = self.library(how, vec![before, key], span)?;
        Ok(StmtKind::Store(order, now))
    }

    pub(crate) fn key_put(
        &mut self,
        (read, at): (ExprId, usize),
        value: ExprId,
        keyed: &Keyed,
        span: Span,
    ) -> Checked<Vec<StmtKind>> {
        let place = self.key_place(read, keyed, at, span);
        let known = self.read(place);
        let is_new = keyed.may_lack[at] && self.of(known).members().contains(&Type::None);
        let mut out = Vec::new();
        self.now_holds(place, value);
        out.push(StmtKind::Store(place, value));
        if is_new {
            out.push(self.key_order(read, (functions::KEY_NOTED, &keyed.fields[at].name), keyed, span)?);
        }
        Ok(out)
    }

    pub(crate) fn key_removed(
        &mut self,
        (read, at): (ExprId, usize),
        keyed: &Keyed,
        span: Span,
    ) -> Checked<(ExprId, Vec<StmtKind>)> {
        let name = &keyed.fields[at].name;
        if !keyed.may_lack[at] {
            let text = format!("the key `{name}` of `{}` is required and cannot be removed", keyed.name);
            let fix = Fix::help(format!("write `NotRequired[...]` for `{name}`"));
            return self.fail_with(Code::InvalidIndex, span, text, fix);
        }
        self.changeable(read)?;
        let place = self.key_place(read, keyed, at, span);
        let of = self.of(place);
        let none = self.literal(&Literal::None, span)?;
        let none = self.fitted(none, &of).ok_or(Failed)?;
        let take = self.world.library_for(functions::EXCHANGED, vec![of.clone()])?;
        self.result_of(take, span)?;
        let taken = self.add(ExprKind::Call(take, vec![place, none]), of, span);
        let (local, old) = self.kept(taken);
        self.changed(place);
        let out = vec![
            StmtKind::Set(local, taken),
            self.key_order(read, (functions::KEY_DROPPED, name), keyed, span)?,
        ];
        Ok((old, out))
    }

    pub(crate) fn key_told(&mut self, made: ExprId, how: Helper, span: Span) -> Checked<Option<ExprId>> {
        let Some(keyed) = self.world.keyed(&self.of(made)) else {
            return Ok(None);
        };
        let order = self.key_place(made, &keyed, 0, span);
        self.library(how, vec![order], span).map(Some)
    }

    pub(crate) fn each_key(
        &mut self,
        read: ExprId,
        keyed: &Keyed,
        span: Span,
        mut does: impl FnMut(&mut Self, usize) -> Checked<Vec<StmtKind>>,
    ) -> Checked<Vec<StmtKind>> {
        let keys = self.key_told(read, functions::KEY_LIST, span)?.ok_or(Failed)?;
        let mut source = self.object_source(keys, span)?;
        let Gives::One(item) = source.taken() else {
            return Err(Failed);
        };
        let (local, key) = self.kept(item);
        let mut body = vec![StmtKind::Set(local, item)];
        for at in 1..keyed.fields.len() {
            let name = self.text_literal(&keyed.fields[at].name, span);
            let is = self.compared(ast::Compare::Eq, key, name, span)?;
            let then = does(self, at)?.into_iter().map(|kind| types::Stmt { kind, span }).collect();
            body.push(StmtKind::If(is, then, Vec::new()));
        }
        Ok(wrapped(source.around(Vec::new()), body, span))
    }
}
