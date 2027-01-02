use std::collections::BTreeSet;
use types::syntax::diagnostics::{APART, Code, Fix, Span, large, small};
use types::syntax::{self as ast, Name};
use types::{ClassId, FuncId, Mode, Offered, ParamType, Start, Type};

use crate::func::funcs::{Func, Key};
use crate::func::goes::has_yield;
use crate::name::names::{Helper, functions, methods};
use crate::world::{PROGRAM, World};

const REACHED: &str = "a function or class Python reaches cannot take, return or hold";

const IN_CLASS: &str = "hold it in a class of the module and take `inout[...]` of that class";

const INSIDE: &str = "call it from a function of the module, or leave it out of `__all__`";

const OTHERS: &str = "list in `__all__` only the functions and classes that do not";

struct Refused {
    span: Span,
    text: String,
    help: String,
}

type Crosses = Result<(), Refused>;

fn is_open(name: &str) -> bool {
    !name.starts_with('_') && !name.contains(['$', APART])
}

fn refused<T>(span: Span, text: impl Into<String>, help: impl Into<String>) -> Result<T, Refused> {
    Err(Refused { span, text: text.into(), help: help.into() })
}

impl World<'_> {
    pub fn is_offered(&self, name: &str) -> bool {
        let listed = &self.units[PROGRAM].found.exported;
        if listed.is_empty() { is_open(name) } else { listed.contains(name) }
    }

    fn holds_changing(&self, of: &Type) -> Option<Type> {
        let class = of.class()?;
        let args = &self.infos[large(class.0)].args;
        args.iter().find(|arg| !self.classes.is_shared(arg)).cloned()
    }

    fn is_container(&self, class: ClassId) -> Option<&str> {
        let decl = &self.class_decls[self.infos[large(class.0)].decl];
        let name = &*decl.decl.name;
        (!decl.in_program()).then_some(name).filter(|name| ["list", "dict", "set"].contains(name))
    }

    fn told_changed(&self, func: FuncId, param: &ParamType) -> Crosses {
        let func = self.func(func);
        let of = &param.kind;
        let is_own = of.class().is_some_and(|class| {
            self.class_decls[self.infos[large(class.0)].decl].in_program() && self.members_of(class).is_none()
        });
        if param.mode != Mode::Change || is_own {
            return Ok(());
        }
        let is_kept = of.class().is_some_and(|class| self.is_container(class).is_some());
        let goes_on = func.result.as_ref().is_some_and(|result| self.classes.is_iterator(result));
        let (why, help) = if !is_kept {
            let why = "a call from Python cannot give the caller's variable a new value".to_owned();
            (why, "return the new value".to_owned())
        } else if let Some(held) = self.holds_changing(of) {
            let why = format!("writing it back would leave a copy in place of each {held} the caller holds");
            (why, format!("return the changed value, or {IN_CLASS}"))
        } else if goes_on {
            let why = "the generator goes on after the call, when nothing writes it back".to_owned();
            (why, format!("yield the changed value, or {IN_CLASS}"))
        } else {
            return Ok(());
        };
        let name = &func.name;
        let text =
            format!("`{name}` cannot be called from Python: `{}` is inout {of}, and {why}", param.name);
        refused(func.span, text, help)
    }

    fn told_waiting(&self, id: FuncId, params: &[ParamType]) -> Crosses {
        let func = self.func(id);
        let Some(decl) = func.decl.filter(|decl| decl.is_async) else {
            return Ok(());
        };
        let (name, exprs) = (&func.name, &self.units[func.scope.unit].module.exprs);
        let (text, help) = if has_yield(exprs, &decl.body) {
            let text = format!(
                "`{name}` is an async generator, and Python cannot call one in an extension module yet"
            );
            (text, "give Python an `async def` that returns the values as a list")
        } else if let Some(param) = params.iter().find(|param| param.mode == Mode::Change) {
            let text = format!(
                "`{name}` is a coroutine that changes `{}`, and Python may use it while the coroutine waits",
                param.name
            );
            (text, "return the changed value instead")
        } else {
            return Ok(());
        };
        refused(func.span, text, format!("{help}, or start its name with `_`"))
    }

    fn told_default(&self, func: &Func, param: &ParamType) -> Crosses {
        let is_function = param.kind.members().iter().any(|one| self.classes.is_closure(one));
        let written = func.decl.iter().flat_map(|decl| &decl.params).find(|one| one.name == param.name);
        let Some(Start::Value(at)) = param.default.as_ref().filter(|_| is_function) else {
            return Ok(());
        };
        let found = &self.units[func.scope.unit].found;
        let value = at.checked_sub(self.units[func.scope.unit].values).and_then(|at| found.values.get(at));
        let id = value.map(|value| value.written).or_else(|| written.and_then(|one| one.default));
        let span = id.map_or(func.span, |id| self.units[func.scope.unit].module.exprs[id].span);
        let text = format!(
            "`{}` is called from Python, and its default is the function `{}`, which stays in the module",
            func.name,
            self.input.sources.text(span)
        );
        refused(span, text, "take `None` as the default and test for it")
    }

    fn crosses_call(&self, id: FuncId, entered: &mut BTreeSet<ClassId>) -> Crosses {
        let func = self.func(id);
        let (Some(params), Some(result)) = (&func.params, &func.result) else {
            return Ok(());
        };
        let own = usize::from(func.home.is_some() && func.scope.own.is_some());
        let params = &params[own.min(params.len())..];
        self.told_waiting(id, params)?;
        params.iter().try_for_each(|param| self.told_changed(id, param))?;
        for param in params {
            self.told_default(func, param)?;
            self.crosses(&param.kind, func.span, entered)?;
        }
        let item = result.class().filter(|_| self.classes.is_iterator(result));
        match item.and_then(|class| self.infos[large(class.0)].args.first()) {
            Some(item) => self.crosses(item, func.span, entered),
            None if item.is_some() => Ok(()),
            None => self.crosses(result, func.span, entered),
        }
    }

    fn crosses(&self, of: &Type, span: Span, entered: &mut BTreeSet<ClassId>) -> Crosses {
        let of = crate::func::lent::inside(of);
        if let Type::Union(all) | Type::Tuple(all) = of {
            return all.iter().try_for_each(|one| self.crosses(one, span, entered));
        }
        let Some(class) = of.class() else {
            return Ok(());
        };
        if let Some(func) = self.func_type(of) {
            if func.params.iter().any(|(mode, _)| *mode == Mode::Change) {
                let text = format!(
                    "a function of Python only reads what the module gives it, so it cannot be {func}"
                );
                return refused(span, text, INSIDE);
            }
            let parts = func.params.iter().map(|(_, of)| of).chain([&func.result]);
            return parts.into_iter().try_for_each(|one| self.crosses(one, span, entered));
        }
        let info = &self.infos[large(class.0)];
        if self.is_error_class(info.decl) && info.args.is_empty() {
            return Ok(());
        }
        let decl = &self.class_decls[info.decl];
        if !decl.in_program() {
            return if self.is_container(class).is_some() {
                info.args.iter().try_for_each(|one| self.crosses(one, span, entered))
            } else {
                Ok(())
            };
        }
        self.told_shape(of, class)?;
        self.crosses_class(class, entered)
    }

    fn told_shape(&self, of: &Type, class: ClassId) -> Crosses {
        let info = &self.infos[large(class.0)];
        let span = self.class_span(info.decl);
        if self.builds_members(class) {
            let help = format!("pass its `value` across, and build the member with `{of}(value)` inside");
            let text = format!("`{of}` is an enum whose members call its `__init__`, and {REACHED} one yet");
            return refused(span, text, help);
        }
        let is_open = matches!(of, Type::Class(..)) && self.classes[class].is_open;
        if self.classes[class].is_protocol || (is_open && self.crosses_as_class(of).is_none()) {
            let held = if self.classes[class].is_protocol { "is a protocol" } else { "has subclasses" };
            let text = format!("`{of}` {held}, and {REACHED} an object that may be any of them yet");
            return refused(span, text, OTHERS);
        }
        if !info.args.is_empty() {
            let text = format!("`{of}` is a copy of a generic class, and {REACHED} one yet");
            return refused(span, text, OTHERS);
        }
        Ok(())
    }

    pub(crate) fn program_class(&self, own: &Type) -> Option<Span> {
        let decl = self.infos[large(own.class()?.0)].decl;
        (self.class_decls[decl].unit == PROGRAM).then(|| self.class_span(decl))
    }

    fn class_span(&self, decl: usize) -> Span {
        let (class, span) = self.units[PROGRAM].found.classes[decl];
        self.past_decorators(&class.decorators, span)
    }

    fn crosses_class(&self, class: ClassId, entered: &mut BTreeSet<ClassId>) -> Crosses {
        if !entered.insert(class) {
            return Ok(());
        }
        let at = self.infos[large(class.0)].decl;
        let (span, name) = (self.class_span(at), &self.class_decls[at].decl.name);
        if self.abstract_method(class).is_some() && !self.classes[class].is_open {
            let help = "list in `__all__` only the classes that implement every abstract method";
            return refused(span, format!("`{name}` is abstract, and Python could build one"), help);
        }
        if self.is_keyed(at) {
            let text =
                format!("`{name}` is a TypedDict, which Python would get as a class and not as a dict");
            return refused(span, text, "keep it inside the module and pass the values it holds across");
        }
        self.told_specials(class, name)?;
        for field in &self.classes[class].fields {
            self.crosses(&field.kind, span, entered)?;
        }
        let ids = (0..self.funcs.len()).map(|id| FuncId(small(id)));
        let is_shown = |id: &FuncId| {
            let func = self.func(*id);
            let is_special = func.name.starts_with("__") && func.name.ends_with("__");
            func.home == Some(at) && func.decl.is_some() && (is_special || is_open(&func.name))
        };
        ids.filter(is_shown).try_for_each(|id| self.crosses_call(id, entered))
    }

    fn told_specials(&self, class: ClassId, name: &str) -> Crosses {
        let at = self.infos[large(class.0)].decl;
        for func in self.funcs.iter().filter(|func| func.home == Some(at) && func.decl.is_some()) {
            if *func.name == *"__del__" {
                let text = format!(
                    "`{name}` crosses into Python, which gets a copy of each object, and `__del__` would run for \
                     every copy"
                );
                let help = format!(
                    "write `__enter__` and `__exit__` in place of `__del__`, or keep `{name}` inside the module"
                );
                return refused(func.span, text, help);
            }
            let result = func.result.as_ref().filter(|result| !self.classes.is_iterator(result));
            if *func.name == *"__iter__"
                && let Some(result) = result.filter(|result| result.class() != Some(class))
            {
                let text =
                    format!("`{name}.__iter__` returns {result}, and Python asks `__iter__` for an iterator");
                return refused(func.span, text, "write it as a generator that yields each item");
            }
        }
        Ok(())
    }

    fn told_crossing(&mut self, told: Crosses) {
        if let Err(Refused { span, text, help }) = told
            && !self.errors.iter().any(|one| one.span == span && one.message == text)
        {
            self.error_with(Code::InvalidExport, span, text, Fix::help(help));
        }
    }

    fn crosses_generic(&self, name: &str, span: Span, (made, help): (&str, &str)) -> Crosses {
        if !self.units[PROGRAM].found.exported.contains(name) {
            return Ok(());
        }
        let text =
            format!("`{name}` is generic, so typethon compiles a copy only for the types the module {made}");
        refused(span, text, help)
    }

    pub fn told_exports(&mut self) {
        if self.input.is_program || !self.errors.is_empty() {
            return;
        }
        let mut entered = BTreeSet::new();
        for at in 0..self.units[PROGRAM].found.functions.len() {
            let told = self.exported_function(at, &mut entered);
            self.told_crossing(told);
        }
        for at in 0..self.classes_of(PROGRAM) {
            let told = self.exported_class(at, &mut entered);
            self.told_crossing(told);
        }
    }

    pub fn exports(&self) -> Vec<FuncId> {
        let found = &self.units[PROGRAM].found;
        let function = |(at, (decl, _)): (usize, &(&ast::Function, _))| {
            let key = Key::Function { unit: PROGRAM, at, args: Vec::new() };
            self.made.get(&key).copied().filter(|_| self.is_offered(&decl.name) && !self.is_generic(0, decl))
        };
        found.functions.iter().enumerate().filter_map(function).collect()
    }

    pub fn is_bare(&self, id: FuncId) -> bool {
        let func = self.func(id);
        let is_plain = |param: &ParamType| {
            param.kind.is_bare()
                && !matches!(param.default, Some(Start::Value(_)))
                && !matches!(param.passing, ast::Passing::Rest | ast::Passing::Named)
        };
        func.params.iter().flatten().all(is_plain) && func.result.as_ref().is_none_or(Type::is_bare)
    }

    pub fn twin(&self, of: &Type) -> Option<ClassId> {
        let class = of.class()?;
        let is_ours = self.class_decls[self.infos[large(class.0)].decl].in_program();
        (!is_ours && self.find_method(class, methods::SENT_OUT).is_some()).then_some(class)
    }

    pub fn crosses_as_object(&self, of: &Type) -> Option<ClassId> {
        self.crosses_as_class(of).filter(|class| !self.is_value(*class))
    }

    pub fn crosses_as_value(&self, of: &Type) -> Option<ClassId> {
        self.crosses_as_class(of).filter(|class| self.is_value(*class))
    }

    pub fn crosses_as_class(&self, of: &Type) -> Option<ClassId> {
        let class = of.class()?;
        let info = &self.infos[large(class.0)];
        let (decl, known) = (&self.class_decls[info.decl], &self.classes[class]);
        let is_open = known.is_open || decl.is_open;
        let is_lost =
            is_open && (known.is_mixed || self.is_error_class(info.decl) || !self.is_whole_family(info.decl));
        let is_many = !info.args.is_empty() || known.is_protocol || is_lost;
        let is_keyed = info.data.is_some_and(|data| data.is_keyed);
        (decl.in_program() && !is_many && !is_keyed && self.is_whole(class)).then_some(class)
    }

    pub fn is_sent_error(&self, class: ClassId) -> bool {
        let info = &self.infos[large(class.0)];
        self.is_error_class(info.decl)
            && info.args.is_empty()
            && info.data.is_none()
            && self.abstract_method(class).is_none()
    }

    pub fn program_errors(&mut self) -> Vec<(Name, ClassId)> {
        let mut out = Vec::new();
        for at in 0..self.class_decls.len() {
            let decl = &self.class_decls[at];
            let name = decl.decl.name.clone();
            if !self.in_language(decl.unit) && self.is_error_class(at) && self.class_vars(at).is_empty() {
                let class = self.class(at, Vec::new());
                out.extend(self.is_sent_error(class).then_some((name, class)));
            }
        }
        out
    }

    fn is_value(&self, class: ClassId) -> bool {
        self.members_of(class).is_some() || self.infos[large(class.0)].data.is_some_and(|data| data.is_record)
    }

    fn builds_members(&self, class: ClassId) -> bool {
        let builds = |name: &str| self.find_method(class, name).is_some();
        self.members_of(class).is_some() && (builds("__init__") || builds("__new__"))
    }

    fn is_whole(&self, class: ClassId) -> bool {
        !self.builds_members(class)
            && self.find_method(class, "__del__").is_none()
            && self.parts_left(class).is_empty()
            && (self.classes[class].is_open || self.abstract_method(class).is_none())
    }

    pub fn family_below(&self, decl: usize) -> Vec<usize> {
        let all = 0..self.class_decls.len();
        all.filter(|at| self.class_decls[*at].in_program() && self.lineage(*at).contains(&decl)).collect()
    }

    fn is_whole_family(&self, decl: usize) -> bool {
        let ends = |at: usize| self.class_decls[at].method_names().iter().any(|name| **name == *"__del__");
        let is_whole = |at: usize| self.class_vars(at).is_empty() && !self.lineage(at).into_iter().any(ends);
        self.family_below(decl).into_iter().all(is_whole)
    }

    pub fn held_as(&self, class: ClassId) -> Type {
        let mut at = class;
        while let Some(base) = self.classes[at].base
            && self.crosses_as_object(&self.own_type(base)).is_some()
        {
            at = base;
        }
        self.type_of(at)
    }

    pub fn offer_number(&mut self, class: ClassId) -> usize {
        if let Some(at) = self.offers.iter().position(|one| *one == class) {
            return at;
        }
        self.offers.push(class);
        self.offers.len() - 1
    }

    pub fn own_methods(&self, class: ClassId) -> Vec<Name> {
        let mut out: Vec<Name> = Vec::new();
        for at in self.lineage(self.infos[large(class.0)].decl) {
            let decl = &self.class_decls[at];
            for name in decl.method_names().into_iter().filter(|_| decl.in_program()) {
                if !out.contains(&name) {
                    out.push(name);
                }
            }
        }
        out.sort_by_key(|name| name.ends_with('='));
        out
    }

    pub fn exported_classes(&mut self) -> Vec<(Name, ClassId)> {
        let mut out = Vec::new();
        for at in 0..self.classes_of(PROGRAM) {
            let name = self.class_decls[at].decl.name.clone();
            if !self.is_offered(&name) || !self.class_vars(at).is_empty() {
                continue;
            }
            let class = self.class(at, Vec::new());
            out.extend(self.crosses_as_class(&self.own_type(class)).map(|class| (name, class)));
        }
        out
    }

    pub(crate) fn sends_functions(&self) -> bool {
        let has_class = self.units[PROGRAM].found.classes.iter().any(|(decl, _)| self.is_offered(&decl.name));
        !self.input.is_program && (has_class || self.exports().into_iter().any(|id| !self.is_bare(id)))
    }

    pub fn offered(&self) -> Offered {
        let (functions, others): (Vec<_>, Vec<_>) =
            self.exports().into_iter().partition(|id| self.is_bare(*id));
        let lost =
            others.into_iter().filter(|id| !self.sent.contains(id)).map(|id| self.func(id).name.clone());
        let found = self.units[PROGRAM].found.classes.iter().enumerate();
        let given = |at: usize| self.offers.iter().any(|one| self.infos[large(one.0)].decl == at);
        let classes = found.filter(|(at, _)| !given(*at)).map(|(_, (decl, _))| decl.name.clone());
        let left = lost.chain(classes.filter(|name| self.is_offered(name))).collect();
        let is_given = |func: &Func| func.adapts.as_ref().is_some_and(|adapt| adapt.is_outside);
        let ids = self.made.values().copied();
        let given: Vec<FuncId> = ids.filter(|id| is_given(self.func(*id))).collect();
        let calls = self.outside_calls();
        Offered { to_python: !self.input.is_program, functions, given, left, calls }
    }

    fn outside_calls(&self) -> [Option<FuncId>; 8] {
        let known = |helper: Helper| {
            let (unit, at) = self.library_function(helper.text())?;
            self.made.get(&Key::Function { unit, at, args: Vec::new() }).copied()
        };
        [
            known(functions::OUTSIDE_CALL),
            known(functions::OUTSIDE_END),
            known(functions::OUTSIDE_LEFT),
            known(functions::FRAME_BEGIN),
            known(functions::FRAME_STEP),
            known(functions::FRAME_ANSWER),
            known(functions::FRAME_END),
            known(functions::FRAME_LEFT),
        ]
    }

    fn exported_function(&self, at: usize, entered: &mut BTreeSet<ClassId>) -> Crosses {
        let (decl, _) = self.units[PROGRAM].found.functions[at];
        let key = Key::Function { unit: PROGRAM, at, args: Vec::new() };
        let Some(id) = self.made.get(&key).copied().filter(|_| self.is_offered(&decl.name)) else {
            return Ok(());
        };
        if !self.is_generic(0, decl) {
            return self.crosses_call(id, entered);
        }
        let help =
            "export a function that calls it with the types Python passes, and leave it out of `__all__`";
        self.crosses_generic(&decl.name, self.func(id).span, ("calls it with", help))
    }

    fn exported_class(&mut self, at: usize, entered: &mut BTreeSet<ClassId>) -> Crosses {
        let name = self.class_decls[at].decl.name.clone();
        let is_apart = self.is_error_class(at) || self.is_members(at) || self.is_protocol(at);
        if is_apart || !self.is_offered(&name) {
            return Ok(());
        }
        if !self.class_vars(at).is_empty() {
            let help = "export a class or function that holds the types Python passes";
            return self.crosses_generic(&name, self.class_span(at), ("uses", help));
        }
        let class = self.class(at, Vec::new());
        self.crosses_class(class, entered)
    }
}
