use std::collections::BTreeMap;
use std::sync::Arc;

use resolve::Bound;
use types::syntax::diagnostics::{Code, Edit, Fix, Span, large, small};
use types::syntax::{self as ast, ExprKind, Name, StmtKind};
use types::{Class, ClassId, Field, FuncId, Type};

use crate::data::{Data, Rule};
use crate::enums::Members;
use crate::funcs::{Derive, EQUALS, Func, Key, NAMES, NUMBERS, SHOWS, Scope, has};
use crate::functions::CALLS;
use crate::world::World;
use crate::{Checked, Failed, kinds, signatures};

pub(crate) struct ClassInfo {
    pub(crate) decl: usize,
    pub(crate) args: Vec<Type>,
    pub(crate) shown: Name,
    pub(crate) data: Option<Data>,
    pub(crate) rules: Vec<Rule>,
    pub(crate) calls: Option<FuncId>,
    pub(crate) members: Option<Arc<Members>>,
}

fn shown_class(name: &Name, args: &[Type], (is_counted, is_iterator): (bool, bool)) -> Name {
    let written: Vec<String> = args.iter().map(ToString::to_string).collect();
    match args {
        [] => name.clone(),
        [gives] if is_iterator => format!("AsyncIterator[{gives}]").into(),
        [of] if is_counted && &**name == "tuple" => format!("{name}[{of}, ...]").into(),
        [Type::Func(func)] => func.to_string().into(),
        [gives, Type::None] if is_iterator => format!("Iterator[{gives}]").into(),
        [gives, result] if is_iterator => format!("Generator[{gives}, None, {result}]").into(),
        _ => format!("{name}[{}]", written.join(", ")).into(),
    }
}

const HOLDERS: usize = 2;

fn same_args(known: &[Type], args: &[Type]) -> bool {
    let is_same = |(one, other): (&Type, &Type)| match (one, other) {
        (Type::Union(one), Type::Union(other)) => {
            one.len() == other.len() && one.iter().all(|member| other.contains(member))
        }
        _ => one == other,
    };
    known.len() == args.len() && known.iter().zip(args).all(is_same)
}

impl<'a> World<'a> {
    pub(crate) fn open_classes(&mut self) {
        let mut open = Vec::new();
        for (at, class) in self.class_decls.iter().enumerate() {
            let bases = if self.is_keyed(at) { &[][..] } else { &class.decl.bases };
            for base in bases {
                open.extend(self.class_decl(class.unit, *base));
            }
        }
        let is_open = |at: &usize| self.is_error_class(*at) || self.is_protocol(*at);
        open.extend((0..self.class_decls.len()).filter(is_open));
        for at in open {
            self.class_decls[at].is_open = true;
        }
    }

    pub(crate) fn is_error_class(&self, decl: usize) -> bool {
        let class = &self.class_decls[decl];
        &*class.decl.name == "BaseException"
            || class.decl.bases.iter().any(|base| {
                self.class_decl(class.unit, *base)
                    .is_some_and(|above| above != decl && self.is_error_class(above))
            })
    }

    pub(crate) fn is_mixin(&self, wanted: &Type) -> bool {
        let decl = wanted.class().map(|id| self.infos[large(id.0)].decl);
        self.class_decls.iter().any(|class| {
            let bases = class.decl.bases.iter().filter_map(|base| self.class_decl(class.unit, *base));
            bases.skip(1).any(|base| Some(base) == decl)
        })
    }

    pub(crate) fn lineage(&self, decl: usize) -> Vec<usize> {
        let class = &self.class_decls[decl];
        let mut found = vec![decl];
        for base in &class.decl.bases {
            if let Some(base) = self.class_decl(class.unit, *base).filter(|base| *base != decl) {
                let above = self.lineage(base);
                found.retain(|one| !above.contains(one));
                found.extend(above);
            }
        }
        found
    }

