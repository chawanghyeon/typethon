use std::collections::HashMap;

use resolve::{File, Resolved, resolve};
use types::syntax::diagnostics::{Code, Diagnostic, Fix, Sources, Span, large, small};
use types::syntax::{self as ast, ExprId as AstId, Name};
use types::{FuncId, Function, ParamType, Program, Signature, Type, Value};

use crate::signatures;
use crate::stmts::FnCx;

pub struct Input<'a> {
    pub sources: &'a Sources,
    pub program: &'a ast::Module,
    pub library: &'a [ast::Module],
    pub is_program: bool,
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub(crate) enum State {
    Waiting,
    Running,
    Done,
}

pub(crate) struct Func<'a> {
    pub(crate) unit: usize,
    pub(crate) name: Name,
    pub(crate) span: Span,
    pub(crate) decl: Option<&'a ast::Function>,
    pub(crate) body: &'a [ast::Stmt],
    pub(crate) params: Option<Vec<ParamType>>,
    pub(crate) result: Option<Type>,
    pub(crate) state: State,
    pub(crate) passed: Vec<Vec<Type>>,
}

pub(crate) struct Unit<'a> {
    pub(crate) module: &'a ast::Module,
    pub(crate) found: Resolved<'a>,
    pub(crate) first: usize,
}

pub(crate) struct World<'a> {
    pub(crate) input: Input<'a>,
    pub(crate) units: Vec<Unit<'a>>,
    pub(crate) funcs: Vec<Func<'a>>,
    pub(crate) errors: Vec<Diagnostic>,
    library: HashMap<Name, FuncId>,
    done: Vec<Function>,
}

pub fn check(input: Input) -> Result<Program, Vec<Diagnostic>> {
    let mut world = World {
        input,
        units: Vec::new(),
        funcs: Vec::new(),
        errors: Vec::new(),
        library: HashMap::new(),
        done: Vec::new(),
    };
    world.unit(world.input.program, world.input.is_program);
    let own = world.funcs.len();
    let library = world.input.library;
    for module in library {
        world.unit(module, false);
    }
    for (at, func) in world.funcs.iter().enumerate().skip(own) {
        world.library.insert(func.name.clone(), FuncId(small(at)));
    }
    signatures::constants(&mut world);
    for at in 0..world.funcs.len() {
        signatures::collect(&mut world, at);
    }
    for at in 0..own {
        world.function(FuncId(small(at)));
    }
    let entry = world.entry();
    signatures::missing(&mut world, own);
    world.finished(entry, own)
}

impl<'a> World<'a> {
    fn unit(&mut self, module: &'a ast::Module, is_program: bool) {
        let mut file = File { module, sources: self.input.sources, is_program, errors: Vec::new() };
        let found = resolve(&mut file);
        self.errors.append(&mut file.errors);
        let unit = self.units.len();
        let first = self.funcs.len();
        for (decl, span) in &found.functions {
            self.funcs.push(Func {
                unit,
                name: decl.name.clone(),
                span: *span,
                decl: Some(decl),
                body: &decl.body,
                params: None,
                result: None,
                state: State::Waiting,
                passed: vec![Vec::new(); decl.params.len()],
            });
        }
        self.units.push(Unit { module, found, first });
    }

    fn entry(&mut self) -> Option<FuncId> {
        let body = self.units.first().and_then(|unit| unit.found.guard)?;
        if !self.input.is_program {
            return None;
        }
        let id = FuncId(small(self.funcs.len()));
        self.funcs.push(Func {
            unit: 0,
            name: "<module>".into(),
            span: self.input.program.span,
            decl: None,
            body,
            params: Some(Vec::new()),
            result: Some(Type::None),
            state: State::Waiting,
            passed: Vec::new(),
        });
        self.function(id);
        Some(id)
    }

    fn finished(mut self, entry: Option<FuncId>, own: usize) -> Result<Program, Vec<Diagnostic>> {
        if !self.errors.is_empty() {
            self.errors.sort_by_key(|e| (e.span.file, e.span.start));
            return Err(self.errors);
        }
        let mut signatures = Vec::new();
        for func in &self.funcs {
            signatures.push(Signature {
                name: func.name.clone(),
                span: func.span,
                params: func.params.clone().unwrap_or_default(),
                result: func.result.clone().unwrap_or(Type::None),
            });
        }
        let constants = self.units.first().map_or(&[][..], |unit| &unit.found.constants);
        let mut values = Vec::new();
        for constant in constants {
            let kind = signatures::literal_type(&constant.value);
            let (name, start) = (constant.name.clone(), constant.value.clone());
            values.push(Value { name, start, kind, changes: constant.changes });
        }
        Ok(Program { signatures, functions: self.done, values, entry, own })
    }

    pub(crate) fn function(&mut self, id: FuncId) {
        let func = &mut self.funcs[large(id.0)];
        if func.state != State::Waiting || func.params.is_none() {
            return;
        }
        func.state = State::Running;
        if !self.is_raw(id)
            && let Some(done) = FnCx::new(self, id).run()
        {
            self.done.push(done);
        }
        self.funcs[large(id.0)].state = State::Done;
    }

    fn is_raw(&self, id: FuncId) -> bool {
        let func = &self.funcs[large(id.0)];
        let exprs = &self.units[func.unit].module.exprs;
        matches!(func.body, [ast::Stmt { kind: ast::StmtKind::Expr(only), .. }]
            if func.unit > 0 && matches!(exprs[*only].kind, ast::ExprKind::Ellipsis))
    }

    pub(crate) fn library(&self, name: &str) -> Option<FuncId> {
        self.library.get(name).copied()
    }

    pub(crate) fn named(&self, unit: usize, name: &str) -> Option<FuncId> {
        let unit_found = &self.units[unit];
        let own = unit_found.found.function(name).map(|at| FuncId(small(unit_found.first + at)));
        own.or_else(|| if unit > 0 { self.library(name) } else { None })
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
}
