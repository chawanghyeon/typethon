use resolve::Bound;
use std::collections::BTreeMap;
use std::sync::Arc;
use types::syntax::diagnostics::{APART, home_part, large, small};
use types::syntax::{self as ast, ExprKind, Name, StmtKind};
use types::{Class, ClassId, Field, FuncId, Type};

use crate::class::data::{Data, Rule};
use crate::class::enums::Members;
use crate::func::funcs::{Derive, EQUALS, FRONTS, Func, Key, NAMES, NUMBERS, SHOWS, Scope, has};
use crate::func::functions::CALLS;
use crate::func::signatures;
use crate::kind::kinds;
use crate::world::{World, in_program};
use crate::{Checked, Failed};

pub struct ClassInfo {
    pub decl: usize,
    pub args: Vec<Type>,
    pub shown: Name,
    pub data: Option<Data>,
    pub rules: Vec<Rule>,
    pub calls: Option<FuncId>,
    pub members: Option<Arc<Members>>,
    pub apart: Option<ClassId>,
}

fn lends_raw(args: &[Type], is_iterator: bool) -> bool {
    is_iterator && matches!(args, [Type::Raw(_), ..])
}

fn shown_class(name: &Name, args: &[Type], (is_counted, is_iterator): (bool, bool)) -> Name {
    let written: Vec<String> = args.iter().map(ToString::to_string).collect();
    match args {
        [] => name.clone(),
        _ if args.iter().all(Type::is_unknown) => name.clone(),
        [gives] if is_iterator => format!("AsyncIterator[{gives}]").into(),
        [of] if is_counted && &**name == "tuple" => format!("{name}[{of}, ...]").into(),
        [Type::Func(func)] => func.to_string().into(),
        [Type::None, result] if is_iterator => format!("Awaitable[{result}]").into(),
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

fn counted_in(is_function: bool, is_error: bool) -> Option<usize> {
    if is_function { Some(0) } else { is_error.then_some(HOLDERS) }
}

impl<'a> World<'a> {
    pub(crate) fn open_classes(&mut self) {
        let mut open = Vec::new();
        for (at, class) in self.class_decls.iter().enumerate() {
            let bases = if self.is_keyed(at) || self.is_apart_from(at) { &[][..] } else { &class.decl.bases };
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

    pub(super) fn is_apart_from(&self, decl: usize) -> bool {
        let class = &self.class_decls[decl];
        !class.in_program() && has(&self.units[class.unit].module.exprs, &class.decl.decorators, "apart")
    }

    pub(super) fn is_error_class(&self, decl: usize) -> bool {
        let class = &self.class_decls[decl];
        &*class.decl.name == "BaseException"
            || class.decl.bases.iter().any(|base| {
                self.class_decl(class.unit, *base)
                    .is_some_and(|above| above != decl && self.is_error_class(above))
            })
    }

    pub fn is_mixin(&self, wanted: &Type) -> bool {
        let decl = wanted.class().map(|id| self.infos[large(id.0)].decl);
        self.class_decls.iter().any(|class| {
            let bases = class.decl.bases.iter().filter_map(|base| self.class_decl(class.unit, *base));
            bases.skip(1).any(|base| Some(base) == decl)
        })
    }

    pub fn class_decl(&self, unit: usize, id: ast::ExprId) -> Option<usize> {
        match &self.units[unit].module.exprs[id].kind {
            ExprKind::Name(name) => self.class_named(unit, name),
            ExprKind::Subscript(of, _) => self.class_decl(unit, *of),
            _ => None,
        }
    }

    pub fn class_named(&self, unit: usize, name: &str) -> Option<usize> {
        match self.bound(unit, name)? {
            (home, Bound::Class(at)) => Some(self.units[home].classes + at),
            _ => None,
        }
    }

    pub fn class_vars(&self, decl: usize) -> Vec<Name> {
        let class = &self.class_decls[decl];
        let mut found: Vec<Name> = class.decl.vars.iter().map(|var| var.name.clone()).collect();
        for base in &class.decl.bases {
            self.vars_in(class.unit, *base, &mut found);
        }
        found
    }

    pub fn class_type(&mut self, decl: usize, args: Vec<Type>) -> Type {
        let id = self.class(decl, args);
        Type::Class(id, self.infos[large(id.0)].shown.clone())
    }

    pub fn class(&mut self, decl: usize, args: Vec<Type>) -> ClassId {
        let known = self.infos.iter().position(|info| info.decl == decl && same_args(&info.args, &args));
        if let Some(at) = known {
            return ClassId(small(at));
        }
        self.made_class(decl, args)
    }

    fn home_shown(&self, decl: usize) -> Option<Name> {
        let name = &self.class_decls[decl].decl.name;
        (self.input.is_program && name.contains(APART)).then(|| home_part(name).into())
    }

    fn made_class(&mut self, decl: usize, args: Vec<Type>) -> ClassId {
        let class = &self.class_decls[decl];
        let mut name = class.decl.own_name();
        let is_iterator = !class.in_program() && matches!(&*name, "Generator" | "AsyncGenerator");
        let is_function = !class.in_program() && &*name == "Callable";
        let exprs = &self.units[class.unit].module.exprs;
        let [is_counted, is_handle, is_holder] = ["counted", "handle", "holds"]
            .map(|word| !class.in_program() && has(exprs, &class.decl.decorators, word));
        let shown = shown_class(&name, &args, (is_counted, is_iterator));
        if matches!(args.as_slice(), [Type::Func(_)]) {
            name = shown.clone();
        }
        let (is_open, is_error) = (class.is_open, self.is_error_class(decl));
        let borrows = args.iter().any(|of| self.classes.borrows(of));
        let id = ClassId(small(self.infos.len()));
        let home = self.home_shown(decl);
        self.classes.0.push(Class {
            name,
            home,
            is_open,
            is_iterator,
            is_manager: lends_raw(&args, is_iterator),
            is_holder,
            is_function,
            is_protocol: self.is_protocol(decl),
            borrows,
            is_shared: is_handle || is_error || is_function,
            counts: counted_in(is_function, is_error),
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
            apart: None,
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

    pub(super) fn scope_of(&self, id: ClassId, home: usize) -> Scope {
        let own = Some(self.own_type(id));
        let apart = self.infos[large(id.0)].apart.map(|apart| self.classes.lines_above(apart));
        for class in self.classes.lines_above(id).into_iter().chain(apart.unwrap_or_default()) {
            let info = &self.infos[large(class.0)];
            if info.decl == home {
                let vars = self.class_vars(home).into_iter().zip(info.args.iter().cloned()).collect();
                return Scope { unit: self.class_decls[home].unit, vars, own };
            }
        }
        Scope { unit: self.class_decls[home].unit, vars: Vec::new(), own }
    }

    pub fn own_type(&self, id: ClassId) -> Type {
        self.classes.bare(&Type::Class(id, self.infos[large(id.0)].shown.clone()))
    }

    pub fn shape(&mut self, id: ClassId) {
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
        for name in self.loose.get(&decl_at).cloned().unwrap_or_default() {
            self.field(id, &name, Type::Unknown, Rule::new(exprs, scope.unit, None, false));
        }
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
                && !self.is_shared_value(scope.unit, *annotation)
            {
                let kind = self.field_kind(scope, *annotation).unwrap_or(Type::Unknown);
                rest |= matches!(kind, Type::None) && &**name == "_";
                if &**name == "_" {
                    continue;
                }
                let rule = Rule::new(&self.units[scope.unit].module.exprs, scope.unit, *value, rest);
                self.field(id, name, kind, rule);
            }
        }
    }

    pub(super) fn class_above(&mut self, scope: &Scope, base: ast::ExprId) -> Option<ClassId> {
        self.class_decl(scope.unit, base)?;
        kinds::annotated(self, scope, base).ok()?.class()
    }

    pub(super) fn is_shared_value(&self, unit: usize, annotation: ast::ExprId) -> bool {
        let exprs = &self.units[unit].module.exprs;
        let of = match &exprs[annotation].kind {
            ExprKind::Subscript(of, _) => *of,
            _ => annotation,
        };
        matches!(&exprs[of].kind, ExprKind::Name(name)
            if matches!(self.special(unit, name).as_deref(), Some("ClassVar" | "Final")))
    }

    pub fn field(&mut self, id: ClassId, name: &Name, kind: Type, rule: Rule) {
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
        crate::read::flow::each_stmt(&init.body, &mut |stmt| match &stmt.kind {
            StmtKind::Annotated { target, annotation, .. } => {
                found.extend(
                    field_of(*target).map(|name| (name, Some(*annotation), (*target, *target, true))),
                );
            }
            StmtKind::Assign(targets, value) => {
                for (target, value, is_alone) in crate::class::open_fields::sides(exprs, targets, *value) {
                    found.extend(field_of(target).map(|name| (name, None, (target, value, is_alone))));
                }
            }
            _ => {}
        });
        found.retain(|(name, ..)| self.find_method(id, name).is_none());
        for (name, annotation, places) in found {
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
                        Rule { is_inner: !scope.in_program() && !name.ends_with("__"), ..rule.beside() },
                    );
                }
                None => self.open_field((id, scope), name, init, places),
            }
        }
    }

    pub fn is_open_to(&self, unit: usize, (home, at): (usize, usize)) -> bool {
        let class = &self.class_decls[home];
        let StmtKind::Function(decl) = &class.decl.body[at].kind else {
            return true;
        };
        !in_program(unit)
            || class.in_program()
            || !has(&self.units[class.unit].module.exprs, &decl.decorators, "inner")
    }

    pub fn find_method(&self, id: ClassId, name: &str) -> Option<(usize, usize)> {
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

    pub fn method(&mut self, id: ClassId, name: &str) -> Option<FuncId> {
        self.method_with(id, name, Vec::new())
    }

    pub fn own_args(&self, id: FuncId) -> Vec<Type> {
        let func = self.func(id);
        let skipped = func.home.map_or(0, |home| self.class_vars(home).len());
        func.scope.vars.iter().skip(skipped).map(|(_, kind)| kind.clone()).collect()
    }

    pub fn method_with(&mut self, id: ClassId, name: &str, args: Vec<Type>) -> Option<FuncId> {
        let told = [
            (SHOWS, Derive::Show),
            (NAMES, Derive::Name),
            (FRONTS, Derive::Front),
            (NUMBERS, Derive::Number),
            (EQUALS, Derive::Same),
        ];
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

    pub fn method_at(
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
        let mut scope = self.scope_for(owner, home);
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

    pub fn method_vars(&self, scope: &Scope, decl: &ast::Function) -> Vec<Name> {
        let mut vars = self.vars_of(scope.unit, decl);
        vars.retain(|name| !scope.vars.iter().any(|(known, _)| known == name));
        vars
    }

    pub fn whole_class(&mut self, decl: usize) {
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