    pub(crate) fn class_decl(&self, unit: usize, id: ast::ExprId) -> Option<usize> {
        match &self.units[unit].module.exprs[id].kind {
            ExprKind::Name(name) => self.class_named(unit, name),
            ExprKind::Subscript(of, _) => self.class_decl(unit, *of),
            _ => None,
        }
    }

    pub(crate) fn class_named(&self, unit: usize, name: &str) -> Option<usize> {
        match self.bound(unit, name)? {
            (home, Bound::Class(at)) => Some(self.units[home].classes + at),
            _ => None,
        }
    }

    pub(crate) fn class_vars(&self, decl: usize) -> Vec<Name> {
        let class = &self.class_decls[decl];
        let mut found: Vec<Name> = class.decl.vars.iter().map(|var| var.name.clone()).collect();
        for base in &class.decl.bases {
            self.vars_in(class.unit, *base, &mut found);
        }
        found
    }

    pub(crate) fn class_type(&mut self, decl: usize, args: Vec<Type>) -> Type {
        let id = self.class(decl, args);
        Type::Class(id, self.infos[large(id.0)].shown.clone())
    }

    pub(crate) fn class(&mut self, decl: usize, args: Vec<Type>) -> ClassId {
        let known = self.infos.iter().position(|info| info.decl == decl && same_args(&info.args, &args));
        if let Some(at) = known {
            return ClassId(small(at));
        }
        self.made_class(decl, args)
    }

    fn made_class(&mut self, decl: usize, args: Vec<Type>) -> ClassId {
        let class = &self.class_decls[decl];
        let mut name = class.decl.own_name();
        let is_iterator = class.unit > 0 && matches!(&*name, "Generator" | "AsyncGenerator");
        let is_function = class.unit > 0 && &*name == "Callable";
        let exprs = &self.units[class.unit].module.exprs;
        let [is_counted, is_handle] =
            ["counted", "handle"].map(|word| class.unit > 0 && has(exprs, &class.decl.decorators, word));
        let shown = shown_class(&name, &args, (is_counted, is_iterator));
        if matches!(args.as_slice(), [Type::Func(_)]) {
            name = shown.clone();
        }
        let (is_open, is_error) = (class.is_open, self.is_error_class(decl));
        let borrows = args.iter().any(|of| self.classes.borrows(of));
        let id = ClassId(small(self.infos.len()));
        self.classes.0.push(Class {
            name,
            is_open,
            is_iterator,
            is_function,
            is_protocol: self.is_protocol(decl),
            borrows,
            is_shared: is_handle || is_error,
            counts: is_error.then_some(HOLDERS),
            ..Class::default()
        });
        self.infos.push(ClassInfo {
            decl,
            args,
            shown,
            data: None,
            rules: Vec::new(),
            calls: None,
            members: None,
        });
        self.shape_alone(id, decl);
        self.note_members(id, decl);
        self.classes.0[large(id.0)].ends = self.method(id, "__del__");
        self.share_record(id);
        self.note_fits(id);
        let is_shared = is_handle
            || is_counted && self.infos[large(id.0)].args.iter().all(|of| self.classes.is_shared(of));
        self.classes.0[large(id.0)].is_shared |= is_shared;
        self.classes.0[large(id.0)].copies =
            self.method(id, if is_shared { "__share__" } else { "__copy__" });
        self.note_plain(id);
        id
    }

    pub(crate) fn scope_of(&self, id: ClassId, home: usize) -> Scope {
        let own = Some(self.own_type(id));
        let mut at = Some(id);
        while let Some(class) = at {
            let info = &self.infos[large(class.0)];
            if info.decl == home {
                let vars = self.class_vars(home).into_iter().zip(info.args.iter().cloned()).collect();
                return Scope { unit: self.class_decls[home].unit, vars, own };
            }
            at = self.classes[class].base;
        }
        Scope { unit: self.class_decls[home].unit, vars: Vec::new(), own }
    }

    pub(crate) fn own_type(&self, id: ClassId) -> Type {
        self.classes.bare(&Type::Class(id, self.infos[large(id.0)].shown.clone()))
    }

