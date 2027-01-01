use std::collections::BTreeSet;
use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, ExprKind as Ast, Literal, Name, StmtKind as Written};
use types::{Constant, ExprId, Type};

use crate::Checked;
use crate::context::FnCx;
use declare::class::data::word;
use declare::name::names::{classes, functions};
use declare::read::flow::each_stmt;
use declare::read::given::stored_here;

const TEXT_ONLY: [&str; 3] = ["encoding", "errors", "newline"];

const UNKNOWN: &str = "the mode of `open` tells whether the file gives str or bytes, so it is written where the compiler can read it";

const SHOW: &str =
    "write it in the call, or give its parameter the type `Literal[\"a\", \"w\"]` with the modes it may have";

fn fault(mode: &str) -> Option<&'static str> {
    let count = |known: &str| mode.chars().filter(|letter| known.contains(*letter)).count();
    let is_twice = mode.chars().any(|letter| mode.matches(letter).count() > 1);
    if count("rwaxbt+") != mode.chars().count() || is_twice {
        Some("it has a letter that `open` does not know, or one twice")
    } else if count("rwax") != 1 {
        Some("it holds exactly one of `r`, `w`, `a` and `x`")
    } else if count("bt") > 1 {
        Some("a file is text or binary, not both")
    } else {
        None
    }
}

impl FnCx<'_, '_> {
    pub(crate) fn picks_by_number(&self, decl: usize, call: &ast::Call) -> Option<(usize, usize)> {
        let is_plain = call.keywords.is_empty() && matches!(call.args.len(), 2 | 3);
        let is_error = self.scope.in_program() && self.world.library_class(classes::OS_ERROR) == Some(decl);
        (is_plain && is_error).then(|| self.world.library_function(functions::OS_ERROR.text())).flatten()
    }

    pub(crate) fn function_or_open(
        &mut self,
        func: (usize, usize),
        call: &ast::Call,
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<ExprId> {
        match self.world.library_function(functions::OPEN.text()) == Some(func) {
            true => self.opened_file(func, call, wanted, span),
            false => self.function(func, call, wanted, span),
        }
    }

    fn opened_file(
        &mut self,
        func: (usize, usize),
        call: &ast::Call,
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<ExprId> {
        let Some(mode) = call.args.get(1).copied().or(word(call, "mode")) else {
            return self.function(func, call, wanted, span);
        };
        let at = self.exprs[mode].span;
        let Some(modes) = self.modes_of(mode)? else {
            return self.fail_with(Code::InvalidArgumentType, at, UNKNOWN, Fix::help(SHOW));
        };
        for one in &modes {
            if let Some(why) = fault(one) {
                return self.fail(
                    Code::InvalidArgumentType,
                    at,
                    format!("`{one}` is no mode of `open`: {why}"),
                );
            }
        }
        let count = modes.iter().filter(|mode| mode.contains('b')).count();
        if count == 0 {
            return self.function(func, call, wanted, span);
        }
        if count < modes.len() {
            let text = "one of these modes opens a text file and another a binary one, which are two types";
            return self.fail_with(
                Code::InvalidArgumentType,
                at,
                text,
                Fix::help("write one `open` for each of them"),
            );
        }
        let is_text_only =
            |one: &ast::Keyword| one.name.as_ref().is_some_and(|name| TEXT_ONLY.contains(&&**name));
        let given = call.args.get(3).copied();
        let given = given.or(call.keywords.iter().find(|one| is_text_only(one)).map(|one| one.value));
        if let Some(given) = given {
            let text =
                "a binary file gives bytes as they are, so it takes no `encoding`, `errors` or `newline`";
            let help = Fix::help("leave it out, or open the file as text");
            return self.fail_with(Code::InvalidArguments, self.exprs[given].span, text, help);
        }
        let func = self.world.library_function(functions::OPEN_BYTES.text()).unwrap_or(func);
        self.function(func, call, wanted, span)
    }

    fn modes_of(&mut self, id: ast::ExprId) -> Checked<Option<BTreeSet<String>>> {
        let mut found = BTreeSet::new();
        if self.texts_given(id, &mut found) {
            return Ok(Some(found));
        }
        let made = self.expr(id)?;
        Ok(self.told_of(made).constants().and_then(|all| all.iter().map(text_of).collect()))
    }

    fn texts_given(&self, id: ast::ExprId, found: &mut BTreeSet<String>) -> bool {
        match &self.exprs[id].kind {
            Ast::Literal(Literal::Str(text)) => {
                found.insert(text.to_string());
                true
            }
            Ast::Choice { then, other, .. } => {
                self.texts_given(*then, found) && self.texts_given(*other, found)
            }
            Ast::Name(name) if self.stored.contains(name) => self.texts_stored(name, found),
            _ => false,
        }
    }

    fn texts_stored(&self, name: &Name, found: &mut BTreeSet<String>) -> bool {
        let is_name = |id: &ast::ExprId| self.exprs[*id].name() == Some(name);
        let mut values = Vec::new();
        let params = self.world.func(self.id).params.iter().flatten();
        let mut is_known =
            !self.changed_inside.contains(name) && !params.into_iter().any(|one| one.name == *name);
        each_stmt(self.body, &mut |stmt| match &stmt.kind {
            Written::Assign(targets, value) if targets.iter().any(is_name) => values.push(*value),
            Written::Annotated { target, value, .. } if is_name(target) => values.extend(*value),
            _ => is_known &= !stored_here(self.exprs, stmt).contains(name),
        });
        let is_literal = |id: &ast::ExprId| self.exprs[*id].name().is_none();
        is_known && values.iter().all(|id| is_literal(id) && self.texts_given(*id, found))
    }
}

fn text_of(value: &Constant) -> Option<String> {
    match value {
        Constant::Str(text) => Some(text.to_string()),
        _ => None,
    }
}
