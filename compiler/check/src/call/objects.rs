use std::collections::BTreeSet;

use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, Literal, Many, Name, Passing};
use types::{
    ClassId, ExprId, ExprKind, Field, FuncId, LocalId, Mode, ParamType, Start, Stmt, StmtKind, Type,
};

use crate::call::functions::Aim;
use crate::call::python::Given;
use crate::context::FnCx;
use crate::expr::displays::Step;
use crate::{Checked, Failed};
use declare::func::funcs::{Derive, has};
use declare::func::functions::{Adapt, Target, param};
use declare::name::names::{Helper, functions};

const PAIRED: [&str; 19] = [
    "__eq__",
    "__ne__",
    "__lt__",
    "__le__",
    "__gt__",
    "__ge__",
    "__add__",
    "__sub__",
    "__mul__",
    "__truediv__",
    "__floordiv__",
    "__mod__",
    "__matmul__",
    "__pow__",
    "__and__",
    "__or__",
    "__xor__",
    "__lshift__",
    "__rshift__",
];

const INSIDE: [&str; 3] = ["__init__", "__post_init__", "__init_subclass__"];

#[derive(Clone, Copy)]
pub(crate) enum Sends {
    Whole,
    Part(bool),
}

#[derive(Default)]
pub(super) struct Parts {
    first: Vec<StmtKind>,
    about: Vec<String>,
    given: Vec<ExprId>,
}

impl Parts {
    pub(super) fn tell(&mut self, line: String, part: ExprId) {
        self.about.push(line);
        self.given.push(part);
    }
}

pub(super) struct Shown {
    pub(super) class: ClassId,
    name: Name,
    pub(super) span: Span,
}

fn is_special(name: &str) -> bool {
    name.starts_with("__") && name.ends_with("__")
}

impl FnCx<'_, '_> {
    pub(crate) fn object_type(&self, of: &Type) -> Option<Type> {
        let class = self.world.crosses_as_object(of)?;
        Some(self.world.type_of(class))
    }

    pub(crate) fn object_number(&mut self, class: ClassId, span: Span) -> ExprId {
        let func = self.world.derived(Derive::Offer, &self.world.own_type(class));
        self.add(ExprKind::Call(func, Vec::new()), Type::Int, span)
    }

    pub(crate) fn object_class(&mut self, class: ClassId, span: Span) -> Checked<ExprId> {
        let number = self.object_number(class, span);
        self.library(functions::OUTSIDE_TYPE, vec![number], span)
    }

    pub(crate) fn object_given(&mut self, made: ExprId, sends: Sends) -> Option<ExprId> {
        let (of, span) = (self.object_type(&self.of(made))?, self.tree[made].span);
        let class = of.class()?;
        if self.is_in_family(class) {
            return self.family_given(made, (class, &of), sends);
        }
        let number = self.object_number(class, span);
        let made = self.fitted(made, &of)?;
        let Sends::Part(is_part) = sends else {
            let is_part = self.literal(&Literal::Bool(false), span).ok()?;
            return self.made_by(functions::OUTSIDE_OBJECT, vec![of], vec![made, number, is_part], span);
        };
        let is_part = self.literal(&Literal::Bool(is_part), span).ok()?;
        self.made_by(functions::OUTSIDE_PART, vec![of], vec![made, number, is_part], span)
    }

    pub(crate) fn object_read(&mut self, made: ExprId, of: &Type) -> Option<ExprId> {
        if of.class().is_some_and(|class| self.is_in_family(class)) {
            return self.family_read(made, of);
        }
        let (args, of) = self.object_asked(made, of)?;
        self.made_by(functions::OUTSIDE_READ, vec![of], args, self.tree[made].span)
    }

    pub(crate) fn object_is(&mut self, made: ExprId, of: &Type) -> Option<ExprId> {
        let span = self.tree[made].span;
        let number = self.object_number(self.world.crosses_as_class(of)?, span);
        self.library(functions::OUTSIDE_IS, vec![made, number], span).ok()
    }

    fn object_asked(&mut self, made: ExprId, of: &Type) -> Option<(Vec<ExprId>, Type)> {
        let (of, span) = (self.object_type(of)?, self.tree[made].span);
        let class = of.class()?;
        let number = self.object_number(class, span);
        let name = self.world.classes[class].name.clone();
        let name = self.text_literal(&name, span);
        Some((vec![made, number, name], of))
    }

