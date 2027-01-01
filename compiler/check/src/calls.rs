use resolve::Bound;
use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, ExprKind as Ast, Name};
use types::{ClassId, ExprId, ExprKind, FuncId, Type};

use crate::args::Sent;
use crate::builtins::{Builtin, builtin};
use crate::context::FnCx;
use crate::funcs::{Derive, has};
use crate::functions::CALLS;
use crate::generators::GENEXPR;
use crate::infer::Maker;
use crate::{Checked, Failed};

impl FnCx<'_, '_> {
    pub(crate) fn is_variable(&self, name: &str) -> bool {
        self.names.contains_key(name) || self.stored.contains(name)
    }

    pub(crate) fn is_builtin(&self, callee: ast::ExprId, wanted: &str) -> bool {
        matches!(&self.exprs[callee].kind, Ast::Name(name)
            if &**name == wanted && !self.is_variable(name) && self.world.bound(self.scope.unit, name).is_none())
    }

    pub(crate) fn is_unhidden(&self, name: &Name) -> bool {
        !self.is_variable(name) && self.world.bound(self.scope.unit, name).is_none_or(|(unit, _)| unit > 0)
    }

    pub(crate) fn call(&mut self, call: &ast::Call, wanted: Option<&Type>, span: Span) -> Checked<ExprId> {
        let exprs = self.exprs;
        let place = exprs[call.callee].span;
        self.lists_members(call);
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
        if let Some(made) = self.world.new_type_named(self.scope.unit, name) {
            return self.made_new_type(made, call, span);
        }
        match self.world.bound(self.scope.unit, name) {
            None => self.known_builtin(name, call, wanted, (place, span)),
            Some(bound) => self.call_bound(bound, (name, call), wanted, span),
        }
    }

