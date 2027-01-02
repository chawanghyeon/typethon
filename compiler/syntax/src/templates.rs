mod filled;
pub(crate) mod nodes;
mod shape;
mod signature;

use std::collections::{BTreeMap, BTreeSet};

use ruff_python_ast as py;
use ruff_python_ast::visitor::transformer::Transformer;
use ruff_text_size::Ranged;

use filled::{Filled, Names};
use shape::Shape;
use signature::Signature;

type Templates = BTreeMap<String, py::StmtFunctionDef>;

struct Layer<'a> {
    class: Option<&'a str>,
    shown: String,
    below: Vec<py::Stmt>,
}

pub(crate) fn expanded(body: &mut py::Suite) {
    let mut specs: BTreeSet<String> = body.iter().filter_map(shape::spec_named).collect();
    let mut known = Templates::new();
    for stmt in body.iter() {
        let py::Stmt::FunctionDef(def) = stmt else { continue };
        specs.extend(shape::own_specs(def));
        if Shape::of(def, &specs).is_some() {
            known.insert(def.name.to_string(), def.clone());
        }
    }
    if known.is_empty() {
        return;
    }
    let stack = Stack { known, specs };
    for stmt in std::mem::take(body) {
        match stmt {
            py::Stmt::FunctionDef(def) => {
                let mut layer = Layer { class: None, shown: def.name.to_string(), below: Vec::new() };
                body.extend(stack.expanded(def, &mut layer));
            }
            py::Stmt::ClassDef(class) => stack.methods_expanded(class, body),
            _ => body.push(stmt),
        }
    }
    stack.cleared(body);
}

struct Stack {
    known: Templates,
    specs: BTreeSet<String>,
}

impl Stack {
    fn methods_expanded(&self, mut class: py::StmtClassDef, out: &mut py::Suite) {
        let name = class.name.to_string();
        let mut below = Vec::new();
        let is_open = class.type_params.is_some();
        for stmt in std::mem::take(&mut class.body) {
            match stmt {
                py::Stmt::FunctionDef(def) if !is_open => {
                    let shown = def.name.to_string();
                    let mut layer = Layer { class: Some(&name), shown, below: Vec::new() };
                    class.body.extend(self.expanded(def, &mut layer));
                    below.append(&mut layer.below);
                }
                _ => class.body.push(stmt),
            }
        }
        out.push(py::Stmt::ClassDef(class));
        out.extend(below);
    }

    fn template(&self, decorator: &py::Decorator) -> Option<&py::StmtFunctionDef> {
        self.known.get(nodes::called(&decorator.expression)?)
    }

    fn expanded(&self, def: py::StmtFunctionDef, layer: &mut Layer) -> Vec<py::Stmt> {
        let found = def.decorator_list.iter().position(|one| self.template(one).is_some());
        let Some((at, template)) = found.and_then(|at| Some((at, self.template(&def.decorator_list[at])?)))
        else {
            return vec![py::Stmt::FunctionDef(def)];
        };
        match self.applied(&def, (at, template), layer) {
            Some(made) => made,
            None => vec![py::Stmt::FunctionDef(def)],
        }
    }

    fn applied(
        &self,
        def: &py::StmtFunctionDef,
        (at, template): (usize, &py::StmtFunctionDef),
        layer: &mut Layer,
    ) -> Option<Vec<py::Stmt>> {
        let shape = Shape::of(template, &self.specs)?;
        let (above, rest) = def.decorator_list.split_at(at);
        let (used, under) = rest.split_first()?;
        let signature = Signature::of(def, layer.class)?;
        let filling = signature.bound(&shape)?;
        let home = layer.class.map_or_else(String::new, |class| format!("{class}."));
        let (inside, maker, value) = (
            format!("{}$of", def.name),
            format!("{}${home}{}", template.name, def.name),
            format!("{home}{}$by", def.name),
        );
        let is_static = |one: &&py::Decorator| nodes::last_word(&one.expression) == Some("staticmethod");
        let fixed = def.decorator_list.iter().find(is_static);
        let mut hidden = signature.flat(def, &inside);
        hidden.decorator_list =
            fixed.into_iter().chain(under.iter().filter(|one| !is_static(one))).cloned().collect();
        let mut inner = Layer { class: layer.class, shown: layer.shown.clone(), below: Vec::new() };
        let beside = self.expanded(hidden, &mut inner);
        let names = Names::of(&inner.shown, &home);
        let filled = Filled::new(&shape, &filling, names, &self.specs);
        let mut copy = py::Stmt::FunctionDef(template.clone());
        filled.visit_stmt(&mut copy);
        if filled.is_open() {
            return None;
        }
        if let py::Stmt::FunctionDef(copy) = &mut copy {
            copy.name.id = py::name::Name::new(&maker);
        }
        let range = used.expression.range();
        let named = def.name.range;
        let given = match layer.class {
            Some(class) => nodes::attribute(nodes::name(class, named), &inside, named),
            None => nodes::name(&inside, named),
        };
        let mut callee = nodes::renamed(used.expression.clone(), &maker);
        let mut first = vec![copy];
        if callee.is_call_expr() {
            let kept = format!("{home}{}$to", def.name);
            first.push(nodes::assigned(&kept, callee, range));
            callee = nodes::name(&kept, range);
        }
        let made = nodes::assigned(&value, nodes::call(callee, vec![given], range), range);
        let mut out = Vec::new();
        let place = if layer.class.is_some() { &mut layer.below } else { &mut out };
        place.extend(first);
        place.append(&mut inner.below);
        out.extend(beside);
        let place = if layer.class.is_some() { &mut layer.below } else { &mut out };
        place.push(made);
        layer.shown = inner.shown;
        if !shape.keeps_name {
            layer.shown.clone_from(&shape.wrapper);
        }
        let above = above.iter().chain(under.iter().filter(is_static)).cloned().collect();
        out.push(py::Stmt::FunctionDef(signature.outside(def, (above, &value), &filling)));
        Some(out)
    }

    fn cleared(&self, body: &mut py::Suite) {
        let is_template = |stmt: &py::Stmt| matches!(stmt, py::Stmt::FunctionDef(def) if self.known.contains_key(&*def.name));
        let others = body.iter().filter(|stmt| !is_template(stmt) && shape::spec_named(stmt).is_none());
        let used = nodes::names_in(others);
        let is_left = self.known.keys().chain(&self.specs).any(|name| used.contains(name));
        if is_left {
            return;
        }
        body.retain(|stmt| !is_template(stmt) && shape::spec_named(stmt).is_none());
        for stmt in body.iter_mut() {
            match stmt {
                py::Stmt::ImportFrom(import) => {
                    import.names.retain(|one| !matches!(&*one.name, "ParamSpec" | "Concatenate"));
                }
                _ => continue,
            }
        }
        body.retain(|stmt| !matches!(stmt, py::Stmt::ImportFrom(import) if import.names.is_empty()));
    }
}
