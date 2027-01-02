use std::ffi::{CStr, CString, c_char, c_int, c_long, c_ulong, c_void};

use crate::processes::small;
use crate::state::{State, Str, Text};
use crate::strings::{signed, size};

type Pointer = *mut c_void;

unsafe extern "C" {
    fn dlopen(path: *const c_char, how: c_int) -> Pointer;
    fn dlsym(library: Pointer, name: *const c_char) -> Pointer;
    fn dlclose(library: Pointer) -> c_int;
}

#[cfg(target_os = "macos")]
const LIBRARIES: [&CStr; 5] = [
    c"/opt/homebrew/lib/libssl.dylib",
    c"/opt/homebrew/opt/openssl@3/lib/libssl.dylib",
    c"/usr/local/lib/libssl.dylib",
    c"/usr/local/opt/openssl@3/lib/libssl.dylib",
    c"libssl.3.dylib",
];
#[cfg(not(target_os = "macos"))]
const LIBRARIES: [&CStr; 3] = [c"libssl.so.3", c"libssl.so.1.1", c"libssl.so"];

const BUNDLES: [&CStr; 3] =
    [c"/etc/ssl/cert.pem", c"/etc/ssl/certs/ca-certificates.crt", c"/etc/pki/tls/certs/ca-bundle.crt"];

const NOW: c_int = 2;
const SET_MODE: c_int = 33;
const SET_LEAST_VERSION: c_int = 123;
const SET_HOST: c_int = 55;
const PARTIAL_AND_MOVING: c_long = 3;
const TLS_1_2: c_long = 0x0303;
const WANTS_READ: c_int = 2;
const WANTS_WRITE: c_int = 3;
const BY_SYSTEM: c_int = 5;
const ENDED: c_int = 6;
const CUT: &str = "UNEXPECTED_EOF_WHILE_READING";

const READS: i64 = -1;
const WRITES: i64 = -2;
const FAILED: i64 = -3;
const IS_CUT: i64 = -4;
const UNTRUSTED: i64 = -5;

#[derive(Clone, Copy)]
struct Calls {
    method: unsafe extern "C" fn() -> Pointer,
    context_new: unsafe extern "C" fn(Pointer) -> Pointer,
    context_free: unsafe extern "C" fn(Pointer),
    context_set: unsafe extern "C" fn(Pointer, c_int, c_long, Pointer) -> c_long,
    context_verify: unsafe extern "C" fn(Pointer, c_int, Pointer),
    context_paths: unsafe extern "C" fn(Pointer) -> c_int,
    context_trusts: unsafe extern "C" fn(Pointer, *const c_char, *const c_char) -> c_int,
    new: unsafe extern "C" fn(Pointer) -> Pointer,
    free: unsafe extern "C" fn(Pointer),
    over: unsafe extern "C" fn(Pointer, c_int) -> c_int,
    connect: unsafe extern "C" fn(Pointer) -> c_int,
    read: unsafe extern "C" fn(Pointer, *mut u8, c_int) -> c_int,
    write: unsafe extern "C" fn(Pointer, *const u8, c_int) -> c_int,
    shutdown: unsafe extern "C" fn(Pointer) -> c_int,
    error: unsafe extern "C" fn(Pointer, c_int) -> c_int,
    set: unsafe extern "C" fn(Pointer, c_int, c_long, *const c_char) -> c_long,
    host: unsafe extern "C" fn(Pointer, *const c_char) -> c_int,
    param: unsafe extern "C" fn(Pointer) -> Pointer,
    address: unsafe extern "C" fn(Pointer, *const c_char) -> c_int,
    verified: unsafe extern "C" fn(Pointer) -> c_long,
    verify_text: unsafe extern "C" fn(c_long) -> *const c_char,
    last: unsafe extern "C" fn() -> c_ulong,
    forget: unsafe extern "C" fn(),
    reason: unsafe extern "C" fn(c_ulong) -> *const c_char,
}

unsafe fn named<F: Copy>(library: Pointer, name: &CStr) -> Option<F> {
    unsafe {
        let found = dlsym(library, name.as_ptr());
        if found.is_null() { None } else { Some(std::mem::transmute_copy(&found)) }
    }
}