    pub(super) fn object_lent(
        &mut self,
        made: ExprId,
        (of, mode): (&Type, Mode),
        out: &mut Vec<StmtKind>,
    ) -> Option<ExprId> {
        let span = self.tree[made].span;
        let (mut args, of) = self.object_asked(made, of)?;
        args.insert(2, self.literal(&Literal::Bool(mode == Mode::Change), span).ok()?);
        let held = self.world.held_as(of.class()?);
        let lending = self.made_by(functions::OUTSIDE_LENDING, vec![held.clone()], args, span)?;
        let (local, read) = self.kept(lending);
        out.push(StmtKind::Set(local, lending));
        let fields = &self.world.classes[self.of(read).class()?].fields;
        let at = fields.iter().position(|field| matches!(field.kind, Type::Raw(_)))?;
        let kind = fields[at].kind.clone();
        let items = self.add(ExprKind::Field(read, at), kind, span);
        let zero = self.literal_int(0, span);
        let reads = self.world.library_for(functions::RAW_AT, vec![held.clone()]).ok()?;
        let whole = self.called((reads, false), vec![items, zero], held, span);
        Some(self.seen_as(whole, of))
    }

    pub(super) fn object_params(&mut self, class: ClassId) -> Option<Vec<ParamType>> {
        if let Some(init) = self.world.method(class, "__init__") {
            return self.world.func(init).params.clone();
        }
        let shape = self.world.shape_of(class);
        let mut out = Vec::new();
        for (field, rule) in shape.fields.iter().zip(&shape.rules).filter(|(_, rule)| rule.is_given) {
            let default = rule.has_default().then_some(Start::Literal(Literal::None));
            let passing = if rule.by_name { Passing::Keyword } else { Passing::Either };
            out.push(ParamType { passing, default, ..param(&field.name, field.kind.clone(), Mode::Keep) });
        }
        out.sort_by_key(|one| one.passing == Passing::Keyword);
        Some(out)
    }

    pub(super) fn object_default(&mut self, class: ClassId, name: &Name) -> Checked<Option<ExprId>> {
        if self.world.method(class, "__init__").is_some() {
            return Ok(None);
        }
        let shape = self.world.shape_of(class);
        let at = shape.fields.iter().position(|field| field.name == *name).ok_or(Failed)?;
        self.field_default(class, shape.rules[at], &shape.fields[at].kind).map(Some)
    }

    pub(super) fn object_started(
        &mut self,
        class: ClassId,
        mut args: Vec<ExprId>,
        span: Span,
    ) -> Checked<ExprId> {
        let own = args.remove(0);
        let made = if let Some(init) = self.world.method(class, "__init__") {
            let result = self.result_of(init, span)?;
            self.called((init, false), args, result, span)
        } else {
            let names = self.object_params(class).unwrap_or_default();
            let shape = self.world.shape_of(class);
            let mut parts = vec![None; shape.fields.len()];
            for (one, arg) in names.iter().zip(args) {
                let at = shape.fields.iter().position(|field| field.name == one.name).ok_or(Failed)?;
                parts[at] = Some(arg);
            }
            self.made_of_parts(class, parts, Vec::new(), span)?
        };
        let of = self.world.type_of(class);
        if self.error_goes(&of) {
            let made = self.error_fitted(made)?;
            return self.library(functions::OUTSIDE_ERROR_START, vec![own, made], span);
        }
        let made = self.fitted(made, &of).ok_or(Failed)?;
        let held = self.world.held_as(class);
        let made = self.fitted(made, &held).ok_or(Failed)?;
        let (mut args, _) = self.object_asked(own, &of).ok_or(Failed)?;
        args.insert(2, made);
        self.made_by(functions::OUTSIDE_START, vec![held], args, span).ok_or(Failed)
    }

    pub(super) fn object_field(
        &mut self,
        (at, writes): (usize, bool),
        args: &[ExprId],
        span: Span,
    ) -> Checked<ExprId> {
        let own = *args.first().ok_or(Failed)?;
        let class = self.of(own).class().ok_or(Failed)?;
        let kind = self.world.classes[class].fields[at].kind.clone();
        let place = self.add(ExprKind::Field(own, at), kind, span);
        if !writes {
            return Ok(place);
        }
        let value = *args.get(1).ok_or(Failed)?;
        let done = self.add(ExprKind::Literal(Literal::None), Type::None, span);
        Ok(self.blocked(vec![StmtKind::Store(place, value)], done, span))
    }