    pub(crate) fn shape(&mut self, id: ClassId) {
        let decl_at = self.infos[large(id.0)].decl;
        let scope = self.scope_of(id, decl_at);
        let decl = self.class_decls[decl_at].decl;
        if self.is_keyed(decl_at) {
            return self.shape_keys(id, &scope, decl);
        }
        self.shape_base(id, &scope, &decl.bases);
        let exprs = &self.units[scope.unit].module.exprs;
        let data = Data::of(exprs, decl);
        let is_data = data.is_some();
        let by_name = data.is_some_and(|data| data.by_name);
        let info = &mut self.infos[large(id.0)];
        info.data = data.or(info.data);
        self.shape_fields(id, &scope, decl, (is_data, by_name));
        if let Some((_, init, _)) = self.class_decls[decl_at].method("__init__")
            && !self.is_members(decl_at)
        {
            self.fields_of_init(id, &scope, init);
        }
    }

    fn shape_fields(
        &mut self,
        id: ClassId,
        scope: &Scope,
        decl: &'a ast::Class,
        (is_data, by_name): (bool, bool),
    ) {
        let exprs = &self.units[scope.unit].module.exprs;
        let mut rest = by_name;
        for stmt in &decl.body {
            if let StmtKind::Annotated { target, annotation, value } = &stmt.kind
                && let ExprKind::Name(name) = &exprs[*target].kind
                && (is_data || value.is_none())
                && !self.is_shared_value(scope, *annotation)
                && let Ok(kind) = self.field_kind(scope, *annotation)
            {
                rest |= matches!(kind, Type::None) && &**name == "_";
                if &**name == "_" {
                    continue;
                }
                let rule = Rule::new(&self.units[scope.unit].module.exprs, scope.unit, *value, rest);
                self.field(id, name, kind, rule);
            }
        }
    }

    pub(crate) fn class_above(&mut self, scope: &Scope, base: ast::ExprId) -> Option<ClassId> {
        self.class_decl(scope.unit, base)?;
        kinds::annotated(self, scope, base).ok()?.class()
    }

    fn shape_base(&mut self, id: ClassId, scope: &Scope, bases: &[ast::ExprId]) {
        for base in bases {
            if let Some(above) = self.class_above(scope, *base) {
                if self.classes[id].base.is_some() {
                    self.mixed_in(id, above);
                    continue;
                }
                let above_info = &self.infos[large(above.0)];
                let (rules, data) = (above_info.rules.clone(), above_info.data);
                self.classes.0[large(id.0)].base = Some(above);
                self.classes.0[large(id.0)].fields = self.classes[above].fields.clone();
                let info = &mut self.infos[large(id.0)];
                (info.rules, info.data) = (rules, data);
            }
        }
    }

    pub(crate) fn mixed_in(&mut self, id: ClassId, above: ClassId) {
        let rules = self.infos[large(above.0)].rules.clone();
        for (field, rule) in self.classes[above].fields.clone().into_iter().zip(rules) {
            if !self.classes[id].fields.iter().any(|known| known.name == field.name) {
                self.field(id, &field.name, field.kind, rule);
            }
        }
    }

    fn is_shared_value(&self, scope: &Scope, annotation: ast::ExprId) -> bool {
        let exprs = &self.units[scope.unit].module.exprs;
        let of = match &exprs[annotation].kind {
            ExprKind::Subscript(of, _) => *of,
            _ => annotation,
        };
        matches!(&exprs[of].kind, ExprKind::Name(name)
            if self.special(scope.unit, name).as_deref() == Some("ClassVar"))
    }

    pub(crate) fn field(&mut self, id: ClassId, name: &Name, kind: Type, rule: Rule) {
        let at = large(id.0);
        match self.classes.0[at].fields.iter().position(|field| field.name == *name) {
            Some(known) => {
                self.classes.0[at].fields[known].kind = kind;
                self.infos[at].rules[known] = rule;
            }
            None => {
                self.classes.0[at].fields.push(Field { name: name.clone(), kind });
                self.infos[at].rules.push(rule);
            }
        }
    }

