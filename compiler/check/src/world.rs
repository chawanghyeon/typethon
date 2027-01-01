use std::collections::{BTreeMap, BTreeSet};
use std::sync::Arc;

use resolve::{Bound, File, Resolved, resolve};
use types::syntax::diagnostics::{Code, Diagnostic, Fix, Sources, Span, large, small};
use types::syntax::{self as ast, ExprId as AstId, Name};
use types::{ClassId, Classes, Ends, Fails, FuncId, Function, Program, Signature, Type, Value};

use crate::classes::ClassInfo;
use crate::funcs::{Func, Key};
use crate::names::{Helper, classes, functions};
use crate::open_fields::OpenField;
use crate::protocols::is_stub;
use crate::reach::{Reach, Writes};
use crate::setters::ClassDecl;
use crate::{Checked, Failed, evidence, signatures};

pub struct Input<'a> {
    pub sources: &'a Sources,
    pub program: &'a ast::Module,
    pub library: &'a [ast::Module],
    pub modules: &'a [(Name, ast::Module)],
    pub is_program: bool,
    pub home_of: &'a dyn Fn(&str) -> Option<Name>,
}

pub(crate) struct Unit<'a> {
    pub(crate) module: &'a ast::Module,
    pub(crate) found: Resolved<'a>,
    pub(crate) classes: usize,
    pub(crate) values: usize,
}

pub(crate) struct Global {
    pub(crate) unit: usize,
    pub(crate) at: usize,
    pub(crate) kind: Option<Type>,
}

pub(crate) const PROGRAM: usize = 0;
pub(crate) const LIBRARY: usize = 1;

pub(crate) fn in_program(unit: usize) -> bool {
    unit == PROGRAM
}

pub(crate) struct World<'a> {
    pub(crate) input: Input<'a>,
    pub(crate) units: Vec<Unit<'a>>,
    pub(crate) funcs: Vec<Func<'a>>,
    pub(crate) made: BTreeMap<Key, FuncId>,
    pub(crate) symbols: BTreeSet<Name>,
    pub(crate) class_decls: Vec<ClassDecl<'a>>,
    pub(crate) reach: Option<Reach>,
    pub(crate) written: BTreeMap<Name, Arc<Writes>>,
    pub(crate) infos: Vec<ClassInfo>,
    pub(crate) classes: Classes,
    pub(crate) values: Vec<Global>,
    pub(crate) errors: Vec<Diagnostic>,
    pub(crate) lasting: Vec<Diagnostic>,
    pub(crate) done: Vec<Function>,
    pub(crate) virtuals: Vec<(ClassId, Name, Vec<Type>)>,
    pub(crate) asked: Vec<Option<Span>>,
    pub(crate) shaping: Vec<(usize, Option<Span>)>,
    pub(crate) naming: Vec<(usize, AstId)>,
    pub(crate) recursive: BTreeSet<(usize, AstId)>,
    pub(crate) told_alias: BTreeSet<(usize, AstId)>,
    pub(crate) refused: BTreeSet<usize>,
    pub(crate) loose: BTreeMap<usize, Vec<Name>>,
    pub(crate) lost: Option<Span>,
    pub(crate) lacked: BTreeSet<Name>,
    pub(crate) asking: Option<Span>,
    pub(crate) loading: Option<(Span, Option<Name>)>,
    pub(crate) changing: BTreeSet<(Span, Name)>,
    pub(crate) again: BTreeSet<FuncId>,
    pub(crate) as_tasks: BTreeSet<FuncId>,
    pub(crate) told: BTreeMap<(FuncId, Name), Type>,
    pub(crate) plain: BTreeMap<ClassId, ClassId>,
    pub(crate) has_parts: bool,
    pub(crate) open_fields: Vec<OpenField>,
    pub(crate) undeclared: Vec<(Span, Name)>,
    pub(crate) stored: BTreeMap<(ClassId, ClassId), Span>,
    pub(crate) library: BTreeMap<Name, (usize, Bound)>,
    pub(crate) modules: BTreeMap<Name, usize>,
}