    pub(crate) fn offer_body(&mut self, of: &Type, span: Span) -> Checked<Vec<StmtKind>> {
        let class = of.class().ok_or(Failed)?;
        let info = self.world.infos[large(class.0)].decl;
        let name = self.world.class_decls[info].decl.name.clone();
        let shown = Shown { class, name, span };
        let number = self.world.offer_number(class);
        let at = self.literal_int(i64::try_from(number).map_err(|_| Failed)?, span);
        let known = self.library(functions::OUTSIDE_KNOWN, vec![at], span)?;
        if let Some(made) = self.error_known(class, at, span)? {
            let make = vec![Stmt { kind: StmtKind::Expr(made), span }];
            return Ok(vec![StmtKind::If(known, Vec::new(), make), StmtKind::Return(Some(at))]);
        }
        let mut parts = Parts::default();
        let (unit, body) = (self.world.class_decls[info].unit, &self.world.class_decls[info].decl.body);
        if let Some(text) = self.doc_of(unit, body) {
            let text = self.text_literal(&text, span);
            let text = self.library(functions::PACKAGE_OF_STR, vec![text], span)?;
            parts.tell("value __doc__".to_owned(), text);
        }
        let is_error = self.error_goes(&self.world.type_of(class));
        let how = self.object_whole(&shown, &mut parts)?;
        let holder = self.package_type()?;
        let mut about =
            vec![self.world.class_decls[info].decl.own_name().to_string(), shown.name.to_string(), how];
        about.append(&mut parts.about);
        let about = about.iter().map(|line| Step::of(self.text_literal(line, span))).collect();
        let about = self.filled(Many::List, about, vec![Type::Str], span)?;
        let given = self.filled(
            Many::List,
            std::mem::take(&mut parts.given).into_iter().map(Step::of).collect(),
            vec![holder],
            span,
        )?;
        let done = if is_error {
            let way = self.error_way(class, span)?;
            self.library(functions::OUTSIDE_ERROR, vec![at, about, given, way], span)?
        } else {
            let ends = self.object_ends(class, span)?;
            self.library(functions::OUTSIDE_CLASS, vec![at, about, given, ends], span)?
        };
        parts.first.push(StmtKind::Expr(done));
        let make = parts.first.into_iter().map(|kind| Stmt { kind, span }).collect();
        Ok(vec![StmtKind::If(known, Vec::new(), make), StmtKind::Return(Some(at))])
    }

    fn object_whole(&mut self, shown: &Shown, parts: &mut Parts) -> Checked<String> {
        if self.error_whole(shown, parts)? {
            self.object_methods(shown, parts)?;
            return Ok("error".to_owned());
        }
        if let Some(how) = self.value_whole(shown, parts)? {
            self.object_methods(shown, parts)?;
            return Ok(how);
        }
        self.base_told(shown, parts)?;
        self.object_data(shown, parts)?;
        if self.world.abstract_method(shown.class).is_none() {
            self.object_part(shown, ("method", "__init__", Target::Start(shown.class)), parts)?;
        }
        self.object_methods(shown, parts)?;
        self.object_fields(shown, parts)?;
        Ok("class".to_owned())
    }

    fn object_ends(&mut self, class: ClassId, span: Span) -> Checked<ExprId> {
        let whole = self.world.held_as(class);
        let func = self.world.library_for(functions::OUTSIDE_ENDS, vec![whole])?;
        self.closure_of(func, (Type::Int, Type::Int), span)
    }

    pub(super) fn closure_of(
        &mut self,
        func: FuncId,
        (takes, result): (Type, Type),
        span: Span,
    ) -> Checked<ExprId> {
        let of = self.world.callable(types::FuncType { params: vec![(Mode::Read, takes)], result })?;
        let adapt = Adapt { target: Target::Function(func), pointed: Vec::new(), is_outside: false };
        let count = Field { name: "$holders".into(), kind: Type::Int };
        let made = self.world.closure(&of, vec![count], adapt, ("ends".into(), span, self.id))?;
        let parts = vec![self.literal_int(0, span)];
        let made = self.add(ExprKind::Make(parts), made, span);
        Ok(self.add(ExprKind::Into(made), of, span))
    }

