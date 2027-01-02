use resolve::{Bound, FORMS};
use std::collections::BTreeSet;
use types::syntax::diagnostics::{Code, Diagnostic, Edit, Fix, Span};
use types::syntax::{ExprId, ExprKind as Ast, Import, ImportName, Name, StmtKind as Written};

use crate::name::absent::{HOMES, names_of};
use crate::read::flow::each_stmt;
use crate::world::{PROGRAM, World, in_program};

const MORE: [(&str, &[&str]); 3] = [
    (
        "typing",
        &["BinaryIO", "IO", "Optional", "Required", "TYPE_CHECKING", "TextIO", "TypeGuard", "assert_never"],
    ),
    ("dataclasses", &["KW_ONLY"]),
    ("__future__", &["annotations", "division", "generator_stop", "print_function"]),
];

const HIDDEN: [&str; 6] = ["NotRequired", "ParamSpec", "Required", "TYPE_CHECKING", "TypeGuard", "TypedDict"];

const OLDER: [(&str, &str); 7] = [
    ("Dict", "dict"),
    ("FrozenSet", "frozenset"),
    ("List", "list"),
    ("Set", "set"),
    ("Text", "str"),
    ("Tuple", "tuple"),
    ("Type", "type"),
];

const REFUSED: [(&str, &str); 5] = [
    (
        "typing.cast",
        "`cast` claims an unchecked type; write `x: T = value`, which checks it, or test `isinstance`",
    ),
    ("typing.overload", "write one function with a union parameter, or one function for each signature"),
    ("typing.assert_type", "`ty check` and mypy read it, and the compiler already checks every type"),
    ("typing.reveal_type", "the compiler prints no types of a correct program"),
    (
        "dataclasses.InitVar",
        "an `InitVar` is a parameter of `__init__` that is no field; write a field instead",
    ),
];

const LACKING: [(&str, &str); 13] = [
    (
        "threading",
        "typethon runs one thread, as its borrow checker assumes; use `asyncio.create_task` for work that overlaps",
    ),
    (
        "concurrent",
        "one thread runs the program, so calls do not overlap in others; call the function in a loop, or make it an `async def` and use `asyncio.gather` when it waits for the network",
    ),
    (
        "multiprocessing",
        "a second process gets a copy of the program's objects, which no type describes; call the function in a loop, or start another program with `subprocess.run`",
    ),
    (
        "importlib",
        "every module of the program is known when it is compiled; write `import` at the top of the file, and read a file beside this one through `Path(__file__).parent`",
    ),
    ("builtins", "a builtin is read by its own name"),
    (
        "weakref",
        "each object has one owner, so nothing keeps it alive in secret; keep its key and look it up",
    ),
    ("gc", "each object is freed when its owner ends, so there is no collector"),
    ("array", "write `list[int]` or `list[float]`, which holds its numbers side by side, or `bytearray`"),
    (
        "queue",
        "typethon runs one thread, so a queue between threads has no use; use `asyncio.Queue` between tasks",
    ),
    (
        "pickle",
        "it writes any object of the program and reads back whatever type the file holds; write `json` (`import json`) or a model's `model_dump_json`",
    ),
    (
        "traceback",
        "typethon keeps no stack frames, so there is no traceback to format or print; write `f\"{type(e).__name__}: {e}\"` or read `e.__cause__`",
    ),
    (
        "optparse",
        "write `argparse`, whose `add_argument` takes what `add_option` does; `parse_args` gives one namespace",
    ),
    ("select", "give a socket a deadline with `settimeout`, or wait for several at once with `asyncio`"),
];

pub fn is_package(module: &str) -> bool {
    let root = module.split('.').next().unwrap_or(module);
    let is_core = |name| names_of(name).is_some() || found_in(&MORE, name).is_some();
    !is_core(module) && !is_core(root) && found_in(&LACKING, root).is_none()
}

fn is_form(name: &str) -> bool {
    FORMS.contains(&name)
}

type Told = (Code, String, Option<Fix>);

fn older(name: &str) -> String {
    format!("`typing.{name}` is deprecated since Python 3.9 (PEP 585)")
}

fn found_in<T: Copy>(table: &[(&str, T)], name: &str) -> Option<T> {
    table.iter().find(|(known, _)| *known == name).map(|(_, what)| *what)
}

