use resolve::Bound;
use types::syntax::diagnostics::{Code, Edit, Fix, Span};
use types::syntax::{self as ast, ExprKind as Ast, Name};
use types::{ClassId, ExprId, FuncId, StmtKind, Type};

use crate::call::args::Sent;
use crate::call::rendered::Rendered;
use crate::context::FnCx;
use crate::fix::unknown::TEXTS;
use crate::{Checked, Failed};
use declare::name::names::methods;
use declare::world::in_program;

impl FnCx<'_, '_> {
    pub(crate) fn sent(
        &mut self,
        of: ast::ExprId,
        name: &Name,
        (call, wanted): (&ast::Call, Option<&Type>),
        span: Span,
    ) -> Checked<ExprId> {
        let exprs = self.exprs;
        if let Ast::Name(home) = &exprs[of].kind
            && let Some(made) = self.sent_to_name(home, name, (call, wanted), span)?
        {
            return Ok(made);
        }
        if let Some(made) = self.sent_as_written(of, name, (call, wanted), span)? {
            return Ok(made);
        }
        let made = self.iterating(of)?;
        if matches!(&**name, "format" | "format_map") && self.is_text(made) {
            return self.formatted_while_running(made, name, call, span);
        }
        if &**name == "sort" {
            return self.sort_sent(made, name, call, span);
        }
        self.wanted = wanted.cloned();
        self.sent_to(made, name, call, span)
    }

    fn sent_as_written(
        &mut self,
        of: ast::ExprId,
        name: &Name,
        (call, wanted): (&ast::Call, Option<&Type>),
        span: Span,
    ) -> Checked<Option<ExprId>> {
        if let Some(unit) = self.module_written(of) {
            return match self.world.member(unit, name) {
                Some(bound) => self.call_bound(bound, (name, call), wanted, span).map(Some),
                None => self.no_member(unit, name, span),
            };
        }
        if let Some(bound) = self.part_of_function(of, name) {
            return self.call_bound(bound, (name, call), wanted, span).map(Some);
        }
        if let Ast::Call(inner) = &self.exprs[of].kind
            && self.is_builtin(inner.callee, "super")
        {
            return self.above(name, call, span).map(Some);
        }
        if let Some(class) = self.class_written(of).or_else(|| self.plain_class(of)) {
            return self.class_call(class, name, call, span).map(Some);
        }
        self.by_template(of, name, call, span)
    }

    fn sent_to_name(
        &mut self,
        home: &Name,
        name: &Name,
        (call, wanted): (&ast::Call, Option<&Type>),
        span: Span,
    ) -> Checked<Option<ExprId>> {
        if self.is_dataclasses(home)
            && let Some(made) = self.data_call(name, call, span)?
        {
            return Ok(Some(made));
        }
        if let Some(class) = self.class_called(home) {
            return self.class_call(class, name, call, span).map(Some);
        }
        if let Some(found) = self.made_by_type(home, name, call.args.len()) {
            return self.function(found, call, wanted, span).map(Some);
        }
        if let Some(decl) = self.class_value(home) {
            return self.sent_to_generic(decl, name, (call, wanted), span).map(Some);
        }
        if TEXTS.contains(&&**home) && !self.is_variable(home) {
            return self.no_plain_method(home, name, (call, span));
        }
        Ok(None)
    }

    fn is_dataclasses(&self, home: &Name) -> bool {
        let bound = self.world.bound(self.scope.unit, home);
        matches!(bound, Some((_, Bound::Module(module))) if &*module == "dataclasses")
            && !self.is_variable(home)
    }

    fn made_by_type(&self, home: &Name, name: &Name, count: usize) -> Option<(usize, usize)> {
        let is_plain = TEXTS.contains(&&**home) && !self.is_variable(home);
        if !is_plain || self.world.bound(self.scope.unit, home).is_some() {
            return None;
        }
        let known = [format!("{home}_of_{name}__{count}"), format!("{home}_of_{name}")];
        known.iter().find_map(|name| self.world.library_function(name))
    }

    fn sort_sent(&mut self, made: ExprId, name: &Name, call: &ast::Call, span: Span) -> Checked<ExprId> {
        if !call.args.is_empty() || self.method_of(made, methods::SORTED_ORDER).is_none() {
            return self.sent_to(made, name, call, span);
        }
        self.changeable(made)?;
        let body = self.sorts(made, call, span)?;
        let none = self.literal(&ast::Literal::None, span)?;
        Ok(self.blocked(body, none, span))
    }

