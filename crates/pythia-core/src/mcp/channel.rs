//! The way from the small program an AI program starts (`pythia mcp`) to the
//! running Chartaurus: a named pipe on Windows, a socket in the user's own folder
//! elsewhere. No network port: the system lets only this user in.

use std::io;

use tokio::io::{AsyncRead, AsyncWrite};

/// Which Chartaurus: the desktop app or the backend. Both may run at once.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Host {
    Desktop,
    Server,
    /// For the tests, so that they never meet a running Chartaurus.
    #[cfg(test)]
    Test(u32),
}

impl Host {
    fn word(self) -> String {
        match self {
            Host::Desktop => "desktop".into(),
            Host::Server => "server".into(),
            #[cfg(test)]
            Host::Test(n) => format!("test-{}-{n}", std::process::id()),
        }
    }
}

pub trait Stream: AsyncRead + AsyncWrite + Unpin + Send {}
impl<T: AsyncRead + AsyncWrite + Unpin + Send> Stream for T {}

#[cfg(windows)]
mod system {
    use super::*;
    use std::os::windows::io::AsRawHandle;
    use std::time::Duration;
    use tokio::net::windows::named_pipe::{ClientOptions, NamedPipeClient, NamedPipeServer, ServerOptions};
    use windows_sys::Win32::Foundation::CloseHandle;
    use windows_sys::Win32::System::Pipes::GetNamedPipeServerProcessId;
    use windows_sys::Win32::System::WindowsProgramming::GetUserNameW;
    use windows_sys::Win32::System::Threading::{OpenProcess, QueryFullProcessImageNameW, PROCESS_QUERY_LIMITED_INFORMATION};

    const PIPE_BUSY: i32 = 231;

    /// Pipe names are shared by everyone on the computer, so the user is in it.
    /// Asked of the system: some AI programs start others without `USERNAME`.
    fn name(host: Host) -> String {
        let mut user = [0u16; 257];
        let mut len = user.len() as u32;
        // SAFETY: `len` is the room in `user`, and both outlive the call.
        let known = unsafe { GetUserNameW(user.as_mut_ptr(), &mut len) } != 0;
        // The length counts the closing zero.
        let user = if known { String::from_utf16_lossy(&user[..(len as usize).saturating_sub(1)]) } else { String::new() };
        let user: String = user.chars().map(|c| if c.is_alphanumeric() { c } else { '_' }).collect();
        format!(r"\\.\pipe\pythia-mcp-{}-{user}", host.word())
    }

    pub struct Listener {
        name: String,
        next: NamedPipeServer,
    }

    impl Listener {
        /// Fails when the name is taken, by a second Chartaurus or by anyone else.
        pub fn bind(host: Host) -> io::Result<Self> {
            let name = name(host);
            // Windows gives a pipe without a list of its own to its owner, the
            // administrators and the system; others cannot write to it, and
            // without a question there is no answer. Never from the network.
            let next = ServerOptions::new().first_pipe_instance(true).reject_remote_clients(true).create(&name)?;
            Ok(Listener { name, next })
        }

        pub async fn accept(&mut self) -> io::Result<NamedPipeServer> {
            self.next.connect().await?;
            let next = ServerOptions::new().reject_remote_clients(true).create(&self.name)?;
            Ok(std::mem::replace(&mut self.next, next))
        }
    }

    pub async fn connect(host: Host) -> io::Result<impl Stream> {
        let name = name(host);
        for _ in 0..40 {
            match ClientOptions::new().open(&name) {
                Err(e) if e.raw_os_error() == Some(PIPE_BUSY) => tokio::time::sleep(Duration::from_millis(50)).await,
                Ok(pipe) if !is_pythia(&pipe) => return Err(io::ErrorKind::PermissionDenied.into()),
                other => return other,
            }
        }
        Err(io::ErrorKind::TimedOut.into())
    }

    /// Anyone on this computer can take a free pipe name. So the program at
    /// the other end has to be the file this one was started from.
    fn is_pythia(pipe: &NamedPipeClient) -> bool {
        let mut path = [0u16; 1024];
        let mut len = path.len() as u32;
        let mut id = 0;
        // SAFETY: the pipe is open, `id`, `path` and `len` outlive the calls,
        // `len` is the room in `path`, and the process handle is closed once.
        let known = unsafe {
            if GetNamedPipeServerProcessId(pipe.as_raw_handle().cast(), &mut id) == 0 {
                return false;
            }
            // Refused for a process of another user.
            let process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, id);
            if process.is_null() {
                return false;
            }
            let ok = QueryFullProcessImageNameW(process, 0, path.as_mut_ptr(), &mut len) != 0;
            CloseHandle(process);
            ok
        };
        let theirs = std::path::PathBuf::from(String::from_utf16_lossy(&path[..len as usize])).canonicalize();
        let ours = std::env::current_exe().and_then(|p| p.canonicalize());
        known && matches!((theirs, ours), (Ok(a), Ok(b)) if a == b)
    }
}

#[cfg(unix)]
mod system {
    use super::*;
    use std::os::unix::fs::{DirBuilderExt, PermissionsExt};
    use std::path::PathBuf;
    use tokio::net::{UnixListener, UnixStream};

    fn path(host: Host) -> io::Result<PathBuf> {
        let home = std::env::var_os("HOME").filter(|h| !h.is_empty()).ok_or(io::ErrorKind::NotFound)?;
        Ok(PathBuf::from(home).join(".pythia").join(format!("mcp-{}.sock", host.word())))
    }

    pub struct Listener {
        path: PathBuf,
        socket: UnixListener,
    }

    impl Listener {
        /// Fails when a second Chartaurus of this user is listening already.
        pub fn bind(host: Host) -> io::Result<Self> {
            let path = path(host)?;
            let dir = path.parent().expect("has a folder");
            std::fs::DirBuilder::new().recursive(true).mode(0o700).create(dir)?;
            std::fs::set_permissions(dir, std::fs::Permissions::from_mode(0o700))?;
            if std::os::unix::net::UnixStream::connect(&path).is_ok() {
                return Err(io::ErrorKind::AddrInUse.into());
            }
            // Left behind by a Chartaurus that ended hard.
            match std::fs::remove_file(&path) {
                Err(e) if e.kind() != io::ErrorKind::NotFound => return Err(e),
                _ => {}
            }
            Ok(Listener { socket: UnixListener::bind(&path)?, path })
        }

        pub async fn accept(&mut self) -> io::Result<UnixStream> {
            self.socket.accept().await.map(|x| x.0)
        }
    }

    impl Drop for Listener {
        fn drop(&mut self) {
            let _ = std::fs::remove_file(&self.path);
        }
    }

    pub async fn connect(host: Host) -> io::Result<impl Stream> {
        UnixStream::connect(path(host)?).await
    }
}

pub use system::{connect, Listener};