impl Calls {
    unsafe fn of(library: Pointer) -> Option<Self> {
        unsafe {
            Some(Self {
                method: named(library, c"TLS_client_method")?,
                context_new: named(library, c"SSL_CTX_new")?,
                context_free: named(library, c"SSL_CTX_free")?,
                context_set: named(library, c"SSL_CTX_ctrl")?,
                context_verify: named(library, c"SSL_CTX_set_verify")?,
                context_paths: named(library, c"SSL_CTX_set_default_verify_paths")?,
                context_trusts: named(library, c"SSL_CTX_load_verify_locations")?,
                new: named(library, c"SSL_new")?,
                free: named(library, c"SSL_free")?,
                over: named(library, c"SSL_set_fd")?,
                connect: named(library, c"SSL_connect")?,
                read: named(library, c"SSL_read")?,
                write: named(library, c"SSL_write")?,
                shutdown: named(library, c"SSL_shutdown")?,
                error: named(library, c"SSL_get_error")?,
                set: named(library, c"SSL_ctrl")?,
                host: named(library, c"SSL_set1_host")?,
                param: named(library, c"SSL_get0_param")?,
                address: named(library, c"X509_VERIFY_PARAM_set1_ip_asc")?,
                verified: named(library, c"SSL_get_verify_result")?,
                verify_text: named(library, c"X509_verify_cert_error_string")?,
                last: named(library, c"ERR_get_error")?,
                forget: named(library, c"ERR_clear_error")?,
                reason: named(library, c"ERR_reason_error_string")?,
            })
        }
    }

    fn loaded() -> Option<Self> {
        LIBRARIES.iter().find_map(|path| unsafe {
            let library = dlopen(path.as_ptr(), NOW);
            if library.is_null() {
                return None;
            }
            let found = Self::of(library);
            if found.is_none() {
                dlclose(library);
            }
            found
        })
    }

    fn said(&self) -> String {
        unsafe {
            let reason = (self.reason)((self.last)());
            if reason.is_null() {
                return "[SSL] the TLS connection failed (_ssl.c:1006)".to_owned();
            }
            let reason = CStr::from_ptr(reason).to_string_lossy();
            let name = reason.to_uppercase().replace(' ', "_");
            let shown = if name == CUT { "EOF occurred in violation of protocol" } else { &reason };
            format!("[SSL: {name}] {shown} (_ssl.c:1006)")
        }
    }
}

struct Client {
    calls: Calls,
    context: Pointer,
    verifies: bool,
}

impl Drop for Client {
    fn drop(&mut self) {
        unsafe {
            (self.calls.context_free)(self.context);
        }
    }
}

struct Session {
    calls: Calls,
    tls: Pointer,
    is_broken: bool,
}

impl Drop for Session {
    fn drop(&mut self) {
        unsafe {
            if !self.is_broken {
                (self.calls.forget)();
                (self.calls.shutdown)(self.tls);
            }
            (self.calls.free)(self.tls);
        }
    }
}