    fn fields_of_init(&mut self, id: ClassId, scope: &Scope, init: &'a ast::Function) {
        let exprs = &self.units[scope.unit].module.exprs;
        let own = init.params.first().map(|param| param.name.clone());
        let field_of = |target: ast::ExprId| match &exprs[target].kind {
            ExprKind::Attribute(of, name) if matches!(&exprs[*of].kind, ExprKind::Name(n) if Some(n) == own.as_ref()) => {
                Some(name)
            }
            _ => None,
        };
        let mut found = Vec::new();
        crate::flow::each_stmt(&init.body, &mut |stmt| match &stmt.kind {
            StmtKind::Annotated { target, annotation, .. } => {
                found.extend(field_of(*target).map(|name| (name, Some(*annotation), *target)));
            }
            StmtKind::Assign(targets, value) if targets.len() == 1 => {
                found.extend(field_of(targets[0]).map(|name| (name, None, *value)));
            }
            _ => {}
        });
        found.retain(|(name, ..)| self.find_method(id, name).is_none());
        for (name, annotation, value) in found {
            if self.classes[id].fields.iter().any(|field| field.name == *name) {
                continue;
            }
            match annotation {
                Some(annotation) => {
                    let kind = kinds::annotated(self, scope, annotation).unwrap_or(Type::Unknown);
                    let rule = Rule::new(exprs, scope.unit, None, false);
                    self.field(
                        id,
                        name,
                        kind,
                        Rule { is_inner: scope.unit > 0 && !name.ends_with("__"), ..rule.beside() },
                    );
                }
                None => self.open_field(id, scope, name, (init, value)),
            }
        }
    }