    pub(super) fn object_part(
        &mut self,
        shown: &Shown,
        (kind, word, target): (&str, &str, Target),
        parts: &mut Parts,
    ) -> Checked<()> {
        let name = format!("{}.{word}", shown.name);
        let made =
            self.outside_plain(Aim { target, front: Vec::new() }, (&name.as_str().into(), shown.span))?;
        let Some(made) = made else {
            return if word.starts_with('_') && !is_special(word) {
                Ok(())
            } else {
                self.no_part(shown, word)
            };
        };
        let is_bound = kind == "method";
        let made =
            if is_bound { self.library(functions::OUTSIDE_METHOD, vec![made], shown.span)? } else { made };
        parts.tell(format!("{kind} {word}"), made);
        Ok(())
    }

    fn at_class(&mut self, shown: &Shown, (code, text, help): (Code, String, String)) -> Checked<()> {
        let info = self.world.infos[large(shown.class.0)].decl;
        let span = self.world.units[0].found.classes.get(info).map_or(shown.span, |(_, span)| *span);
        self.fail_with(code, span, text, Fix::help(help))
    }

    fn no_part(&mut self, shown: &Shown, word: &str) -> Checked<()> {
        let text = format!(
            "Python cannot be given `{}.{word}` yet, because of a type it takes or gives",
            shown.name
        );
        let help = format!("start its name with `_`, or keep `{}` inside the module", shown.name);
        self.at_class(shown, (Code::InvalidExport, text, help))
    }

    fn no_equality(&mut self, shown: &Shown, field: &Field) -> Checked<()> {
        let text = format!(
            "Python compares `{}` objects by their fields, and `{}` objects compare by identity in CPython",
            shown.name, field.kind
        );
        let help = format!("add `@dataclass` to `{}`, or write `@dataclass(eq=False)` here", field.kind);
        self.at_class(shown, (Code::UnsupportedOperator, text, help))
    }

    fn object_data(&mut self, shown: &Shown, parts: &mut Parts) -> Checked<()> {
        let own = self.world.own_type(shown.class);
        let Some((data, _)) = self.data_of(&own) else {
            return Ok(());
        };
        let none = self.library(functions::PACKAGE_OF_NONE, Vec::new(), shown.span)?;
        parts.tell(format!("data {}", if data.is_frozen { "frozen" } else { "open" }), none);
        let whole = self.world.type_of(shown.class);
        let fields = self.world.classes[shown.class].fields.clone();
        let apart = fields.iter().find(|field| {
            let class = field.kind.class().filter(|class| self.is_own(*class));
            class.is_some_and(|class| !self.world.is_comparable(class))
        });
        if let Some(field) =
            apart.filter(|_| data.equals && self.world.find_method(shown.class, "__eq__").is_none())
        {
            return self.no_equality(shown, field);
        }
        let is_shown = data.shows && self.world.unshown(&own, false, &mut BTreeSet::new()).is_none();
        let known: [(bool, &str, &str, Helper); 5] = [
            (is_shown, "method", "__repr__", functions::OUTSIDE_REPR),
            (data.equals, "same", "__eq__", functions::OUTSIDE_SAME),
            (data.orders, "same", "__lt__", functions::OUTSIDE_LESS),
            (data.orders, "same", "__le__", functions::OUTSIDE_MOST),
            (self.is_frozen_key(&own), "method", "__hash__", functions::OUTSIDE_HASH),
        ];
        for (has, kind, word, helper) in known {
            if has && self.world.find_method(shown.class, word).is_none() {
                let func = self.world.library_for(helper, vec![whole.clone()])?;
                self.object_part(shown, (kind, word, Target::Function(func)), parts)?;
            }
        }
        Ok(())
    }

