//! Ends a started program together with everything it started. On Windows an
//! npm command is a script that starts the real program, so ending the script
//! alone would leave that one behind.

use tokio::process::Child;

/// While this lives the program may run. Dropped, or gone with Chartaurus itself,
/// the system ends the program and its children.
#[cfg(windows)]
pub struct Tree(windows_sys::Win32::Foundation::HANDLE);

// The handle is only ever closed, once, in `drop`.
#[cfg(windows)]
unsafe impl Send for Tree {}
#[cfg(windows)]
unsafe impl Sync for Tree {}

#[cfg(windows)]
impl Tree {
    pub fn hold(child: &Child) -> std::io::Result<Tree> {
        use windows_sys::Win32::System::JobObjects::{
            AssignProcessToJobObject, CreateJobObjectW, JobObjectExtendedLimitInformation, SetInformationJobObject,
            JOBOBJECT_EXTENDED_LIMIT_INFORMATION, JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
        };
        let process = child.raw_handle().ok_or(std::io::ErrorKind::NotFound)?;
        // SAFETY: both pointers may be null; the handle is checked before use.
        let job = unsafe { CreateJobObjectW(std::ptr::null(), std::ptr::null()) };
        if job.is_null() {
            return Err(std::io::Error::last_os_error());
        }
        let tree = Tree(job);
        // SAFETY: a plain C struct for which all zeroes means "no limits".
        let mut info: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = unsafe { std::mem::zeroed() };
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        let size = std::mem::size_of_val(&info) as u32;
        // SAFETY: `info` lives through the call and `size` is its size; `job`
        // and `process` are open handles.
        let ok = unsafe {
            SetInformationJobObject(job, JobObjectExtendedLimitInformation, std::ptr::from_ref(&info).cast(), size) != 0
                && AssignProcessToJobObject(job, process as _) != 0
        };
        if ok {
            Ok(tree)
        } else {
            Err(std::io::Error::last_os_error())
        }
    }
}

#[cfg(windows)]
impl Drop for Tree {
    fn drop(&mut self) {
        // SAFETY: the handle is ours and is closed nowhere else.
        unsafe { windows_sys::Win32::Foundation::CloseHandle(self.0) };
    }
}

/// Elsewhere such a command replaces itself with the real program, and
/// `kill_on_drop` ends that.
#[cfg(not(windows))]
pub struct Tree;

#[cfg(not(windows))]
impl Tree {
    pub fn hold(_: &Child) -> std::io::Result<Tree> {
        Ok(Tree)
    }
}
