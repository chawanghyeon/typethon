use resolve::Bound;
use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, ExprKind as Ast, Name};
use types::{ClassId, ExprId, ExprKind, FuncId, Type};

use crate::args::Sent;
use crate::builtins::{Builtin, builtin};
use crate::context::FnCx;
use crate::funcs::{Derive, has};
use crate::functions::CALLS;
use crate::generators::GENEXPR;
use crate::{Checked, Failed};

impl FnCx<'_, '_> {
    pub(crate) fn is_variable(&self, name: &str) -> bool {
        self.names.contains_key(name) || self.stored.contains(name)
    }

    pub(crate) fn is_builtin(&self, callee: ast::ExprId, wanted: &str) -> bool {
        matches!(&self.exprs[callee].kind, Ast::Name(name)
            if &**name == wanted && !self.is_variable(name) && self.world.bound(self.scope.unit, name).is_none())
    }

    pub(crate) fn call(&mut self, call: &ast::Call, wanted: Option<&Type>, span: Span) -> Checked<ExprId> {
        let exprs = self.exprs;
        let place = exprs[call.callee].span;
        let name = match &exprs[call.callee].kind {
            Ast::Name(name) => name,
            Ast::Attribute(of, name) => return self.sent(*of, name, (call, wanted), span),
            _ => return self.not_called(call, span),
        };
        if let Some(nested) = self.nested_named(name) {
            if name.starts_with(GENEXPR) {
                return self.made_by_expression(&nested, call, span);
            }
            let id = self.nested_function(&nested, None)?;
            return self.invoke(id, Sent { own: None, call, made: Vec::new() }, span);
        }
        if self.is_variable(name) {
            return self.not_called(call, span);
        }
        if let ([only], Some(found)) = (call.args.as_slice(), self.enum_named(call.callee)) {
            return self.enum_found(found, *only, false, span);
        }
        if let Some(class) = self.own_class(name) {
            return self.construct_class(class, (call, Vec::new()), span);
        }
        match self.world.bound(self.scope.unit, name) {
            None => self.known_builtin(name, call, wanted, (place, span)),
            Some(bound) => self.call_bound(bound, (name, call), wanted, span),
        }
    }