pub fn check(input: Input) -> (Option<Program>, Vec<Diagnostic>) {
    let mut world = World {
        input,
        units: Vec::new(),
        funcs: Vec::new(),
        made: BTreeMap::new(),
        symbols: BTreeSet::new(),
        class_decls: Vec::new(),
        reach: None,
        written: BTreeMap::new(),
        infos: Vec::new(),
        classes: Classes::default(),
        values: Vec::new(),
        errors: Vec::new(),
        lasting: Vec::new(),
        done: Vec::new(),
        virtuals: Vec::new(),
        asked: Vec::new(),
        shaping: Vec::new(),
        naming: Vec::new(),
        recursive: BTreeSet::new(),
        told_alias: BTreeSet::new(),
        refused: BTreeSet::new(),
        loose: BTreeMap::new(),
        lost: None,
        lacked: BTreeSet::new(),
        asking: None,
        loading: None,
        changing: BTreeSet::new(),
        again: BTreeSet::new(),
        as_tasks: BTreeSet::new(),
        told: BTreeMap::new(),
        plain: BTreeMap::new(),
        has_parts: false,
        open_fields: Vec::new(),
        undeclared: Vec::new(),
        stored: BTreeMap::new(),
        library: BTreeMap::new(),
        modules: BTreeMap::new(),
    };
    world.unit(world.input.program, world.input.is_program);
    let library = world.input.library;
    for module in library {
        world.unit(module, false);
        world.offer();
    }
    world.names_known();
    let modules = world.input.modules;
    for (name, module) in modules {
        world.modules.insert(name.clone(), world.units.len());
        world.unit(module, false);
    }
    world.open_classes();
    world.annotations_ready();
    world.imports_known();
    world.defaults_ready();
    world.decorator_imports();
    world.class_rules();
    let own = world.declare_functions();
    signatures::values(&mut world);
    let starts = world.start();
    for at in 0..world.classes_of(PROGRAM) {
        world.whole_class(at);
    }
    for at in 0..own {
        world.function(FuncId(small(at)));
    }
    world.no_whole_selves();
    let entry = world.entry();
    world.reach_virtuals();
    signatures::missing(&mut world);
    world.told_open_fields();
    world.told_exports();
    world.finished((entry, starts))
}

impl<'a> World<'a> {
    fn unit(&mut self, module: &'a ast::Module, is_program: bool) {
        let mut file = File { module, sources: self.input.sources, is_program, errors: Vec::new() };
        let found = resolve(&mut file);
        self.errors.append(&mut file.errors);
        let unit = self.units.len();
        let (classes, values) = (self.class_decls.len(), self.values.len());
        for (decl, _) in &found.classes {
            self.class_decls.push(ClassDecl::new(unit, &module.exprs, decl));
        }
        for at in 0..found.values.len() {
            self.values.push(Global { unit, at, kind: None });
        }
        self.units.push(Unit { module, found, classes, values });
    }

    fn offer(&mut self) {
        let unit = self.units.len() - 1;
        let found = &self.units[unit].found;
        let functions = found.functions.iter().map(|(decl, _)| &decl.name);
        for name in functions.chain(found.classes.iter().map(|(decl, _)| &decl.name)) {
            if let Some(bound) = found.bound(name) {
                self.library.insert(name.clone(), (unit, bound.clone()));
            }
        }
    }

    pub(crate) fn module_unit(&self, unit: usize, name: &str) -> Option<usize> {
        match self.units[unit].found.bound(name) {
            Some(Bound::Module(module)) => self.modules.get(module).copied(),
            _ => None,
        }
    }

    pub(crate) fn member(&self, unit: usize, name: &str) -> Option<(usize, Bound)> {
        let is_seen = self.units[unit].found.exported.contains(name);
        is_seen.then(|| self.bound(unit, name)).flatten()
    }

    pub(crate) fn classes_of(&self, unit: usize) -> usize {
        self.units[unit].found.classes.len()
    }

    pub(crate) fn bound(&self, unit: usize, name: &str) -> Option<(usize, Bound)> {
        if let Some(bound) = self.units[unit].found.bound(name) {
            let from = match bound {
                Bound::From(module, what) => self.modules.get(module).map(|home| (*home, what)),
                _ => None,
            };
            let known = from.and_then(|(home, what)| self.member(home, what));
            let known = known.unwrap_or_else(|| (unit, bound.clone()));
            return Some(self.second_named(&known).unwrap_or(known));
        }
        let (home, bound) = self.library.get(name)?;
        let is_seen = !in_program(unit) || self.units[*home].found.exported.contains(name);
        is_seen.then(|| (*home, bound.clone()))
    }

