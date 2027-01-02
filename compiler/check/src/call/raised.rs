use types::syntax::Name;
use types::syntax::diagnostics::{Span, large};
use types::{ClassId, ExprId, ExprKind, Field, StmtKind, Type};

use crate::call::objects::{Parts, Shown};
use crate::context::FnCx;
use crate::expr::displays::Step;
use crate::{Checked, Failed};
use declare::func::funcs::Derive;
use declare::func::functions::Target;
use declare::name::names::{functions, methods};
use declare::world::in_program;

impl FnCx<'_, '_> {
    fn is_programs(&self, class: ClassId) -> bool {
        !self.world.in_language(self.world.class_decls[self.world.infos[large(class.0)].decl].unit)
    }

    pub(super) fn is_own(&self, class: ClassId) -> bool {
        self.world.class_decls[self.world.infos[large(class.0)].decl].in_program()
    }

    pub(super) fn error_known(&mut self, class: ClassId, at: ExprId, span: Span) -> Checked<Option<ExprId>> {
        let decl = &self.world.class_decls[self.world.infos[large(class.0)].decl];
        let Some([home, name]) = self.world.python_home(decl.unit, &decl.decl.name) else {
            return Ok(None);
        };
        let args = [&home, &home, &name].map(|text| self.text_literal(text, span));
        let of = self.library(functions::PACKAGE_PART, args.to_vec(), span)?;
        let way = self.error_way(class, span)?;
        self.library(functions::OUTSIDE_ERROR_KNOWN, vec![at, of, way], span).map(Some)
    }

    fn builtin_above(&self, class: ClassId) -> Option<ClassId> {
        let mut at = class;
        while self.is_programs(at) {
            at = self.world.classes[at].base?;
        }
        Some(at)
    }

    fn error_fields(&self, class: ClassId) -> Vec<(usize, Field)> {
        let count = self.builtin_above(class).map_or(0, |base| self.world.classes[base].fields.len());
        self.world.classes[class].fields.iter().cloned().enumerate().skip(count).collect()
    }

    fn field_goes(&self, kind: &Type) -> bool {
        let is_own = |one: &Type| {
            one.class().is_some_and(|one| self.is_programs(one) && self.world.is_sent_error(one))
        };
        !self.world.classes.reaches(vec![kind.clone()], is_own) && self.goes_out(kind)
    }

    fn fields_sent(&self, class: ClassId) -> Vec<(usize, Field)> {
        self.error_fields(class).into_iter().filter(|(_, field)| self.field_goes(&field.kind)).collect()
    }

    fn is_whole_error(&self, class: ClassId) -> bool {
        self.error_fields(class).iter().all(|(_, field)| self.field_goes(&field.kind))
    }

    fn whole_above(&self, class: ClassId) -> ClassId {
        let mut at = class;
        while let Some(base) = self.world.classes[at].base.filter(|_| !self.is_whole_error(at)) {
            at = base;
        }
        at
    }

    pub(crate) fn error_goes(&self, of: &Type) -> bool {
        of.class().filter(|class| self.world.is_sent_error(*class)).is_some_and(|class| {
            let decl = &self.world.class_decls[self.world.infos[large(class.0)].decl];
            self.is_whole_error(class) || self.world.python_home(decl.unit, &decl.decl.name).is_some()
        })
    }

    pub(super) fn sent_errors(&mut self) -> Vec<(Name, ClassId)> {
        let all = self.world.program_errors();
        all.into_iter().filter(|(_, class)| self.error_goes(&self.world.type_of(*class))).collect()
    }

    pub(crate) fn errors_offered(&mut self, span: Span) -> Vec<StmtKind> {
        let all = if self.world.input.is_program { Vec::new() } else { self.sent_errors() };
        if all.is_empty() || self.calls_kept().is_err() {
            return Vec::new();
        }
        all.into_iter().map(|(_, class)| StmtKind::Expr(self.object_number(class, span))).collect()
    }

    fn base_error(&mut self) -> Checked<Type> {
        let base = self.error_class()?;
        Ok(self.world.type_of(base))
    }

    pub(super) fn error_fitted(&mut self, made: ExprId) -> Checked<ExprId> {
        let base = self.base_error()?;
        self.fitted(made, &base).ok_or(Failed)
    }

    pub(crate) fn error_shown(&mut self, made: ExprId) -> Option<ExprId> {
        if !self.error_goes(&self.of(made)) {
            return None;
        }
        let span = self.tree[made].span;
        let made = self.error_fitted(made).ok()?;
        self.library(functions::PACKAGE_ERROR, vec![made], span).ok()
    }