unsafe fn trusting(client: &Client, trusted: Text) -> bool {
    let calls = &client.calls;
    unsafe {
        if trusted.long != 0 {
            let is_folder = std::path::Path::new(trusted.read()).is_dir();
            let Ok(path) = CString::new(trusted.bytes()) else { return false };
            let none = std::ptr::null();
            let (file, folder) = if is_folder { (none, path.as_ptr()) } else { (path.as_ptr(), none) };
            return (calls.context_trusts)(client.context, file, folder) == 1;
        }
        (calls.context_paths)(client.context);
        if std::env::var_os("SSL_CERT_FILE").is_none() && std::env::var_os("SSL_CERT_DIR").is_none() {
            for path in BUNDLES {
                (calls.context_trusts)(client.context, path.as_ptr(), std::ptr::null());
            }
        }
        (calls.forget)();
    }
    true
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_tls_client(_state: &mut State, verifies: bool, trusted: Text) -> i64 {
    let Some(calls) = Calls::loaded() else { return 0 };
    unsafe {
        let context = (calls.context_new)((calls.method)());
        let client = Box::new(Client { calls, context, verifies });
        (calls.context_set)(context, SET_MODE, PARTIAL_AND_MOVING, std::ptr::null_mut());
        (calls.context_set)(context, SET_LEAST_VERSION, TLS_1_2, std::ptr::null_mut());
        (calls.context_verify)(context, c_int::from(verifies), std::ptr::null_mut());
        if verifies && !trusting(&client, trusted) {
            return -1;
        }
        signed(Box::into_raw(client).addr())
    }
}

unsafe fn client_at<'c>(client: i64) -> &'c Client {
    unsafe { &*std::ptr::with_exposed_provenance::<Client>(size(client)) }
}

unsafe fn session_at<'s>(session: i64) -> &'s mut Session {
    unsafe { &mut *std::ptr::with_exposed_provenance_mut::<Session>(size(session)) }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_tls_client_end(_state: &mut State, client: i64) {
    unsafe { drop(Box::from_raw(std::ptr::with_exposed_provenance_mut::<Client>(size(client)))) };
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_tls_start(
    _state: &mut State,
    client: i64,
    file: i64,
    host: Text,
    names: bool,
) -> i64 {
    let client = unsafe { client_at(client) };
    let calls = client.calls;
    let Ok(host) = CString::new(host.bytes()) else { return 0 };
    let is_address = host.to_str().is_ok_and(|text| text.parse::<std::net::IpAddr>().is_ok());
    unsafe {
        let tls = (calls.new)(client.context);
        if tls.is_null() {
            return 0;
        }
        let session = Box::new(Session { calls, tls, is_broken: true });
        (calls.over)(tls, small(file));
        if !is_address && !host.is_empty() {
            (calls.set)(tls, SET_HOST, 0, host.as_ptr());
        }
        if client.verifies && names {
            let set = if is_address {
                (calls.address)((calls.param)(tls), host.as_ptr())
            } else {
                (calls.host)(tls, host.as_ptr())
            };
            if set != 1 {
                return 0;
            }
        }
        signed(Box::into_raw(session).addr())
    }
}

unsafe fn outcome(session: &mut Session, done: c_int) -> i64 {
    if done > 0 {
        return i64::from(done);
    }
    match unsafe { (session.calls.error)(session.tls, done) } {
        WANTS_READ => READS,
        WANTS_WRITE => WRITES,
        ENDED => 0,
        how => {
            session.is_broken = true;
            let code = std::io::Error::last_os_error().raw_os_error().unwrap_or(0);
            if how != BY_SYSTEM {
                FAILED
            } else if code == 0 {
                IS_CUT
            } else {
                -1000 - i64::from(code)
            }
        }
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_tls_shake(_state: &mut State, session: i64) -> i64 {
    unsafe {
        let session = session_at(session);
        (session.calls.forget)();
        let done = (session.calls.connect)(session.tls);
        let found = outcome(session, done);
        session.is_broken = found <= 0;
        if found == FAILED && (session.calls.verified)(session.tls) != 0 { UNTRUSTED } else { found }
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_tls_read(_state: &mut State, session: i64, into: Text, at: i64, room: i64) -> i64 {
    unsafe {
        let session = session_at(session);
        (session.calls.forget)();
        let most = small(room.min(1 << 30));
        let done = (session.calls.read)(session.tls, into.start.cast_mut().add(size(at)), most);
        outcome(session, done)
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_tls_write(_state: &mut State, session: i64, from: Text, at: i64, count: i64) -> i64 {
    unsafe {
        let session = session_at(session);
        (session.calls.forget)();
        let done = (session.calls.write)(session.tls, from.start.add(size(at)), small(count.min(1 << 30)));
        outcome(session, done)
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_tls_said(state: &mut State, session: i64, is_untrusted: bool) -> Str {
    let session = unsafe { session_at(session) };
    let text = if is_untrusted {
        let why =
            unsafe { CStr::from_ptr((session.calls.verify_text)((session.calls.verified)(session.tls))) };
        let why = why.to_string_lossy();
        format!("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: {why} (_ssl.c:1006)")
    } else {
        session.calls.said()
    };
    Str::new(state, &text)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_tls_end(_state: &mut State, session: i64) {
    unsafe { drop(Box::from_raw(std::ptr::with_exposed_provenance_mut::<Session>(size(session)))) };
}