    pub(crate) fn sent_to(
        &mut self,
        made: ExprId,
        name: &Name,
        call: &ast::Call,
        span: Span,
    ) -> Checked<ExprId> {
        let (kind, wanted) = (self.of(made), self.wanted.take());
        if self.is_package(&kind) {
            let method = self.package_attribute(made, name, span)?;
            return self.package_called(method, call, span);
        }
        if self.is_open_type(&kind) && self.learn_by_method(made, name, &call.args) {
            return Err(Failed);
        }
        if &**name == "update" && !call.keywords.is_empty() && self.method_of(made, "__setitem__").is_some() {
            return self.updated_by_name(made, name, call, span);
        }
        if let Some(done) = self.several_sets(made, name, call, span)? {
            return Ok(done);
        }
        self.sent_known(made, name, (call, wanted), span)
    }

    fn sent_known(
        &mut self,
        made: ExprId,
        name: &Name,
        (call, wanted): (&ast::Call, Option<Type>),
        span: Span,
    ) -> Checked<ExprId> {
        let kind = self.of(made);
        if let Some(done) = self.mapping_sent(made, name, call, span)? {
            return Ok(done);
        }
        if let Some(done) = self.added_each(made, (name, call), span)? {
            return Ok(done);
        }
        if let Some(class) = kind.class()
            && let Some(at) =
                self.method_of_bytes(class, name, call)?.or_else(|| self.counted_method(class, name, call))
        {
            self.wanted = wanted;
            let (func, made_args) = self.method_for(class, at, call, span)?;
            self.wanted = None;
            let exprs = &self.world.units[self.world.func(func).scope.unit].module.exprs;
            if self.world.func(func).has(exprs, "property") {
                let gives = self.result_of(func, span)?;
                let calls = |class| self.world.method(class, declare::func::functions::CALLS).is_some();
                if gives.class().is_some_and(calls) {
                    let value = self.send(func, made, Vec::new(), span)?;
                    return self.called_value(value, call, span)?.ok_or(Failed);
                }
                let text = self.world.input.sources.text(self.exprs[call.callee].span).to_owned();
                let fix = Fix::unsafe_one("read it without `()`", vec![Edit { span, text }]);
                return self.fail_with(Code::InvalidCall, span, format!("`{name}` is a property"), fix);
            }
            self.known_class(&kind, (class, name), func, span)?;
            if self.is_rendered(func) {
                let asked = self.world.method(class, &format!("{name}__asked"));
                return self.rendered(&Rendered { func, own: Some(made), asked }, call, span);
            }
            let sent = Sent { own: Some(made), call, made: made_args };
            return self.invoke(func, sent, span);
        }
        self.sent_specially(made, name, call, span)
    }

    fn sent_specially(&mut self, made: ExprId, name: &Name, call: &ast::Call, span: Span) -> Checked<ExprId> {
        if let Some(done) = self.key_sent(made, name, call, span)? {
            return Ok(done);
        }
        if let Some(done) = self.record_sent(made, name, call, span)? {
            return Ok(done);
        }
        if let Some(done) = self.split_sent(made, name, call, span)? {
            return Ok(done);
        }
        match self.held_called(made, name, call, span)? {
            Some(done) => Ok(done),
            None => self.sent_plain(made, name, call, span),
        }
    }

    fn sent_plain(&mut self, made: ExprId, name: &Name, call: &ast::Call, span: Span) -> Checked<ExprId> {
        if self.is_open_union(&self.of(made)) {
            return self.by_member(made, span, |cx, one| cx.sent_to(one, name, call, span));
        }
        let made = self.plain(made)?;
        let kind = self.of(made);
        if let Type::Str | Type::Int | Type::Float = kind {
            return self.library_method(made, name, call, span);
        }
        if matches!(kind, Type::Union(_)) && kind.members().contains(&Type::None) {
            return self.may_be_none(&format!("call `.{name}()`"), made, span);
        }
        if let ("index" | "count", Some(sides)) = (&**name, self.world.sides_of(&kind)) {
            let list = self.tuple_listed(made, &sides, span)?;
            return self.sent_to(list, name, call, span);
        }
        let is_known = |count: &usize| {
            let known =
                kind.class().and_then(|class| self.world.find_method(class, &format!("{name}__{count}")));
            known.is_some()
        };
        match (0..3).find(is_known) {
            Some(count) => {
                let text = format!("`{name}` takes {count} argument(s), got {}", call.args.len());
                self.fail(Code::InvalidArguments, span, text)
            }
            None => self.no_open_call(made, name, call),
        }
    }