    fn second_named(&self, (unit, bound): &(usize, Bound)) -> Option<(usize, Bound)> {
        let Bound::Alias(id) = bound else {
            return None;
        };
        let ast::ExprKind::Name(name) = &self.units[*unit].module.exprs[*id].kind else {
            return None;
        };
        let known = self.bound(*unit, name)?;
        matches!(known.1, Bound::Function(_) | Bound::Class(_)).then_some(known)
    }

    pub(crate) fn special(&self, unit: usize, name: &str) -> Option<Name> {
        match self.units[unit].found.bound(name) {
            Some(Bound::From(_, what)) => Some(what.clone()),
            _ => None,
        }
    }

    pub(crate) fn library(&mut self, helper: Helper) -> Checked<FuncId> {
        self.library_for(helper, Vec::new())
    }

    pub(crate) fn library_for(&mut self, helper: Helper, args: Vec<Type>) -> Checked<FuncId> {
        self.library_called(helper.text(), args)
    }

    pub(crate) fn library_called(&mut self, name: &str, args: Vec<Type>) -> Checked<FuncId> {
        match self.library.get(name).cloned() {
            Some((unit, Bound::Function(at))) => self.instance(unit, at, args),
            _ => {
                let span = self.input.program.span.at_start();
                self.error(Code::UnresolvedReference, span, format!("the library has no `{name}`"));
                Err(Failed)
            }
        }
    }

    pub(crate) fn has_library(&self, name: &str) -> bool {
        self.library_function(name).is_some()
    }

    pub(crate) fn library_function(&self, name: &str) -> Option<(usize, usize)> {
        match self.library.get(name) {
            Some((unit, Bound::Function(at))) => Some((*unit, *at)),
            _ => None,
        }
    }

    pub(crate) fn library_class(&self, name: &str) -> Option<usize> {
        match self.library.get(name) {
            Some((unit, Bound::Class(at))) => Some(self.units[*unit].classes + at),
            _ => None,
        }
    }

    pub(crate) fn value_name(&self, at: usize) -> Name {
        let value = &self.values[at];
        self.units[value.unit].found.values[value.at].name.clone()
    }

    pub(crate) fn stops(&mut self, is_async: bool, waits: bool) -> Vec<(ClassId, FuncId)> {
        let all: &[(&str, Helper)] = match (is_async, waits) {
            (false, _) => &[("StopIteration", functions::FAIL_STOPPED)],
            (true, true) => &[("StopIteration", functions::FAIL_STOPPED_WAIT)],
            (true, false) => &[
                ("StopIteration", functions::FAIL_STOPPED_ASYNC),
                ("StopAsyncIteration", functions::FAIL_STOPPED_EACH),
            ],
        };
        let mut out = Vec::new();
        for (class, fails) in all {
            let class = self.library_class(class).and_then(|decl| self.class_type(decl, Vec::new()).class());
            if let (Some(class), Ok(fails)) = (class, self.library(*fails)) {
                self.at_least_checked(fails);
                out.push((class, fails));
            }
        }
        out
    }

    fn fails(&mut self) -> Checked<Fails> {
        Ok(Fails {
            too_big: self.library(functions::FAIL_TOO_BIG)?,
            int_by_zero: self.library(functions::FAIL_INT_BY_ZERO)?,
            modulo_by_zero: self.library(functions::FAIL_MODULO_BY_ZERO)?,
            float_by_zero: self.library(functions::FAIL_FLOAT_BY_ZERO)?,
            too_deep: self.library(functions::FAIL_TOO_DEEP)?,
            closed: self.library(functions::FAIL_CLOSED)?,
            last_words: self.library(functions::LAST_WORDS)?,
        })
    }

