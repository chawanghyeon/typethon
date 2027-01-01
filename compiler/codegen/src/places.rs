use mir::types::{ClassId, Type};
use mir::{Inside, Operand, Place, Root, Value};

use crate::func::FuncOut;
use crate::glue::{Glue, SLOTS};
use crate::kinds::PAIR;

impl FuncOut<'_, '_> {
    pub(crate) fn address(&mut self, place: &Place) -> String {
        let mut at = match place.root {
            Root::Local(local) => format!("%l{}", local.0),
            Root::Global(at) => format!("@value.{}", self.out.values[at]),
        };
        let (mut info, mut opens) = (String::new(), false);
        let mut so_far = Place { root: place.root, path: Vec::new() };
        for step in &place.path {
            let of = self.kind(&so_far);
            let is_pointer = matches!((step, &of), (Inside::Lent, Type::To(_)));
            let is_pointed = std::mem::replace(&mut opens, is_pointer);
            if matches!(step, Inside::Open(_)) && self.is_spread(&of) {
                info = self.loaded(&at);
            }
            at = match step {
                Inside::Deref => self.loaded(&at),
                Inside::Lent if is_pointer => self.loaded(&at),
                Inside::Member(_) if is_pointed => at,
                _ => self.inner(step, (&at, &info), &of),
            };
            so_far.path.push(step.clone());
        }
        at
    }

    fn inner(&mut self, step: &Inside, (at, info): (&str, &str), of: &Type) -> String {
        let held = self.out.kinds.held(of);
        match step {
            Inside::Field(n) => self.field((at, info), (of, &held), *n),
            Inside::Member(member) if matches!(of, Type::Union(_)) => self.payload(at, &held, member),
            Inside::Open(_) => {
                let data = self.line(&format!("getelementptr {PAIR}, ptr {at}, i32 0, i32 1"));
                self.loaded(&data)
            }
            _ => at.to_owned(),
        }
    }

    fn loaded(&mut self, at: &str) -> String {
        self.line(&format!("load ptr, ptr {at}"))
    }

    fn field(&mut self, (at, info): (&str, &str), (of, held): (&Type, &str), field: usize) -> String {
        if !info.is_empty() && self.is_spread(of) {
            return self.offset_of((at, info), of, field);
        }
        self.line(&format!("getelementptr {held}, ptr {at}, i32 0, i32 {field}"))
    }

    fn is_spread(&self, of: &Type) -> bool {
        of.class().is_some_and(|class| self.out.kinds.classes.is_spread(class))
    }

    fn offset_of(&mut self, (data, info): (&str, &str), of: &Type, field: usize) -> String {
        let classes = self.out.kinds.classes;
        let fields = classes.protocol_fields();
        let at = fields.iter().position(|(id, at)| Some(*id) == of.class() && *at == field);
        let at = SLOTS + self.out.kinds.tables.field(at.unwrap_or(0));
        let place = self.line(&format!("getelementptr i64, ptr {info}, i64 {at}"));
        let offset = self.line(&format!("load i64, ptr {place}"));
        self.line(&format!("getelementptr i8, ptr {data}, i64 {offset}"))
    }

    fn payload(&mut self, at: &str, held: &str, member: &Type) -> String {
        if matches!(member, Type::Union(_)) {
            return at.to_owned();
        }
        let inside = self.line(&format!("getelementptr {held}, ptr {at}, i32 0, i32 1"));
        if self.out.kinds.classes.is_boxed(member) {
            return self.line(&format!("load ptr, ptr {inside}"));
        }
        inside
    }

    pub(crate) fn copy_glue(&mut self, to: &str, from: &str, of: &Type) {
        if self.out.kinds.classes.needs_drop(of) {
            let glue = self.out.glue(Glue::Copy, of);
            self.add(&format!("call void {glue}(ptr {to}, ptr {from})"));
        } else {
            self.moved(to, from, of);
        }
    }

    pub(crate) fn unboxed(&mut self, place: &Place, at: &str) {
        if let Some(Inside::Member(member)) = place.path.last()
            && self.out.kinds.classes.is_boxed(member)
        {
            self.add(&format!("call void @give(ptr {at})"));
        }
    }

    pub(crate) fn bits(&mut self, operand: &Operand) -> String {
        match operand {
            Operand::Constant(value) => self.out.texts.literal(value),
            Operand::Refer(place, _) => self.address(place),
            Operand::Copy(place) | Operand::Move(place) | Operand::Peek(place) => {
                let held = self.out.kinds.held(&self.kind(place));
                let at = self.address(place);
                let made = self.line(&format!("load {held}, ptr {at}"));
                if matches!(operand, Operand::Copy(_)) && self.kind(place) == Type::Str {
                    let block = self.line(&format!("extractvalue {{ ptr, i64 }} {made}, 0"));
                    self.add(&format!("call void @keep_text(ptr {block})"));
                }
                made
            }
        }
    }