    fn updated_by_name(
        &mut self,
        made: ExprId,
        name: &Name,
        call: &ast::Call,
        span: Span,
    ) -> Checked<ExprId> {
        let set = self.method_of(made, "__setitem__").ok_or(Failed)?;
        let item = self.world.func(set).params.as_ref().and_then(|params| params.last()).ok_or(Failed)?;
        let item = item.kind.clone();
        let (mut body, mut sets) = (Vec::new(), Vec::new());
        for keyword in &call.keywords {
            let Some(word) = &keyword.name else {
                return self.unsupported("`**` in a call", span);
            };
            let value = self.expected(keyword.value, Some(&item))?;
            let Some(value) = self.fitted(value, &item) else {
                let text = format!("this item is {}, but the dict holds {item}", self.of(value));
                return self.fail(Code::InvalidAssignment, self.exprs[keyword.value].span, text);
            };
            let (local, read) = self.kept(value);
            body.push(StmtKind::Set(local, value));
            let key = self.text_literal(word, span);
            let key = match self.world.is_any(&self.of(made)) {
                true => self.fitted(key, &Type::union([Type::Int, Type::Str])).ok_or(Failed)?,
                false => key,
            };
            sets.push(StmtKind::Expr(self.send(set, made, vec![key, read], span)?));
        }
        if !call.args.is_empty() {
            let first = ast::Call { callee: call.callee, args: call.args.clone(), keywords: Vec::new() };
            body.push(StmtKind::Expr(self.sent_to(made, name, &first, span)?));
        }
        body.extend(sets);
        let none = self.literal(&ast::Literal::None, span)?;
        Ok(self.blocked(body, none, span))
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

    pub(super) fn counted_method(
        &self,
        class: ClassId,
        name: &Name,
        call: &ast::Call,
    ) -> Option<(usize, usize)> {
        let (args, words) = (call.args.len(), call.keywords.iter().filter_map(|word| word.name.as_ref()));
        let told = words.flat_map(|word| [format!("{name}__{args}_{word}"), format!("{name}__{word}")]);
        let counted = |count: usize| format!("{name}__{count}");
        let given = call.keywords.is_empty().then(|| counted(args));
        let literal = self.literal_method(class, name, call);
        let mut known = literal
            .into_iter()
            .chain(told)
            .chain(given)
            .chain([name.to_string(), counted(args + call.keywords.len())]);
        let found = known.find_map(|known| {
            let found = self.world.find_method(class, &known);
            found.filter(|(home, _)| known == **name || !in_program(self.world.class_decls[*home].unit))
        });
        found.filter(|at| self.world.is_open_to(self.scope.unit, *at))
    }

    fn literal_method(&self, class: ClassId, name: &Name, call: &ast::Call) -> Option<String> {
        let ast::ExprKind::Literal(ast::Literal::Str(text)) = &self.exprs[*call.args.first()?].kind else {
            return None;
        };
        let (home, _) = self.world.find_method(class, name)?;
        let home = &self.world.class_decls[home];
        let (_, method, _) = home.method(name).filter(|_| !in_program(home.unit))?;
        let word = &method.params.get(1)?.name;
        Some(format!("{name}__{word}_{text}"))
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
            if let Some((unit, at)) = self.world.library_function(&name) {
                let (decl, _) = self.world.units[unit].found.functions[at];
                if self.world.is_generic(unit, decl) {
                    return self.library_over(&name, own, call, span);
                }
                let func = self.world.library_called(&name, Vec::new())?;
                let known = self.world.func(func);
                if self.scope.in_program()
                    && known.has(&self.world.units[known.scope.unit].module.exprs, "inner")
                {
                    break;
                }
                return self.invoke(func, Sent { own: Some(own), call, made: Vec::new() }, span);
            }
        }
        self.no_method(&of, name, self.exprs[call.callee].span)
    }

    fn library_over(&mut self, name: &str, own: ExprId, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let [table] = call.args.as_slice() else {
            return self.miscounted(name, call.args.len(), span);
        };
        let made = self.expr(*table)?;
        let (_, args) = self.class_args(made)?;
        let held = args.last().cloned().ok_or(Failed)?;
        let func = self.world.library_called(name, vec![held])?;
        self.invoke(func, Sent { own: Some(own), call, made: vec![Some(made)] }, span)
    }
}
