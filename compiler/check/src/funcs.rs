use std::hash::{DefaultHasher, Hash, Hasher};

use resolve::{Bound, Load};
use types::syntax::diagnostics::{Span, large, small};
use types::syntax::{self as ast, ExprKind, Name, StmtKind};
use types::{ClassId, FuncId, Mode, ParamType, Type};

use crate::context::FnCx;
use crate::functions::Adapt;
use crate::names::classes;
use crate::nested::Nested;
use crate::world::in_program;
use crate::world::{LIBRARY, PROGRAM, World};
use crate::{Checked, Failed, signatures};

#[derive(Clone, Copy, PartialEq, Eq)]
pub(crate) enum State {
    Waiting,
    Running,
    Done,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub(crate) enum Derive {
    Equal,
    Same,
    SameWithin(ClassId),
    Hash,
    Less,
    LessEq,
    Show,
    Text,
    Call,
    Name,
    Number,
    Label,
    Part(u32),
    Value,
    Named,
    Find,
}

#[derive(Clone, PartialEq, Eq, PartialOrd, Ord)]
pub(crate) enum Key {
    Function { unit: usize, at: usize, args: Vec<Type> },
    Method { owner: ClassId, home: usize, at: usize, args: Vec<Type> },
    Derived(Derive, Type),
    Nested { owner: FuncId, at: u32, kinds: Vec<Type> },
    Adapter { owner: FuncId, class: ClassId },
}

#[derive(Clone, Default)]
pub(crate) struct Scope {
    pub(crate) unit: usize,
    pub(crate) vars: Vec<(Name, Type)>,
    pub(crate) own: Option<Type>,
}

impl Scope {
    pub(crate) fn in_program(&self) -> bool {
        in_program(self.unit)
    }
}

pub(crate) struct Func<'a> {
    pub(crate) scope: Scope,
    pub(crate) name: Name,
    pub(crate) symbol: Name,
    pub(crate) span: Span,
    pub(crate) decl: Option<&'a ast::Function>,
    pub(crate) body: &'a [ast::Stmt],
    pub(crate) derived: Option<(Derive, Type)>,
    pub(crate) home: Option<usize>,
    pub(crate) params: Option<Vec<ParamType>>,
    pub(crate) result: Option<Type>,
    pub(crate) lends: bool,
    pub(crate) state: State,
    pub(crate) passed: Vec<Vec<Type>>,
    pub(crate) around: Vec<Nested<'a>>,
    pub(crate) captured: usize,
    pub(crate) is_met: bool,
    pub(crate) is_told: bool,
    pub(crate) is_broken: bool,
    pub(crate) is_vague: bool,
    pub(crate) adapts: Option<Adapt>,
    pub(crate) waits: bool,
    pub(crate) loads: Vec<Name>,
    pub(crate) asked: Option<Span>,
}

impl<'a> Func<'a> {
    pub(crate) fn new(scope: Scope, name: Name, span: Span) -> Self {
        Self {
            scope,
            symbol: name.clone(),
            name,
            span,
            decl: None,
            body: &[],
            derived: None,
            home: None,
            params: Some(Vec::new()),
            result: Some(Type::None),
            lends: false,
            state: State::Waiting,
            passed: Vec::new(),
            around: Vec::new(),
            captured: 0,
            is_met: false,
            is_told: false,
            is_broken: false,
            is_vague: false,
            adapts: None,
            waits: false,
            loads: Vec::new(),
            asked: None,
        }
    }

    pub(crate) fn written(scope: Scope, decl: &'a ast::Function, span: Span) -> Self {
        let mut func = Self::new(scope, decl.name.clone(), span);
        func.decl = Some(decl);
        func.body = &decl.body;
        func.params = None;
        func.result = None;
        func.passed = vec![Vec::new(); decl.params.len()];
        func
    }

    pub(crate) fn is_written(&self) -> bool {
        self.scope.in_program() && self.decl.is_some_and(|decl| !decl.name.starts_with('<'))
    }

    pub(crate) fn is_whole(&self) -> bool {
        let is_open = self.scope.vars.iter().any(|(_, kind)| kind.is_unknown());
        !self.is_broken && !self.is_vague && !is_open
    }

    pub(crate) fn is_async(&self) -> bool {
        self.waits || self.decl.is_some_and(|decl| decl.is_async)
    }

    pub(crate) fn makes(&self) -> bool {
        self.home.is_some() && &*self.name == "__init__"
    }

    pub(crate) fn has(&self, exprs: &ast::Exprs, decorator: &str) -> bool {
        self.decl.is_some_and(|decl| has(exprs, &decl.decorators, decorator))
    }
}

pub(crate) const SHOWS: &str = "$show";
pub(crate) const NAMES: &str = "$name";
pub(crate) const NUMBERS: &str = "$number";
pub(crate) const EQUALS: &str = "$equal";