    fn call_bound(
        &mut self,
        bound: (usize, Bound),
        (name, call): (&Name, &ast::Call),
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<ExprId> {
        match bound {
            (unit, Bound::Function(at)) => self.function((unit, at), call, wanted, span),
            (unit, Bound::Class(at)) => {
                if let (true, Some(made)) = (unit > 0, self.folded(name, call, wanted, span)?) {
                    return Ok(made);
                }
                let decl = self.world.units[unit].classes + at;
                self.construct_as(decl, call, wanted, span)
            }
            (_, Bound::Value(_)) => self.not_called(call, span),
            _ => self.unsupported(&format!("`{name}`"), span),
        }
    }

    fn module_named(&self, name: &str) -> Option<usize> {
        if self.is_variable(name) { None } else { self.world.module_unit(self.scope.unit, name) }
    }

    fn no_member<T>(&mut self, module: &str, name: &str, span: Span) -> Checked<T> {
        self.unsupported(&format!("`{module}.{name}`"), span)
    }

    fn not_called(&mut self, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let made = self.expr(call.callee)?;
        if let Some(done) = self.called_value(made, call, span)? {
            return Ok(done);
        }
        let name = self.world.text(self.scope.unit, call.callee);
        let text = format!("`{name}` is {}, which cannot be called", self.tree[made].of);
        self.fail(Code::InvalidCall, span, text)
    }

    fn asked_by_name(&mut self, name: &Name, call: &ast::Call, span: Span) -> Checked<Option<ExprId>> {
        let first = call.args.first().copied();
        match (&**name, first) {
            ("len", Some(only)) if call.args.len() == 1 => Ok(self.member_count(only, span)),
            ("isinstance", _) => self.class_test(call, span).map(|(test, _)| Some(test)),
            ("issubclass", Some(id)) if self.is_exit_class(id) => {
                self.class_test(call, span).map(|(test, _)| Some(test))
            }
            ("next", _) if call.keywords.is_empty() => self.next_item(call, span).map(Some),
            _ => Ok(None),
        }
    }

    fn known_builtin(
        &mut self,
        name: &Name,
        call: &ast::Call,
        wanted: Option<&Type>,
        (place, span): (Span, Span),
    ) -> Checked<ExprId> {
        if let Some(made) = self.asked_by_name(name, call, span)? {
            return Ok(made);
        }
        if let Some(made) = self.folded(name, call, wanted, span)? {
            return Ok(made);
        }
        let Some(known) = builtin(name) else {
            return self.fail(Code::UnresolvedReference, place, format!("`{name}` is not defined"));
        };
        if known != Builtin::Print && !call.keywords.is_empty() {
            return self.fail(Code::UnsupportedSyntax, span, "keyword arguments are not supported");
        }
        self.builtin(known, name, call, span)
    }

    fn function(
        &mut self,
        (unit, at): (usize, usize),
        call: &ast::Call,
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<ExprId> {
        let is_only = std::mem::take(&mut self.only_waits);
        if let Some(other) = self.variant((unit, at), call, is_only)
            && let Some(made) = self.by_variant((unit, at, other), call, wanted, span)?
        {
            return Ok(made);
        }
        let (decl, _) = self.world.units[unit].found.functions[at];
        if !self.world.is_generic(unit, decl) {
            let id = self.world.plain(unit, at)?;
            return self.invoke(id, Sent { own: None, call, made: Vec::new() }, span);
        }
        let (args, made) = self.told_args((unit, decl), call, wanted, span)?;
        let id = self.world.instance(unit, at, args)?;
        self.invoke(id, Sent { own: None, call, made }, span)
    }

    fn variant(&self, (unit, at): (usize, usize), call: &ast::Call, is_only: bool) -> Option<usize> {
        let found = &self.world.units[unit].found;
        let name = &found.functions[at].0.name;
        let has_star = call.args.iter().any(|arg| matches!(self.exprs[*arg].kind, Ast::Star(_)));
        let only = is_only.then(|| format!("{name}__only"));
        let last = if is_only { "_only" } else { "" };
        let count = (!has_star).then(|| format!("{name}__{}{last}", call.args.len()));
        let words = call.keywords.iter().filter_map(|word| word.name.as_ref());
        let mut known =
            words.map(|word| format!("{name}__{word}")).chain(count).chain(only).filter(|_| unit > 0);
        known.find_map(|name| match found.bound(&name) {
            Some(Bound::Function(at)) => Some(*at),
            _ => None,
        })
    }

    fn told_args(
        &mut self,
        (unit, decl): (usize, &ast::Function),
        call: &ast::Call,
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<(Vec<Type>, Vec<Option<ExprId>>)> {
        let vars = self.world.vars_of(unit, decl);
        self.wanted = wanted.cloned();
        self.inferred((unit, decl, 0), &vars, call, span)
    }

    fn by_variant(
        &mut self,
        (unit, base, at): (usize, usize, usize),
        call: &ast::Call,
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let (decl, _) = self.world.units[unit].found.functions[at];
        let (args, made) = self.told_args((unit, decl), call, wanted, span)?;
        let is_same = args.len() > 1 && args.windows(2).all(|pair| pair[0] == pair[1]);
        let id = if is_same {
            self.world.instance(unit, base, args[..1].to_vec())?
        } else {
            self.world.instance(unit, at, args)?
        };
        self.invoke(id, Sent { own: None, call, made }, span).map(Some)
    }

    pub(crate) fn construct(&mut self, decl: usize, call: &ast::Call, span: Span) -> Checked<ExprId> {
        self.construct_as(decl, call, None, span)
    }

    fn construct_as(
        &mut self,
        decl: usize,
        call: &ast::Call,
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<ExprId> {
        let vars = self.world.class_vars(decl);
        let mut made = Vec::new();
        let mut args = Vec::new();
        if !vars.is_empty() {
            let known = wanted.iter().flat_map(|wanted| wanted.members()).filter_map(Type::class);
            let known = known.map(|id| &self.world.infos[types::syntax::diagnostics::large(id.0)]);
            args = known
                .filter(|info| info.decl == decl)
                .map(|info| info.args.clone())
                .next()
                .unwrap_or_default();
            if args.is_empty() {
                let class = &self.world.class_decls[decl];
                let (unit, name) = (class.unit, class.decl.name.clone());
                let Some((_, init, _)) = class.method("__init__") else {
                    return self.unsupported(&format!("`{name}` without its types"), span);
                };
                (args, made) = self.inferred((unit, init, 1), &vars, call, span)?;
            }
        }
        let class = self.world.class(decl, args);
        self.construct_class(class, (call, made), span)
    }

    fn construct_class(
        &mut self,
        class: ClassId,
        (call, made): (&ast::Call, Vec<Option<ExprId>>),
        span: Span,
    ) -> Checked<ExprId> {
        self.no_missing(class, span)?;
        if self.takes_anything(class) {
            let given = self.all(&call.args, Self::expr)?;
            return self.made_error(class, given, span);
        }
        if let Some(init) = self.world.method(class, "__init__") {
            return self.invoke(init, Sent { own: None, call, made }, span);
        }
        self.made_of_fields(class, call, span)
    }

    fn no_missing(&mut self, class: ClassId, span: Span) -> Checked<()> {
        let Some(name) = self.world.abstract_method(class) else {
            return Ok(());
        };
        let shown = self.world.classes[class].name.clone();
        let text = format!("`{shown}` cannot be made: it leaves `{name}` abstract");
        let fix = Fix::help(format!("make a subclass that defines `{name}`"));
        self.fail_with(Code::InvalidCall, span, text, fix)
    }

    fn sent(
        &mut self,
        of: ast::ExprId,
        name: &Name,
        (call, wanted): (&ast::Call, Option<&Type>),
        span: Span,
    ) -> Checked<ExprId> {
        let exprs = self.exprs;
        if let Ast::Name(home) = &exprs[of].kind {
            if let Some(unit) = self.module_named(home) {
                return match self.world.member(unit, name) {
                    Some(bound) => self.call_bound(bound, (name, call), wanted, span),
                    None => self.no_member(home, name, span),
                };
            }
            if let Some(class) = self.class_called(home) {
                return self.class_call(class, name, call, span);
            }
            if self.class_value(home).is_some() {
                return self.unsupported("a method called on a generic class", span);
            }
        }
        if let Ast::Call(inner) = &exprs[of].kind
            && self.is_builtin(inner.callee, "super")
        {
            return self.above(name, call, span);
        }
        let made = self.iterating(of)?;
        if &**name == "sort" {
            return self.sort_sent(made, name, call, span);
        }
        self.sent_to(made, name, call, span)
    }

    fn sort_sent(&mut self, made: ExprId, name: &Name, call: &ast::Call, span: Span) -> Checked<ExprId> {
        if !call.args.is_empty() || self.method_of(made, "sorted_order").is_none() {
            return self.sent_to(made, name, call, span);
        }
        self.changeable(made)?;
        let body = self.sorts(made, call, span)?;
        let none = self.literal(&ast::Literal::None, span)?;
        Ok(self.blocked(body, none, span))
    }

    fn sent_to(&mut self, made: ExprId, name: &Name, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let kind = self.of(made);
        if self.is_open_type(&kind) && self.learn_by_method(made, name, &call.args) {
            return Err(Failed);
        }
        if let Some(class) = kind.class()
            && let Some(at) = self.counted_method(class, name, call)
        {
            let (func, made_args) = self.method_for(class, at, call, span)?;
            self.known_class(&kind, (class, name), func, span)?;
            let sent = Sent { own: Some(made), call, made: made_args };
            return self.invoke(func, sent, span);
        }
        if let Some(done) = self.held_called(made, name, call, span)? {
            return Ok(done);
        }
        let made = self.plain(made)?;
        let kind = self.of(made);
        if let Type::Str | Type::Int | Type::Float = kind {
            return self.library_method(made, name, call, span);
        }
        if matches!(kind, Type::Union(_)) && kind.members().contains(&Type::None) {
            return self.may_be_none(&format!("call `.{name}()`"), made, span);
        }
        self.fail(Code::UnresolvedAttribute, span, format!("`{kind}` has no method `{name}`"))
    }

    fn known_class(
        &mut self,
        of: &Type,
        (class, name): (ClassId, &Name),
        func: FuncId,
        span: Span,
    ) -> Checked<()> {
        let is_open = matches!(of, Type::Class(..)) && self.world.classes[class].is_open;
        if !is_open || !self.is_free(func) {
            return Ok(());
        }
        let text = format!("`{name}` of a {of}, whose object may be of a subclass,");
        self.unsupported(&text, span)
    }

    fn counted_method(&self, class: ClassId, name: &Name, call: &ast::Call) -> Option<(usize, usize)> {
        self.world.find_method(class, name).or_else(|| {
            let count = call.args.len() + call.keywords.len();
            self.world.find_method(class, &format!("{name}__{count}"))
        })
    }

    fn held_called(
        &mut self,
        own: ExprId,
        name: &Name,
        call: &ast::Call,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        if self.of(own).class().is_none() {
            return Ok(None);
        }
        let Some(held) = self.field(own, name, span)? else {
            return Ok(None);
        };
        let held = self.read(held);
        self.called_value(held, call, span)
    }

    fn library_method(&mut self, own: ExprId, name: &Name, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let of = self.of(own);
        let count = call.args.len() + call.keywords.len();
        let known = [format!("{of}_{name}__{count}"), format!("{of}_{name}")];
        for name in known {
            if self.world.has_library(&name) {
                let func = self.world.library(&name)?;
                return self.invoke(func, Sent { own: Some(own), call, made: Vec::new() }, span);
            }
        }
        self.fail(Code::UnresolvedAttribute, span, format!("`{of}` has no method `{name}`"))
    }

    fn method_for(
        &mut self,
        class: ClassId,
        (home, at): (usize, usize),
        call: &ast::Call,
        span: Span,
    ) -> Checked<(FuncId, Vec<Option<ExprId>>)> {
        let ast::StmtKind::Function(decl) = &self.world.class_decls[home].decl.body[at].kind else {
            return Err(Failed);
        };
        let scope = self.world.scope_of(class, home);
        let vars = self.world.method_vars(&scope, decl);
        if vars.is_empty() {
            return Ok((self.world.method_at(class, (home, at), Vec::new())?, Vec::new()));
        }
        let (args, made) = self.inferred((scope.unit, decl, 1), &vars, call, span)?;
        Ok((self.world.method_at(class, (home, at), args)?, made))
    }

    pub(crate) fn is_virtual(&mut self, func: FuncId, own: ExprId) -> bool {
        let Type::Class(class, _) = self.of(own) else {
            return false;
        };
        let known = self.world.func(func);
        let calls = matches!(known.derived, Some((Derive::Call, _)));
        let is_free = (known.home.is_none() && !calls) || known.makes();
        let name = if calls { CALLS.into() } else { known.name.clone() };
        if is_free || !self.world.classes[class].is_open {
            return false;
        }
        self.world.reach(class, &name);
        true
    }

    pub(crate) fn known_method(
        &mut self,
        class: ClassId,
        name: &Name,
        span: Span,
    ) -> Checked<(usize, usize)> {
        if let Some(at) = self.world.find_method(class, name) {
            return Ok(at);
        }
        let shown = self.world.classes[class].name.clone();
        self.fail(Code::UnresolvedAttribute, span, format!("`{shown}` has no method `{name}`"))
    }

    fn is_free(&self, func: FuncId) -> bool {
        let func = self.world.func(func);
        let exprs = &self.world.units[func.scope.unit].module.exprs;
        ["staticmethod", "classmethod"].iter().any(|how| func.has(exprs, how))
    }

    fn class_call(&mut self, class: ClassId, name: &Name, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let at = self.known_method(class, name, span)?;
        let ast::StmtKind::Function(decl) = &self.world.class_decls[at.0].decl.body[at.1].kind else {
            return Err(Failed);
        };
        let exprs = &self.world.units[self.world.class_decls[at.0].unit].module.exprs;
        let is_free = ["staticmethod", "classmethod"].iter().any(|how| has(exprs, &decl.decorators, how));
        if is_free {
            let (func, made) = self.method_for(class, at, call, span)?;
            return self.invoke(func, Sent { own: None, call, made }, span);
        }
        let Some((own, rest)) = call.args.split_first() else {
            let text = format!("`{name}` is missing argument `self`");
            return self.fail(Code::InvalidArguments, span, text);
        };
        let own = self.expr(*own)?;
        let of = self.of(own);
        let known = of.class().filter(|one| self.world.classes.is_below(*one, class));
        let is_open = matches!(&of, Type::Class(one, _) if self.world.classes[*one].is_open);
        let Some(known) = known.filter(|_| !is_open) else {
            return self.unsupported(&format!("`{name}` of a class called on a {of}"), span);
        };
        let call = ast::Call { callee: call.callee, args: rest.to_vec(), keywords: call.keywords.clone() };
        let (func, made) = self.method_for(known, at, &call, span)?;
        self.invoke(func, Sent { own: Some(own), call: &call, made }, span)
    }

    pub(crate) fn send(
        &mut self,
        func: FuncId,
        own: ExprId,
        args: Vec<ExprId>,
        span: Span,
    ) -> Checked<ExprId> {
        let (func, own) = self.sharing(func, own);
        let func = self.handed(func, Some(own), &args)?;
        let params = self.world.func(func).params.clone().ok_or(Failed)?;
        let result = self.result_of(func, span)?;
        let given: Vec<ExprId> = std::iter::once(own).chain(args).collect();
        let is_virtual = self.is_virtual(func, own);
        let mut made = Vec::new();
        for (at, (value, param)) in given.into_iter().zip(&params).enumerate() {
            made.push(match self.passed_as(value, param) {
                _ if at == 0 && is_virtual => value,
                Some(value) if at > 0 || self.of(own) == param.kind => value,
                _ => self.add(ExprKind::Member(value), param.kind.clone(), span),
            });
        }
        Ok(self.called((func, is_virtual), made, result, span))
    }

    pub(crate) fn called(
        &mut self,
        (func, is_virtual): (FuncId, bool),
        args: Vec<ExprId>,
        result: Type,
        span: Span,
    ) -> ExprId {
        let kind = if is_virtual { ExprKind::Virtual(func, args) } else { ExprKind::Call(func, args) };
        let done = self.add(kind, result, span);
        self.opened(done)
    }
}