impl World<'_> {
    fn offers(&self, module: &str) -> Option<BTreeSet<Name>> {
        let known = [names_of(module), found_in(&MORE, module)];
        if known.iter().any(Option::is_some) {
            return Some(known.into_iter().flatten().flatten().map(|name| Name::from(*name)).collect());
        }
        let unit = self.modules.get(module)?;
        let all = self.units[*unit].found.exported.iter();
        Some(all.filter(|name| self.lacking(module, name).is_none()).cloned().collect())
    }

    fn lacking(&self, module: &str, name: &Name) -> Option<&Name> {
        let found = &self.units[*self.modules.get(module)?].found;
        found.lacking.get(name).or_else(|| match found.bound(name)? {
            Bound::From(home, name) if **home != *module => self.lacking(home, name),
            _ => None,
        })
    }

    fn told_lack(&self, module: &str, name: &Name) -> Option<String> {
        let own = self.lacking(module, name);
        let core = || found_in(&REFUSED, &format!("{module}.{name}")).map(Into::into);
        let why = own.cloned().or_else(core)?;
        Some(format!("typethon has no `{module}.{name}`: {why}"))
    }

    pub fn lack_read(&self, module: &str, name: &Name) -> Option<String> {
        let names = self.offers(module)?;
        Some(self.told_name(module, (name, &names)).1)
    }

    fn own_home(&self, module: &str, name: &Name) -> Option<Name> {
        let mut core = HOMES.iter().chain(&MORE);
        let found = core.find(|(_, names)| names.contains(&&**name)).map(|(home, _)| Name::from(*home));
        found.or_else(|| (self.input.home_of)(name)).filter(|_| module != "typing" || !is_form(name))
    }

    fn no_module(&mut self, module: &str, span: Span) {
        if (self.input.home_of)(module).is_some_and(|home| *home == *module) {
            return;
        }
        let root = module.split('.').next().unwrap_or(module);
        match found_in(&LACKING, root) {
            Some(why) => self.error(Code::UnresolvedImport, span, format!("typethon has no `{root}`: {why}")),
            None => {
                let help = Fix::help(
                    "a program holds no Python; to call a package of Python, build this file with `--module` and import it from Python",
                );
                let text = format!("typethon has no module `{module}`");
                self.error_with(Code::UnresolvedImport, span, text, help);
            }
        }
    }

    fn moved_name(&self, module: &str, name: &Name) -> Option<(String, Option<&'static str>)> {
        if module != "typing" {
            return None;
        }
        if let Some(builtin) = found_in(&OLDER, name) {
            let brackets = if builtin == "str" { "" } else { "[...]" };
            return Some((format!("{builtin}{brackets}"), Some(builtin)));
        }
        let home = (self.input.home_of)(name).filter(|_| is_form(name))?;
        Some((format!("from {home} import {name}"), None))
    }

    fn told_name(&self, module: &str, (name, names): (&Name, &BTreeSet<Name>)) -> Told {
        if let Some(text) = self.told_lack(module, name) {
            return (Code::UnresolvedImport, text, None);
        }
        if let Some(own) = self.own_home(module, name) {
            let text = format!("`{name}` is a name of `{own}`, not of `{module}`");
            let fix = Fix::safe(format!("write `from {own} import {name}`"), Vec::new());
            return (Code::UnresolvedImport, text, Some(fix));
        }
        let is_shown = |name: &&Name| !HIDDEN.contains(&&***name) && !name.contains("__");
        let listed: Vec<String> = names.iter().filter(is_shown).map(|name| format!("`{name}`")).collect();
        let text = format!("typethon has no `{module}.{name}`; `{module}` provides {}", listed.join(", "));
        (Code::UnresolvedImport, text, None)
    }

    fn told_moved(&mut self, module: &str, import: &Import, span: Span) {
        let mut moved = Vec::new();
        for one in &import.names {
            moved.extend(self.moved_name(module, &one.name).map(|(shown, builtin)| (one, shown, builtin)));
        }
        let Some((fix, (first, ..))) = self.renamed_names((import, span), &moved).zip(moved.first()) else {
            return;
        };
        let text = older(&first.name);
        self.lacked.extend(moved.iter().map(|(one, ..)| one.bound.as_ref().unwrap_or(&one.name).clone()));
        self.error_with(Code::DeprecatedAlias, span, text, fix);
    }

    pub(crate) fn older_member(&mut self, unit: usize, id: ExprId) -> bool {
        let expr = &self.units[unit].module.exprs[id];
        let Ast::Attribute(home, name) = &expr.kind else { return false };
        let home = self.units[unit].module.exprs[*home].name();
        let bound = home.and_then(|home| self.units[unit].found.bound(home));
        let Some(Bound::Module(module)) = bound else { return false };
        let Some((shown, builtin)) = self.moved_name(module, name) else { return false };
        let mut edits = vec![Edit { span: expr.span, text: builtin.unwrap_or(name).to_owned() }];
        edits.extend(self.import_edit(unit, &shown).filter(|_| builtin.is_none()));
        let fix = Fix::safe(format!("write `{shown}`"), edits);
        self.error_with(Code::DeprecatedAlias, expr.span, older(name), fix);
        true
    }

    fn told_import(&mut self, import: &Import, span: Span) {
        let Some(module) = &import.from else {
            for one in &import.names {
                if self.offers(&one.name).is_none() {
                    self.lacked.insert(one.bound.clone().unwrap_or_else(|| one.name.clone()));
                    self.no_module(&one.name, span);
                }
            }
            return;
        };
        let Some(names) = self.offers(module) else {
            self.lacked
                .extend(import.names.iter().map(|one| one.bound.as_ref().unwrap_or(&one.name).clone()));
            return self.no_module(module, span);
        };
        self.told_moved(module, import, span);
        let unknown =
            |one: &&ImportName| !names.contains(&one.name) && self.moved_name(module, &one.name).is_none();
        let gone: Vec<&ImportName> = import.names.iter().filter(unknown).collect();
        let told: Vec<Told> = gone.iter().map(|one| self.told_name(module, (&one.name, &names))).collect();
        let Some((code, _, fix)) = told.first().cloned() else { return };
        let text: Vec<String> = told.into_iter().map(|(_, text, _)| text).collect();
        self.lacked.extend(gone.iter().map(|one| one.bound.as_ref().unwrap_or(&one.name).clone()));
        let mut found = Diagnostic::new(code, span, text.join("; "));
        found.fix = fix.or_else(|| self.without_casts((import, span)).filter(|_| gone.len() == 1));
        self.errors.push(found);
    }

    pub fn is_lacked(&self, unit: usize, name: &str) -> bool {
        in_program(unit) && (self.lacked.contains(name) || self.units[PROGRAM].found.is_failed(name))
    }

    pub(crate) fn imports_known(&mut self) {
        let mut found = Vec::new();
        each_stmt(&self.input.program.body, &mut |stmt| {
            if let Written::Import(import) = &stmt.kind
                && import.level == 0
            {
                found.push((import, stmt.span));
            }
        });
        for (import, span) in found {
            self.told_import(import, span);
        }
    }
}