pub(crate) fn has(exprs: &ast::Exprs, decorators: &[ast::ExprId], name: &str) -> bool {
    decorators.iter().any(|id| match &exprs[*id].kind {
        ExprKind::Name(n) => **n == *name,
        ExprKind::Call(call) => matches!(&exprs[call.callee].kind, ExprKind::Name(n) if **n == *name),
        ExprKind::Attribute(_, n) => **n == *name,
        _ => false,
    })
}

impl<'a> World<'a> {
    pub(crate) fn declare_functions(&mut self) -> usize {
        for at in 0..self.units[PROGRAM].found.functions.len() {
            let (decl, span) = self.units[PROGRAM].found.functions[at];
            let scope = Scope::default();
            let id = self.push(
                Key::Function { unit: PROGRAM, at, args: Vec::new() },
                Func::written(scope, decl, span),
            );
            if !self.is_generic(0, decl) {
                signatures::collect(self, id);
            } else {
                self.func_mut(id).state = State::Done;
            }
        }
        self.funcs.len()
    }

    pub(crate) fn is_generic(&self, unit: usize, decl: &ast::Function) -> bool {
        !self.vars_of(unit, decl).is_empty()
    }

    pub(crate) fn vars_of(&self, unit: usize, decl: &ast::Function) -> Vec<Name> {
        let mut found: Vec<Name> = decl.vars.iter().map(|var| var.name.clone()).collect();
        let written = decl.params.iter().filter_map(|param| param.annotation).chain(decl.result);
        for id in written {
            self.vars_in(unit, id, &mut found);
        }
        found
    }

    pub(crate) fn vars_in(&self, unit: usize, id: ast::ExprId, found: &mut Vec<Name>) {
        let exprs = &self.units[unit].module.exprs;
        crate::flow::walk(exprs, id, &mut |id| {
            if let ExprKind::Name(name) = &exprs[id].kind
                && matches!(self.units[unit].found.bound(name), Some(Bound::Var(_)))
                && !found.contains(name)
            {
                found.push(name.clone());
            }
        });
    }

    fn symbol(&mut self, key: &Key, name: &str) -> Name {
        let listed = |all: &[Type]| all.iter().map(|one| format!("{one} ")).collect::<String>();
        let owner = |owner: &FuncId| self.funcs[large(owner.0)].symbol.clone();
        let about = match key {
            Key::Function { unit, args, .. } => format!("{unit} {}", listed(args)),
            Key::Method { owner, args, .. } => format!("{}.{}", self.classes[*owner].name, listed(args)),
            Key::Derived(how, of) => format!("{how:?} {of}"),
            Key::Nested { owner: around, kinds, .. } => format!("{}.{}", owner(around), listed(kinds)),
            Key::Adapter { owner: around, class } => {
                format!("{} {}", owner(around), self.classes[*class].name)
            }
        };
        let mut hasher = DefaultHasher::new();
        about.hash(&mut hasher);
        let mut mark = hasher.finish();
        loop {
            let symbol = Name::from(format!("{name}.{mark:x}"));
            if self.symbols.insert(symbol.clone()) {
                return symbol;
            }
            mark = mark.wrapping_add(1);
        }
    }

    pub(crate) fn push(&mut self, key: Key, mut func: Func<'a>) -> FuncId {
        let id = FuncId(small(self.funcs.len()));
        func.asked = self.asking;
        func.symbol = self.symbol(&key, &func.name);
        self.made.insert(key, id);
        self.funcs.push(func);
        id
    }

    pub(crate) fn plain(&mut self, unit: usize, at: usize) -> Checked<FuncId> {
        self.instance(unit, at, Vec::new())
    }

    pub(crate) fn instance(&mut self, unit: usize, at: usize, args: Vec<Type>) -> Checked<FuncId> {
        let key = Key::Function { unit, at, args };
        if let Some(id) = self.made.get(&key) {
            return Ok(*id);
        }
        let Key::Function { args, .. } = &key else {
            return Err(Failed);
        };
        let (decl, span) = self.units[unit].found.functions[at];
        let vars = self.vars_of(unit, decl).into_iter().zip(args.iter().cloned()).collect();
        let id = self.push(key, Func::written(Scope { unit, vars, own: None }, decl, span));
        signatures::collect(self, id);
        Ok(id)
    }

    pub(crate) fn derived(&mut self, how: Derive, of: &Type) -> FuncId {
        self.derived_as(how, of, (None, Type::None))
    }