    fn object_methods(&mut self, shown: &Shown, parts: &mut Parts) -> Checked<()> {
        for name in self.world.own_methods(shown.class) {
            if INSIDE.contains(&&*name) {
                continue;
            }
            let func = self.world.method(shown.class, &name).ok_or(Failed)?;
            let params = self.world.func(func).params.clone().unwrap_or_default();
            let word = name.strip_suffix('=');
            if name.contains('$') || self.abstract_told((func, &name), shown.span, parts)? {
                continue;
            }
            let is_own = |one: &ParamType| self.world.crosses_as_class(&one.kind) == Some(shown.class);
            let exprs = &self.world.units[self.world.func(func).scope.unit].module.exprs;
            let is_read =
                self.world.func(func).decl.is_some_and(|decl| has(exprs, &decl.decorators, "property"));
            let kind = match word {
                Some(_) => "write",
                None if self.is_free(func) => "free",
                None if is_read => "read",
                None if PAIRED.contains(&&*name) && params.get(1).is_some_and(is_own) => "same",
                None => "method",
            };
            self.object_part(shown, (kind, word.unwrap_or(&name), Target::Function(func)), parts)?;
        }
        Ok(())
    }

    fn object_fields(&mut self, shown: &Shown, parts: &mut Parts) -> Checked<()> {
        let fields = self.world.classes[shown.class].fields.clone();
        let is_data = self.data_of(&self.world.own_type(shown.class)).is_some();
        for (at, field) in fields.iter().enumerate().filter(|(_, field)| !field.name.starts_with('$')) {
            if is_data {
                self.field_told(shown, field, parts)?;
            }
            self.object_part(shown, ("read", &field.name, Target::Field(shown.class, at, false)), parts)?;
            self.object_part(shown, ("write", &field.name, Target::Field(shown.class, at, true)), parts)?;
        }
        Ok(())
    }

    pub(super) fn field_told(&mut self, shown: &Shown, field: &Field, parts: &mut Parts) -> Checked<()> {
        self.objects_before(shown, &field.kind, parts);
        let none = self.library(functions::PACKAGE_OF_NONE, Vec::new(), shown.span)?;
        parts.tell(format!("field {} {}", field.name, field.kind), none);
        Ok(())
    }

    fn classes_named(&self, of: &Type, found: &mut Vec<ClassId>) {
        match of {
            Type::Tuple(all) | Type::Union(all) => all.iter().for_each(|one| self.classes_named(one, found)),
            _ => {
                let Some(class) = of.class() else { return };
                found.extend(self.world.crosses_as_class(of));
                let args = &self.world.infos[large(class.0)].args;
                args.iter().for_each(|one| self.classes_named(one, found));
            }
        }
    }

    fn objects_before(&mut self, shown: &Shown, of: &Type, parts: &mut Parts) {
        let mut found = Vec::new();
        self.classes_named(of, &mut found);
        let home = |cx: &Self, class: ClassId| cx.world.infos[large(class.0)].decl;
        for one in found {
            if home(self, one) < home(self, shown.class) {
                let number = self.object_number(one, shown.span);
                parts.first.push(StmtKind::Expr(number));
            }
        }
    }

    pub(super) fn object_args(
        &mut self,
        given: &Given,
        (at, param): (usize, &ParamType),
        out: &mut Vec<StmtKind>,
    ) -> Checked<Option<ExprId>> {
        if param.mode == Mode::Keep || param.default.is_some() || self.object_type(&param.kind).is_none() {
            return Ok(None);
        }
        let got = self.argument_got(given, at)?;
        let (local, read): (LocalId, ExprId) = self.kept(got);
        out.push(StmtKind::Set(local, got));
        self.object_lent(read, (&param.kind, param.mode), out).map(Some).ok_or(Failed)
    }

    pub(crate) fn class_given(&mut self, id: ast::ExprId) -> Checked<Option<ExprId>> {
        let Some(decl) = self.class_at(id).filter(|decl| self.world.class_decls[*decl].in_program()) else {
            return Ok(None);
        };
        match self.class_whole(decl) {
            Some(class) => self.object_class(class, self.exprs[id].span).map(Some),
            None => Ok(None),
        }
    }

    pub(super) fn class_shown(&mut self, unit: usize, at: usize) -> Option<ClassId> {
        self.class_whole(self.world.units[unit].classes + at)
    }

    fn class_whole(&mut self, decl: usize) -> Option<ClassId> {
        if !self.world.class_vars(decl).is_empty() {
            return None;
        }
        let class = self.world.class(decl, Vec::new());
        let is_error = self.error_goes(&self.world.type_of(class));
        self.world.crosses_as_class(&self.world.own_type(class)).or(is_error.then_some(class))
    }
}
