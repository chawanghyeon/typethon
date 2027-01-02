use std::collections::BTreeSet;
use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, ExprKind as Ast, Literal, Name, StmtKind as Written};
use types::{ClassId, Constant, ExprId, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::class::data::word;
use declare::name::names::{classes, functions};
use declare::read::flow::each_stmt;
use declare::read::given::stored_here;
use declare::world::in_program;
use resolve::Bound;

const TEXT_ONLY: [&str; 3] = ["encoding", "errors", "newline"];

const MODE: &str = "mode";

const TWINS: [(&str, char); 2] = [("__bytes", 'b'), ("__text", 't')];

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
        (unit, at): (usize, usize),
        call: &ast::Call,
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<ExprId> {
        let decl = self.world.units[unit].found.functions[at].0;
        let has_mode = decl.params.iter().any(|param| &*param.name == MODE);
        let found = TWINS.iter().filter(|_| has_mode).find_map(|(end, letter)| {
            match self.world.bound(unit, &format!("{}{end}", decl.name)) {
                Some((home, Bound::Function(twin))) if home == unit && !in_program(unit) => {
                    Some((twin, *letter))
                }
                _ => None,
            }
        });
        let Some((twin, letter)) = found else {
            return self.function((unit, at), call, wanted, span);
        };
        let is_twin = self.has_letter((unit, decl, 0), letter, call)?;
        self.function((unit, if is_twin { twin } else { at }), call, wanted, span)
    }

    pub(crate) fn method_of_bytes(
        &mut self,
        class: ClassId,
        name: &Name,
        call: &ast::Call,
    ) -> Checked<Option<(usize, usize)>> {
        let Some((home, at)) = self.world.find_method(class, name) else { return Ok(None) };
        let (end, letter) = TWINS[0];
        let twin = self.world.find_method(class, &format!("{name}{end}"));
        let of = &self.world.class_decls[home];
        let (Some(twin), false, Written::Function(decl)) = (twin, of.in_program(), &of.decl.body[at].kind)
        else {
            return Ok(None);
        };
        let unit = of.unit;
        Ok(self.has_letter((unit, decl, 1), letter, call)?.then_some(twin))
    }

    fn has_letter(
        &mut self,
        (unit, decl, skipped): (usize, &ast::Function, usize),
        letter: char,
        call: &ast::Call,
    ) -> Checked<bool> {
        let params = &decl.params[skipped..];
        let place = params.iter().position(|param| &*param.name == MODE).ok_or(Failed)?;
        let Some(mode) = call.args.get(place).copied().or(word(call, MODE)) else {
            let exprs = &self.world.units[unit].module.exprs;
            let usual = params[place].default.map(|id| &exprs[id].kind);
            return Ok(matches!(usual, Some(Ast::Literal(Literal::Str(mode))) if mode.contains(letter)));
        };
        let at = self.exprs[mode].span;
        let Some(modes) = self.modes_of(mode)? else {
            if !self.scope.in_program() {
                return Ok(false);
            }
            return self.fail_with(Code::InvalidArgumentType, at, UNKNOWN, Fix::help(SHOW));
        };
        if let Some((one, why)) = modes.iter().find_map(|one| Some((one, fault(one)?))) {
            let text = format!("`{one}` is no mode of `open`: {why}");
            return self.fail(Code::InvalidArgumentType, at, text);
        }
        let count = modes.iter().filter(|mode| mode.contains(letter)).count();
        if count > 0 && count < modes.len() {
            let text = "one of these modes opens a text file and another a binary one, which are two types";
            let fix = Fix::help("write one `open` for each of them");
            return self.fail_with(Code::InvalidArgumentType, at, text, fix);
        }
        let is_text_only = |param: &ast::Param| TEXT_ONLY.contains(&&*param.name);
        let given = call.args.iter().zip(params).find(|(_, param)| is_text_only(param)).map(|(arg, _)| *arg);
        let given = given.or_else(|| TEXT_ONLY.iter().find_map(|name| word(call, name)));
        if let Some(given) = given.filter(|_| (count > 0) == (letter == 'b')) {
            let text =
                "a binary file gives bytes as they are, so it takes no `encoding`, `errors` or `newline`";
            let help = Fix::help("leave it out, or open the file as text");
            return self.fail_with(Code::InvalidArguments, self.exprs[given].span, text, help);
        }
        Ok(count > 0)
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