    fn open_field(
        &mut self,
        id: ClassId,
        scope: &Scope,
        name: &Name,
        (init, value): (&'a ast::Function, ast::ExprId),
    ) {
        let expr = &self.units[scope.unit].module.exprs[value];
        let shown = match &expr.kind {
            ExprKind::Literal(value) => {
                Some(signatures::literal_type(value)).filter(|kind| *kind != Type::None)
            }
            ExprKind::Name(given) => {
                init.params.iter().find(|param| param.name == *given).and_then(|param| {
                    kinds::contract(self, scope, param.annotation?).ok().map(|(_, kind)| kind)
                })
            }
            _ => None,
        };
        let text = format!("field `{name}` needs a type annotation");
        let first = Span { end: expr.span.start, ..expr.span };
        let before = self.input.sources.text(Span { start: 0, ..first });
        let end = before.trim_end().trim_end_matches('=').trim_end().len();
        let place = Span { start: small(end), end: small(end), ..expr.span };
        let fix = match &shown {
            Some(kind) => Fix::safe(
                format!("write its type: `: {kind}`"),
                vec![Edit { span: place, text: format!(": {kind}") }],
            ),
            None => Fix::help("write its type after the name, as `self.x: int = ...`"),
        };
        self.error_with(Code::MissingAnnotation, expr.span, text, fix);
        let rule = Rule::new(&self.units[scope.unit].module.exprs, scope.unit, None, false);
        self.field(id, name, shown.unwrap_or(Type::Unknown), rule);
    }

    pub(crate) fn is_open_to(&self, unit: usize, (home, at): (usize, usize)) -> bool {
        let class = &self.class_decls[home];
        let StmtKind::Function(decl) = &class.decl.body[at].kind else {
            return true;
        };
        unit > 0 || class.unit == 0 || !has(&self.units[class.unit].module.exprs, &decl.decorators, "inner")
    }

    pub(crate) fn find_method(&self, id: ClassId, name: &str) -> Option<(usize, usize)> {
        let lineage = self.lineage(self.infos[large(id.0)].decl);
        for home in lineage {
            let class = &self.class_decls[home];
            if let Some((at, ..)) = class.method(name) {
                return Some((home, at));
            }
            let data = Data::of(&self.units[class.unit].module.exprs, class.decl);
            let is_written = data.is_some_and(|data| match name {
                "__init__" => true,
                "__eq__" => data.equals,
                "__repr__" => data.shows,
                "__lt__" | "__le__" | "__gt__" | "__ge__" => data.orders,
                _ => false,
            });
            if is_written {
                return None;
            }
        }
        None
    }

    pub(crate) fn method(&mut self, id: ClassId, name: &str) -> Option<FuncId> {
        self.method_with(id, name, Vec::new())
    }

    pub(crate) fn own_args(&self, id: FuncId) -> Vec<Type> {
        let func = self.func(id);
        let skipped = func.home.map_or(0, |home| self.class_vars(home).len());
        func.scope.vars.iter().skip(skipped).map(|(_, kind)| kind.clone()).collect()
    }

    pub(crate) fn method_with(&mut self, id: ClassId, name: &str, args: Vec<Type>) -> Option<FuncId> {
        let told =
            [(SHOWS, Derive::Show), (NAMES, Derive::Name), (NUMBERS, Derive::Number), (EQUALS, Derive::Same)];
        if let (EQUALS, [Type::Class(within, _)]) = (name, args.as_slice()) {
            return Some(self.derived(Derive::SameWithin(*within), &self.own_type(id)));
        }
        if let Some((_, how)) = told.into_iter().find(|(known, _)| *known == name) {
            return Some(self.derived(how, &self.own_type(id)));
        }
        if let (CALLS, Some(calls)) = (name, self.infos[large(id.0)].calls) {
            return Some(calls);
        }
        let (home, at) = self.find_method(id, name)?;
        self.method_at(id, (home, at), args).ok()
    }

    pub(crate) fn method_at(
        &mut self,
        owner: ClassId,
        (home, at): (usize, usize),
        args: Vec<Type>,
    ) -> Checked<FuncId> {
        let key = Key::Method { owner, home, at, args: args.clone() };
        if let Some(id) = self.made.get(&key) {
            return Ok(*id);
        }
        let stmt = &self.class_decls[home].decl.body[at];
        let StmtKind::Function(decl) = &stmt.kind else {
            return Err(Failed);
        };
        let mut scope = self.scope_of(owner, home);
        for (name, kind) in self.method_vars(&scope, decl).into_iter().zip(args) {
            scope.vars.push((name, kind));
        }
        let mut func = Func::written(scope, decl, stmt.span);
        func.home = Some(home);
        func.name = self.class_decls[home].method_name(at, &func.name);
        let id = self.push(key, func);
        signatures::collect(self, id);
        Ok(id)
    }

    pub(crate) fn method_vars(&self, scope: &Scope, decl: &ast::Function) -> Vec<Name> {
        let mut vars = self.vars_of(scope.unit, decl);
        vars.retain(|name| !scope.vars.iter().any(|(known, _)| known == name));
        vars
    }

    pub(crate) fn whole_class(&mut self, decl: usize) {
        if !self.class_vars(decl).is_empty() || self.refused.contains(&decl) {
            return;
        }
        let id = self.class(decl, Vec::new());
        let is_members = self.is_members(decl);
        let methods: BTreeMap<Name, usize> = self.class_decls[decl]
            .decl
            .body
            .iter()
            .enumerate()
            .filter_map(|(at, stmt)| match &stmt.kind {
                StmtKind::Function(f) if is_members && &*f.name == "__init__" => None,
                StmtKind::Function(f) => Some((self.class_decls[decl].method_name(at, &f.name), at)),
                _ => None,
            })
            .collect();
        let mut ordered: Vec<usize> = methods.into_values().collect();
        ordered.sort_unstable();
        for at in ordered {
            let is_generic = match &self.class_decls[decl].decl.body[at].kind {
                StmtKind::Function(f) => !self.method_vars(&self.scope_of(id, decl), f).is_empty(),
                _ => true,
            };
            if !is_generic && let Ok(func) = self.method_at(id, (decl, at), Vec::new()) {
                self.function(func);
            }
        }
    }
}
