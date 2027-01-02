use std::sync::Arc;
use types::syntax::diagnostics::{Span, large, small};
use types::syntax::{self as ast, Name};
use types::{Class, ClassId, Field, FuncId, FuncType, Mode, ParamType, Type};

use crate::class::classes::ClassInfo;
use crate::func::funcs::{Derive, Func, Key, Scope};
use crate::name::builtins::Builtin;
use crate::name::names::classes;
use crate::world::{LIBRARY, World};
use crate::{Checked, Failed};

pub const CALLS: &str = "__call__";

#[derive(Clone)]
pub enum Target {
    Function(FuncId),
    Bound(FuncId, usize, Vec<usize>),
    Class(usize),
    Filled(ClassId),
    Builtin(Builtin, Name),
    Method(Name),
    Start(ClassId),
    Field(ClassId, usize, bool),
    Package,
}

#[derive(Clone)]
pub struct Adapt {
    pub target: Target,
    pub pointed: Vec<bool>,
    pub is_outside: bool,
}

pub fn param(name: &str, kind: Type, mode: Mode) -> ParamType {
    ParamType { name: name.into(), kind, mode, passing: ast::Passing::Position, default: None }
}

impl World<'_> {
    pub fn func_type(&self, of: &Type) -> Option<Arc<FuncType>> {
        match self.infos[large(of.class()?.0)].args.as_slice() {
            [Type::Func(func)] => Some(func.clone()),
            _ => None,
        }
    }

    pub fn callable(&mut self, func: FuncType) -> Checked<Type> {
        let decl = self.library_class(classes::CALLABLE).ok_or(Failed)?;
        let of = self.class_type(decl, vec![Type::Func(func.into())]);
        let id = of.class().ok_or(Failed)?;
        if self.infos[large(id.0)].calls.is_none() {
            let calls = self.derived(Derive::Call, &of);
            self.infos[large(id.0)].calls = Some(calls);
        }
        Ok(of)
    }

    pub(super) fn call_params(&self, own: Type, of: &Type) -> (Vec<ParamType>, Type) {
        let mut params = vec![param("self", own, Mode::Read)];
        let Some(func) = self.func_type(of) else {
            return (params, Type::Unknown);
        };
        for (at, (mode, kind)) in func.params.iter().enumerate() {
            params.push(param(&format!("a{at}"), kind.clone(), *mode));
        }
        (params, func.result.clone())
    }

    pub fn closure(
        &mut self,
        of: &Type,
        fields: Vec<Field>,
        adapt: Adapt,
        at: (Name, Span, FuncId),
    ) -> Checked<Type> {
        let id = ClassId(small(self.infos.len()));
        let shown = Name::from(of.to_string());
        let decl = self.library_class(classes::CLOSURE).ok_or(Failed)?;
        let func = self.func_type(of).ok_or(Failed)?;
        let borrows = fields.iter().any(|field| self.classes.borrows(&field.kind));
        let (name, base) = (shown.clone(), of.class());
        self.classes.0.push(Class {
            name,
            fields,
            base,
            borrows,
            is_shared: true,
            counts: Some(0),
            ..Class::default()
        });
        let args = vec![Type::Func(func)];
        let info = ClassInfo {
            decl,
            args,
            shown: shown.clone(),
            data: None,
            rules: Vec::new(),
            calls: None,
            members: None,
            apart: None,
        };
        self.infos.push(info);
        let own = Type::Class(id, shown);
        let mut made = Func::new(Scope { unit: LIBRARY, ..Scope::default() }, at.0, at.1);
        let (params, result) = self.call_params(own.clone(), of);
        (made.params, made.result) = (Some(params), Some(result));
        made.adapts = Some(adapt);
        made.waits = made.result.as_ref().is_some_and(|result| self.waits(result));
        let calls = self.push(Key::Adapter { owner: at.2, class: id }, made);
        self.infos[large(id.0)].calls = Some(calls);
        self.function(calls);
        Ok(own)
    }
}