    pub(crate) fn put(&mut self, operand: &Operand, into: &str, of: &Type) {
        match operand {
            Operand::Refer(place, _) => {
                let at = self.address(place);
                self.add(&format!("store ptr {at}, ptr {into}"));
            }
            Operand::Copy(place) if !of.is_register() => {
                let from = self.address(place);
                self.copy_glue(into, &from, of);
            }
            Operand::Move(place) | Operand::Peek(place) if !of.is_register() => {
                let from = self.address(place);
                self.moved(into, &from, of);
                self.unboxed(place, &from);
            }
            _ => {
                let made = self.bits(operand);
                let held = self.out.kinds.held(of);
                self.add(&format!("store {held} {made}, ptr {into}"));
            }
        }
    }

    pub(crate) fn set(&mut self, into: &Place, value: &Value) {
        let of = self.kind(into);
        let at = self.address(into);
        match value {
            Value::Use(operand) => self.put(operand, &at, &of),
            Value::Make(parts) => self.make(parts, &at, &of),
            Value::Wrap(member, operand) => self.wrap(member, operand, &at, &of),
            Value::Widen(from, operand) => self.widened((from, operand), &at, &of),
            Value::Box(class, operand) => self.boxed(*class, operand, &at),
            Value::Take => {
                self.out.declare("tt_take", "void @tt_take(ptr, ptr)");
                self.add(&format!("call void @tt_take(ptr @tt_state, ptr {at})"));
            }
            _ => {
                let made = self.computed(value, &of);
                let held = self.out.kinds.held(&of);
                self.add(&format!("store {held} {made}, ptr {at}"));
            }
        }
    }

    fn make(&mut self, parts: &[Operand], at: &str, of: &Type) {
        let kinds: Vec<Type> = match of {
            Type::Tuple(all) => all.to_vec(),
            _ => of.class().map_or(Vec::new(), |id| {
                self.out.kinds.classes[id].fields.iter().map(|field| field.kind.clone()).collect()
            }),
        };
        let held = self.out.kinds.held(of);
        for (n, (part, kind)) in parts.iter().zip(&kinds).enumerate() {
            let field = self.line(&format!("getelementptr {held}, ptr {at}, i32 0, i32 {n}"));
            self.put(part, &field, kind);
        }
    }

    pub(crate) fn room(&mut self, of: &Type) -> String {
        let bytes = self.out.kinds.bytes(of);
        self.line(&format!("call ptr @take(i64 {bytes})"))
    }

    fn wrap(&mut self, member: &Type, operand: &Operand, at: &str, of: &Type) {
        let number = self.out.kinds.number(member);
        let held = self.out.kinds.held(of);
        self.add(&format!("store i64 {number}, ptr {at}"));
        let inside = self.line(&format!("getelementptr {held}, ptr {at}, i32 0, i32 1"));
        if self.out.kinds.classes.is_boxed(member) {
            let room = self.kept_at(operand, member);
            self.add(&format!("store ptr {room}, ptr {inside}"));
        } else {
            self.put_bits(operand, &inside, member);
        }
    }

    pub(crate) fn put_bits(&mut self, operand: &Operand, into: &str, of: &Type) {
        if let Operand::Refer(place, _) = operand {
            let from = self.address(place);
            return self.moved(into, &from, of);
        }
        self.put(operand, into, of);
    }

    fn kept_at(&mut self, operand: &Operand, of: &Type) -> String {
        if let Operand::Refer(place, _) = operand {
            return self.address(place);
        }
        let room = self.room(of);
        self.put(operand, &room, of);
        room
    }

    fn boxed(&mut self, class: ClassId, operand: &Operand, at: &str) {
        let classes = self.out.kinds.classes;
        let name = classes[class].name.clone();
        let bare = classes.bare(&Type::Class(class, name));
        self.add(&format!("store ptr {}, ptr {at}", self.out.kinds.info(class)));
        let room = self.kept_at(operand, &bare);
        let data = self.line(&format!("getelementptr {PAIR}, ptr {at}, i32 0, i32 1"));
        self.add(&format!("store ptr {room}, ptr {data}"));
    }

    pub(crate) fn is_one_of(&mut self, place: &Place, members: &[Type]) -> String {
        let at = self.address(place);
        let tag = self.line(&format!("load i64, ptr {at}"));
        let mut found = "false".to_owned();
        for member in members {
            let number = self.out.kinds.number(member);
            let same = self.line(&format!("icmp eq i64 {tag}, {number}"));
            found = self.line(&format!("or i1 {found}, {same}"));
        }
        found
    }

    pub(crate) fn is_class(&mut self, from: &str, class: ClassId) -> String {
        let mut found = String::new();
        for one in self.out.kinds.classes.tests_of(class) {
            let info = self.out.kinds.info(one);
            let is = self.line(&format!("call i1 @is_class(ptr {from}, ptr {info})"));
            found = if found.is_empty() { is } else { self.line(&format!("or i1 {found}, {is}")) };
        }
        found
    }

    pub(crate) fn raised_class(&mut self, classes: &[ClassId]) -> String {
        let info = self.line("load ptr, ptr getelementptr (i8, ptr @tt_state, i64 8)");
        let mut found = "false".to_owned();
        for class in classes {
            let is = self.is_class(&info, *class);
            found = self.line(&format!("or i1 {found}, {is}"));
        }
        found
    }
}