    fn error_object(&mut self, class: ClassId, span: Span) -> Checked<ExprId> {
        if self.is_programs(class) {
            return self.object_class(class, span);
        }
        let name = self.world.classes[class].name.clone();
        self.pythons_own(&name, span)
    }

    pub(crate) fn error_read(&mut self, (made, title): (ExprId, ExprId), of: &Type) -> Option<ExprId> {
        let span = self.tree[made].span;
        let class = of.class()?;
        let kind = self.error_object(class, span).ok()?;
        let read = self.library(functions::OUTSIDE_ERROR_READ, vec![made, kind, title], span).ok()?;
        let (local, held) = self.kept(read);
        let of = self.world.type_of(class);
        let seen = self.seen_as(held, of.clone());
        let seen = self.add(ExprKind::Copy(seen), of, span);
        Some(self.blocked(vec![StmtKind::Set(local, read)], seen, span))
    }

    pub(super) fn error_whole(&mut self, shown: &Shown, parts: &mut Parts) -> Checked<bool> {
        if !self.error_goes(&self.world.type_of(shown.class)) {
            return Ok(false);
        }
        for base in self.world.classes.direct(shown.class) {
            let made = self.error_object(base, shown.span)?;
            parts.tell("base -".to_owned(), made);
        }
        let home = self.world.find_method(shown.class, "__init__").map(|(home, _)| home);
        if home.is_some_and(|home| in_program(self.world.class_decls[home].unit)) {
            self.object_part(shown, ("method", "__init__", Target::Start(shown.class)), parts)?;
        }
        Ok(true)
    }

    pub(super) fn error_way(&mut self, class: ClassId, span: Span) -> Checked<ExprId> {
        let (base, own) = (self.base_error()?, self.world.own_type(class));
        let many = self.package_list()?;
        let names = self.fields_sent(class);
        let names = names.iter().map(|(_, field)| Step::of(self.text_literal(&field.name, span))).collect();
        let mut args = vec![self.filled(types::syntax::Many::List, names, vec![Type::Str], span)?];
        let ways = [
            (Derive::Fits, &base, &Type::Bool),
            (Derive::Sends, &base, &many),
            (Derive::Reads, &many, &base),
        ];
        for (how, takes, gives) in ways {
            let func = self.world.derived_as(how, &own, (Some(takes.clone()), gives.clone()));
            args.push(self.closure_of(func, (takes.clone(), gives.clone()), span)?);
        }
        let decl = self.world.library_class(declare::name::names::classes::WAY).ok_or(Failed)?;
        self.made_object(decl, args, span)
    }

    fn package_list(&mut self) -> Checked<Type> {
        let made = self.packages_listed(Vec::new(), self.world.func(self.id).span)?;
        Ok(self.of(made))
    }

    pub(crate) fn error_body(&mut self, how: Derive, of: &Type, span: Span) -> Checked<Vec<StmtKind>> {
        let class = of.class().ok_or(Failed)?;
        let given = self.given(0, span);
        let mut out = Vec::new();
        let answer = match how {
            Derive::Fits => self.add(ExprKind::IsClass(given, class), Type::Bool, span),
            Derive::Sends => {
                let seen = self.seen_as(given, of.clone());
                let mut steps = Vec::new();
                for (at, field) in self.fields_sent(class) {
                    let part = self.add(ExprKind::Field(seen, at), field.kind, span);
                    steps.push(Step::of(self.package_shown(part).ok_or(Failed)?));
                }
                self.packages_listed(steps, span)?
            }
            _ => self.error_made((self.whole_above(class), given), &mut out, span)?,
        };
        out.push(StmtKind::Return(Some(answer)));
        Ok(out)
    }

    fn error_made(
        &mut self,
        (class, given): (ClassId, ExprId),
        out: &mut Vec<StmtKind>,
        span: Span,
    ) -> Checked<ExprId> {
        let base = self.builtin_above(class).ok_or(Failed)?;
        let blank = self.made_of(base, Vec::new(), span)?;
        let blank = self.unboxed(blank, out);
        let (local, read) = self.kept(blank);
        out.push(StmtKind::Set(local, blank));
        let kinds: Vec<Type> =
            self.world.classes[base].fields.iter().map(|field| field.kind.clone()).collect();
        let mut parts = self.fields_of(read, &kinds, span);
        let spot = self.method_of(given, methods::AT_SPOT).ok_or(Failed)?;
        for ((_, field), at) in self.error_fields(class).into_iter().zip(0..) {
            let place = self.literal_int(at, span);
            let part = self.send(spot, given, vec![place], span)?;
            parts.push(self.typed_from(part, &field.kind).ok_or(Failed)?);
        }
        let made = self.add(ExprKind::Make(parts), self.world.own_type(class), span);
        let made = self.opened(made);
        self.error_fitted(made)
    }
}