    fn finished(
        mut self,
        (entry, starts): (Option<FuncId>, Option<FuncId>),
    ) -> (Option<Program>, Vec<Diagnostic>) {
        let fails = self.fails();
        if let Ok(fails) = &fails {
            let all = [fails.too_big, fails.int_by_zero, fails.modulo_by_zero, fails.float_by_zero];
            all.into_iter()
                .chain([fails.too_deep, fails.closed, fails.last_words])
                .for_each(|id| self.function(id));
        }
        let error = self.library_class(classes::BASE_EXCEPTION).map(|decl| self.class_type(decl, Vec::new()));
        let mut seen = 0;
        while let Some(class) = self.classes.0.get(seen) {
            let made = [class.ends, class.copies];
            let is_known =
                !self.infos[seen].args.iter().any(|arg| arg.is_unknown() || self.is_open_type(arg));
            made.into_iter().flatten().filter(|_| is_known).for_each(|id| self.function(id));
            seen += 1;
        }
        self.reach_virtuals();
        self.check_bases();
        self.told_other_fields();
        self.check_stored();
        self.declare_globals_together();
        self.told_unset();
        self.told_lent_parts();
        self.errors.append(&mut self.lasting);
        if let (Some(span), true) = (self.lost, self.errors.is_empty()) {
            self.error(Code::UnsupportedSyntax, span, "typethon cannot compile this yet");
        }
        self.errors.sort_by_key(|e| (e.span.file, e.span.start));
        self.errors.dedup_by(|a, b| a.span == b.span && a.message == b.message);
        let (Ok(fails), Some(error)) = (fails, error) else {
            return (None, self.errors);
        };
        self.erase();
        let funcs = &self.funcs;
        self.done.retain(|done| {
            let func = &funcs[large(done.id.0)];
            func.is_whole()
        });
        self.drop_unused(&fails);
        let gives: Vec<_> = (0..self.funcs.len()).map(|at| self.gives_of(FuncId(small(at)))).collect();
        let written: BTreeSet<_> = self.done.iter().map(|done| done.id).collect();
        let mut signatures = Vec::new();
        for (at, (func, gives)) in self.funcs.iter().zip(gives).enumerate() {
            signatures.push(Signature {
                name: func.name.clone(),
                symbol: func.symbol.clone(),
                span: func.span,
                params: func.params.clone().unwrap_or_default(),
                result: func.result.clone().unwrap_or(Type::None),
                lends: func.lends,
                is_adapter: func.adapts.is_some(),
                is_rare: !func.scope.in_program()
                    && func.has(&self.units[func.scope.unit].module.exprs, "rare"),
                captured: func.captured,
                is_native: !written.contains(&FuncId(small(at))),
                yields: func.result.as_ref().is_some_and(|result| self.classes.is_iterator(result)),
                gives,
            });
        }
        let values = self.values.iter().map(|value| self.value(value)).collect();
        let copied = self.copied();
        let owned = self.owned_instead();
        let offered = self.offered();
        let (functions, classes, errors) = (self.done, self.classes, self.errors);
        let ends = Ends::default();
        let program = Program {
            signatures,
            functions,
            classes,
            values,
            entry,
            starts,
            ends,
            fails,
            error,
            offered,
            copied,
            owned,
        };
        (Some(program), errors)
    }

    fn value(&self, global: &Global) -> Value {
        let unit = &self.units[global.unit];
        let written = &unit.found.values[global.at];
        Value {
            name: written.name.clone(),
            start: written.start.clone(),
            kind: global.kind.clone().unwrap_or(Type::Unknown),
            changes: written.changes,
            is_library: !in_program(global.unit),
            span: unit.module.exprs[written.target].span,
        }
    }

    pub(crate) fn text(&self, unit: usize, id: AstId) -> &'a str {
        self.input.sources.text(self.units[unit].module.exprs[id].span)
    }

    pub(crate) fn error(&mut self, code: Code, span: Span, text: impl Into<String>) {
        self.errors.push(Diagnostic::new(code, span, text));
    }

    pub(crate) fn error_with(&mut self, code: Code, span: Span, text: impl Into<String>, fix: Fix) {
        self.errors.push(Diagnostic::new(code, span, text).with(fix));
    }

    pub(crate) fn asked_at<T>(&mut self, span: Span, work: impl FnOnce(&mut Self) -> T) -> T {
        let asking = self.asking;
        if span.in_program() {
            self.asking = Some(span);
        }
        let made = work(self);
        self.asking = asking;
        made
    }

    pub(crate) fn func(&self, id: FuncId) -> &Func<'a> {
        &self.funcs[large(id.0)]
    }

    pub(crate) fn func_mut(&mut self, id: FuncId) -> &mut Func<'a> {
        &mut self.funcs[large(id.0)]
    }

    pub(crate) fn passed(&mut self, id: FuncId, at: usize, kind: Type) {
        if let Some(param) = self.func_mut(id).passed.get_mut(at)
            && !param.contains(&kind)
        {
            param.push(kind);
        }
    }

    pub(crate) fn shown_result(&self, id: FuncId) -> Option<Type> {
        let func = self.func(id);
        let is_overridden = func.home.is_some_and(|home| !self.overriding(home, &func.name).is_empty());
        let is_stub = is_stub(&self.units[func.scope.unit].module.exprs, func.body);
        if is_stub && is_overridden { None } else { evidence::shown_result(self, large(id.0)) }
    }
}