    pub(crate) fn derived_as(
        &mut self,
        how: Derive,
        of: &Type,
        (takes, gives): (Option<Type>, Type),
    ) -> FuncId {
        let key = Key::Derived(how, of.clone());
        if let Some(id) = self.made.get(&key) {
            return *id;
        }
        let name = Name::from(format!("{how:?} {of}"));
        let mut func = Func::new(Scope { unit: LIBRARY, ..Scope::default() }, name, self.library_span());
        func.derived = Some((how, of.clone()));
        let param = |name: &str, kind: &Type, mode| ParamType {
            name: name.into(),
            kind: kind.clone(),
            mode,
            passing: ast::Passing::Position,
            default: None,
        };
        let mut params = vec![param("left", takes.as_ref().unwrap_or(of), Mode::Read)];
        match how {
            Derive::Same => {
                let wanted = of.class().map(|class| self.compares_with(class));
                params.push(param("right", &wanted.unwrap_or(Type::Unknown), Mode::Read));
            }
            Derive::SameWithin(class) => params.push(param("right", &self.type_of(class), Mode::Read)),
            Derive::Equal | Derive::Less | Derive::LessEq => params.push(param("right", of, Mode::Read)),
            Derive::Hash | Derive::Name | Derive::Number => {}
            Derive::Part(_) | Derive::Label | Derive::Value | Derive::Named | Derive::Find => {}
            Derive::Call => params = self.call_params(self.classes.bare(of), of).0,
            Derive::Show | Derive::Text => {
                params.extend(self.maker().map(|maker| param("out", &maker, Mode::Change)))
            }
        }
        func.params = Some(params);
        func.result = Some(match how {
            Derive::Equal | Derive::Less | Derive::LessEq => Type::Bool,
            Derive::Same | Derive::SameWithin(_) => Type::Bool,
            Derive::Hash | Derive::Number => Type::Int,
            Derive::Name => Type::Str,
            Derive::Part(_) | Derive::Label | Derive::Value | Derive::Named | Derive::Find => gives,
            Derive::Call => self.call_params(self.classes.bare(of), of).1,
            Derive::Show | Derive::Text => Type::None,
        });
        let id = self.push(key, func);
        self.function(id);
        id
    }

    pub(crate) fn maker(&mut self) -> Option<Type> {
        let decl = self.library_class(classes::TEXT_MAKER)?;
        Some(self.class_type(decl, Vec::new()))
    }

    fn library_span(&self) -> Span {
        Span { file: 1, start: 0, end: 0 }
    }

    pub(crate) fn start(&mut self) -> Option<FuncId> {
        let computed =
            |value: &crate::world::Global| self.units[value.unit].found.values[value.at].start.is_none();
        let runs = self.units[PROGRAM].found.loads.iter().any(|one| matches!(one, Load::Run(..)));
        if !runs && !self.values.iter().any(computed) {
            return None;
        }
        let span = self.input.program.span;
        let func = Func::new(Scope::default(), "<module>".into(), span);
        let id = FuncId(small(self.funcs.len()));
        self.funcs.push(func);
        self.func_mut(id).state = State::Running;
        self.func_mut(id).symbol = "module.start".into();
        if let Some(done) = FnCx::new(self, id).run_values() {
            self.done.push(done);
        }
        Some(id)
    }

    pub(crate) fn entry(&mut self) -> Option<FuncId> {
        let body = self.units.first().and_then(|unit| unit.found.guard)?;
        if !self.input.is_program {
            return None;
        }
        let mut func = Func::new(Scope::default(), "<module>".into(), self.input.program.span);
        func.body = body;
        func.symbol = "module.guard".into();
        let id = FuncId(small(self.funcs.len()));
        self.funcs.push(func);
        self.function(id);
        Some(id)
    }

    pub(crate) fn function(&mut self, id: FuncId) {
        let func = self.func_mut(id);
        if func.state != State::Waiting || func.params.is_none() {
            return;
        }
        func.state = State::Running;
        let asked = func.asked.filter(|_| !func.scope.in_program());
        let asking = std::mem::replace(&mut self.asking, asked);
        let before = self.errors.len();
        if !self.is_raw(id) {
            match FnCx::checked(self, id) {
                Some(done) => self.done.push(done),
                None => self.note_lost(id),
            }
        }
        self.asking = asking;
        if let Some(asked) = asked {
            self.told_where_asked(before, asked);
        }
        if self.func(id).around.is_empty() {
            self.last(before);
        }
        self.func_mut(id).state = State::Done;
    }

    fn note_lost(&mut self, id: FuncId) {
        let span = self.func(id).span;
        self.lost.get_or_insert(span);
    }

    fn told_where_asked(&mut self, before: usize, asked: Span) {
        let found = self.errors.split_off(before);
        let inside = found.iter().position(|error| !error.span.in_program());
        for (at, mut error) in found.into_iter().enumerate() {
            if !error.span.in_program() {
                (error.span, error.fix) = (asked, error.fix.filter(|fix| fix.edits.is_empty()));
            }
            if error.span != asked || inside == Some(at) {
                self.errors.push(error);
            }
        }
    }

    pub(crate) fn is_raw(&self, id: FuncId) -> bool {
        let func = self.func(id);
        let exprs = &self.units[func.scope.unit].module.exprs;
        matches!(func.body, [ast::Stmt { kind: StmtKind::Expr(only), .. }]
            if !func.scope.in_program() && matches!(exprs[*only].kind, ExprKind::Ellipsis))
    }

    pub(crate) fn at_least_checked(&mut self, id: FuncId) -> &Func<'a> {
        self.function(id);
        &self.funcs[large(id.0)]
    }
}