    pub(crate) fn call_bound(
        &mut self,
        bound: (usize, Bound),
        (name, call): (&Name, &ast::Call),
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<ExprId> {
        match bound {
            (unit, Bound::Function(at)) => self.function_or_open((unit, at), call, wanted, span),
            (unit, Bound::Class(at)) => self.object_called((unit, at), (name, call), wanted, span),
            (_, Bound::Value(_)) => self.not_called(call, span),
            (_, Bound::From(home, what)) if &*home == "dataclasses" => {
                match self.data_call(&what, call, span)? {
                    Some(made) => Ok(made),
                    None => self.unsupported(&format!("`{name}`"), span),
                }
            }
            _ if self.world.is_lacked(self.scope.unit, name) => Err(Failed),
            _ => self.refused_call(name, call, span),
        }
    }

    fn object_called(
        &mut self,
        (unit, at): (usize, usize),
        (name, call): (&Name, &ast::Call),
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<ExprId> {
        if let (true, Some(made)) = (unit > 0, self.folded(name, call, wanted, span)?) {
            return Ok(made);
        }
        let decl = self.world.units[unit].classes + at;
        match self.picks_by_number(decl, call) {
            Some(func) => self.function(func, call, wanted, span),
            None => self.construct_as(decl, call, wanted, span),
        }
    }

    pub(crate) fn module_named(&self, name: &str) -> Option<usize> {
        if self.is_variable(name) { None } else { self.world.module_unit(self.scope.unit, name) }
    }

    fn not_called(&mut self, call: &ast::Call, span: Span) -> Checked<ExprId> {
        if let Some(class) = self.class_written(call.callee) {
            return self.construct_class(class, (call, Vec::new()), span);
        }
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
            ("getattr" | "hasattr", _) => self.by_name(name, call, span),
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
            return self.unknown_name(name, place);
        };
        if known == Builtin::Print || call.keywords.is_empty() {
            return self.builtin(known, name, call, span);
        }
        match by_place(name, call) {
            Some(call) => self.builtin(known, name, &call, span),
            None => self.fail(Code::UnsupportedSyntax, span, "keyword arguments are not supported"),
        }
    }

    pub(crate) fn function(
        &mut self,
        (unit, at): (usize, usize),
        call: &ast::Call,
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<ExprId> {
        let is_only = self.only_waits.take_if(|at| *at == span).is_some();
        let is_unpacked = self.unpacks.take_if(|at| *at == span).is_some();
        let other = self.variant((unit, at), call, is_only);
        if let Some(other) = other {
            self.read_whole((unit, other), call, is_only, span)?;
            return self.by_variant((unit, at, other), (call, is_unpacked), wanted, span);
        }
        let waited = call.args.first().filter(|_| is_unpacked && unit > 0);
        self.unpacks = waited.map(|arg| self.exprs[*arg].span);
        let (decl, _) = self.world.units[unit].found.functions[at];
        if !self.world.is_generic(unit, decl) {
            let id = self.world.plain(unit, at)?;
            return self.invoke(id, Sent { own: None, call, made: Vec::new() }, span);
        }
        let (args, made) = self.told_args((unit, decl), call, wanted, span)?;
        if let Some(owned) = self.owned_items((unit, decl), &args, &made, span)? {
            return Ok(owned);
        }
        self.separated((unit, decl), &args, span)?;
        self.not_endless(decl, span)?;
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
        self.inferred(Maker { unit, decl, skipped: 0, of: None, known: Vec::new() }, &vars, call, span)
    }

    fn read_whole(
        &mut self,
        (unit, at): (usize, usize),
        call: &ast::Call,
        is_only: bool,
        span: Span,
    ) -> Checked<()> {
        if is_only || !self.is_marked((unit, at), "waits_only") {
            return Ok(());
        }
        let runner = self.world.text(self.scope.unit, call.callee);
        let text = format!(
            "`{runner}(..., return_exceptions=True)` gives a list that holds results and exceptions, which has no one type"
        );
        let help = format!(
            "await each task in a `try`; where nothing reads the results, write the `await {runner}(...)` as a statement of its own, which only waits"
        );
        self.fail_with(Code::InvalidAsync, span, text, Fix::help(help))
    }

    fn by_variant(
        &mut self,
        (unit, base, at): (usize, usize, usize),
        (call, is_unpacked): (&ast::Call, bool),
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<ExprId> {
        let (decl, _) = self.world.units[unit].found.functions[at];
        let (args, made) = self.told_args((unit, decl), call, wanted, span)?;
        let is_same = args.len() > 1 && args.windows(2).all(|pair| pair[0] == pair[1]);
        if !is_same && !is_unpacked && self.is_marked((unit, at), "unpacked") {
            return self.no_mixed_results(call.callee, &args, span);
        }
        let id = if is_same {
            self.world.instance(unit, base, args[..1].to_vec())?
        } else {
            self.world.instance(unit, at, args)?
        };
        self.invoke(id, Sent { own: None, call, made }, span)
    }

    fn is_marked(&self, (unit, at): (usize, usize), name: &str) -> bool {
        let of = &self.world.units[unit];
        self.scope.unit == 0 && has(&of.module.exprs, &of.found.functions[at].0.decorators, name)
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
            let known: Vec<Vec<Type>> =
                known.filter(|info| info.decl == decl).map(|info| info.args.clone()).collect();
            if let [only] = known.as_slice() {
                args.clone_from(only);
            }
            if args.is_empty() {
                (args, made) = self.args_of_class(decl, call, span)?;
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
        if let Some(keyed) = self.world.keyed(&self.world.own_type(class)) {
            return self.made_by_words(&keyed, call, span);
        }
        if self.takes_anything(class) {
            let given = self.all(&call.args, Self::expr)?;
            return self.made_error(class, given, span);
        }
        if let Some(init) = self.world.method(class, "__init__") {
            return self.invoke(init, Sent { own: None, call, made }, span);
        }
        self.made_of_fields(class, (call, made), span)
    }

    fn no_missing(&mut self, class: ClassId, span: Span) -> Checked<()> {
        let decl = self.world.infos[large(class.0)].decl;
        if self.world.refused.contains(&decl) || self.world.loose.contains_key(&decl) {
            return Err(Failed);
        }
        if self.world.classes[class].is_protocol {
            return self.fail(Code::InvalidCall, span, "Protocols cannot be instantiated");
        }
        let left = self.world.parts_left(class);
        if !left.is_empty() {
            let shown = self.world.classes[class].name.clone();
            let text =
                format!("Can't instantiate abstract class {shown} with abstract methods {}", left.join(", "));
            let quoted: Vec<String> = left.iter().map(|name| format!("`{name}`")).collect();
            let fix = Fix::help(format!("build a subclass that defines {}", quoted.join(", ")));
            return self.fail_with(Code::InvalidCall, span, text, fix);
        }
        let Some(name) = self.world.abstract_method(class) else {
            return Ok(());
        };
        let shown = self.world.classes[class].name.clone();
        let text = format!("`{shown}` cannot be made: it leaves `{name}` abstract");
        let fix = Fix::help(format!("make a subclass that defines `{name}`"));
        self.fail_with(Code::InvalidCall, span, text, fix)
    }

    pub(crate) fn method_for(
        &mut self,
        class: ClassId,
        (home, at): (usize, usize),
        call: &ast::Call,
        span: Span,
    ) -> Checked<(FuncId, Vec<Option<ExprId>>)> {
        let ast::StmtKind::Function(decl) = &self.world.class_decls[home].decl.body[at].kind else {
            return Err(Failed);
        };
        let scope = self.world.scope_for(class, home);
        let vars = self.world.method_vars(&scope, decl);
        if vars.is_empty() {
            return Ok((self.world.method_at(class, (home, at), Vec::new())?, Vec::new()));
        }
        let is_static = has(&self.world.units[scope.unit].module.exprs, &decl.decorators, "staticmethod");
        let skipped = usize::from(!is_static);
        let (args, made) = self.inferred(
            Maker { unit: scope.unit, decl, skipped, of: None, known: scope.vars.clone() },
            &vars,
            call,
            span,
        )?;
        self.not_endless(decl, span)?;
        Ok((self.world.method_at(class, (home, at), args)?, made))
    }

    pub(crate) fn is_virtual(&mut self, func: FuncId, own: ExprId, span: Span) -> bool {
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
        let args = if calls { Vec::new() } else { self.world.own_args(func) };
        self.world.reach(class, &name, args, Some(span));
        true
    }

    pub(crate) fn known_method(
        &mut self,
        class: ClassId,
        name: &Name,
        span: Span,
    ) -> Checked<(usize, usize)> {
        let found = self.world.find_method(class, name);
        if let Some(at) = found.filter(|at| self.world.is_open_to(self.scope.unit, *at)) {
            return Ok(at);
        }
        self.no_method(&self.world.own_type(class), name, span)
    }

    pub(crate) fn is_free(&self, func: FuncId) -> bool {
        let func = self.world.func(func);
        let exprs = &self.world.units[func.scope.unit].module.exprs;
        ["staticmethod", "classmethod"].iter().any(|how| func.has(exprs, how))
    }

    pub(crate) fn class_call(
        &mut self,
        class: ClassId,
        name: &Name,
        call: &ast::Call,
        span: Span,
    ) -> Checked<ExprId> {
        let at = self.known_method(class, name, self.exprs[call.callee].span)?;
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
            let callee = call.callee;
            let written = self.world.text(self.scope.unit, callee).to_owned();
            return self.no_receiver(&written, self.exprs[callee].span);
        };
        let own = self.expr(*own)?;
        let of = self.of(own);
        let known = of.class().filter(|one| self.world.classes.is_below(*one, class));
        let is_open = matches!(&of, Type::Class(one, _) if self.world.classes[*one].is_open);
        if known == Some(class) && is_open && self.world.overrider(class, name).is_none() {
            let call =
                ast::Call { callee: call.callee, args: rest.to_vec(), keywords: call.keywords.clone() };
            return self.sent_to(own, name, &call, span);
        }
        let Some(known) = known.filter(|_| !is_open) else {
            return self.maybe_below((class, name), &of, span);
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
        let all: Vec<ExprId> = [&[own], args.as_slice()].concat();
        let (func, own) = match self.taking(func, &all) {
            Some(taking) => (taking, own),
            None => self.sharing(func, own),
        };
        let args: Vec<ExprId> = args.into_iter().map(|arg| self.copied_apart(func, own, arg)).collect();
        let func = self.handed(func, Some(own), &args)?;
        let params = self.world.func(func).params.clone().ok_or(Failed)?;
        let result = self.result_of(func, span)?;
        let given: Vec<ExprId> = std::iter::once(own).chain(args).collect();
        let is_virtual = self.is_virtual(func, own, span);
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

fn by_place(name: &str, call: &ast::Call) -> Option<ast::Call> {
    let names: &[&str] = match name {
        "round" => &["number", "ndigits"],
        "pow" => &["base", "exp", "mod"],
        "int" => &["x", "base"],
        "str" => &["object", "encoding", "errors"],
        _ => return None,
    };
    let mut args = call.args.clone();
    let mut left: Vec<&ast::Keyword> = call.keywords.iter().collect();
    while !left.is_empty() {
        let wanted = names.get(args.len())?;
        let at = left.iter().position(|word| word.name.as_deref() == Some(*wanted))?;
        args.push(left.remove(at).value);
    }
    Some(ast::Call { callee: call.callee, args, keywords: Vec::new() })
}
