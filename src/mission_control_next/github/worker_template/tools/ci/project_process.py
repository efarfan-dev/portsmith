"""Bounded remote process capture, with an explicit credential-free environment."""
import os
import selectors
import signal
import subprocess
import time
from backend.app.worker_data import Refused

class _Stream:
    """One output stream: all of it up to `limit`, then, if it keeps going, only its last part.

    With `keep_going`, a command that prints more than a log may hold runs to its end instead of being
    stopped. What is kept is its start and its end, whole lines only, with a line between them saying how
    many bytes were left out, and all of it fits in `limit`. Without it, too much output stops the command,
    as it always has.
    """

    def __init__(self, limit, keep_going):
        self.limit, self.keep_going = limit, keep_going
        self.start, self.end, self.dropped, self.over = bytearray(), bytearray(), 0, False

    def add(self, raw):
        """Keep raw; False when the command must be stopped because it printed too much."""
        room = self.limit - len(self.start)
        self.start.extend(raw[:room])
        rest = raw[room:]
        if not rest:
            return True
        self.over = True
        if not self.keep_going:
            return False
        self.end.extend(rest)
        surplus = len(self.end) - self.limit // 2
        if surplus > 0:
            del self.end[:surplus]
            self.dropped += surplus
        return True

    def kept(self):
        if not self.over or not self.keep_going:
            return bytes(self.start)
        total = len(self.start) + self.dropped + len(self.end)
        half = self.limit // 2 - 128
        head = bytes(self.start[:half])
        head = head[: head.rfind(b"\n") + 1] or head
        whole = bytes(self.start) + bytes(self.end) if not self.dropped else bytes(self.end)
        tail = whole[-half:]
        tail = tail[tail.find(b"\n") + 1 :] if b"\n" in tail[:-1] else tail
        head = head.decode("utf-8", "ignore").encode()
        tail = tail.decode("utf-8", "ignore").encode()
        note = ("[Portsmith left out %d bytes of this output here]\n" % (total - len(head) - len(tail))).encode()
        return head + note + tail


def capture(argv, *, data=None, seconds=15, limit=16384, env=None, cwd=None, keep_going=False):
    """Bound streams/lifetime and reap the process group after each command."""
    if os.name == 'nt':
        return _windows_capture(argv, data=data, seconds=seconds, limit=limit, env=env, cwd=cwd, keep_going=keep_going)
    child = subprocess.Popen(argv, stdin=subprocess.PIPE if data is not None else subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=cwd, start_new_session=True)
    buffers = {'stdout': _Stream(limit, keep_going), 'stderr': _Stream(limit, keep_going)}
    started = time.monotonic()
    offset = 0
    reason = None
    try:
        with selectors.DefaultSelector() as selection:
            for pipe, label in ((child.stdout, 'stdout'), (child.stderr, 'stderr')):
                os.set_blocking(pipe.fileno(), False)
                selection.register(pipe, selectors.EVENT_READ, label)
            if data is not None:
                os.set_blocking(child.stdin.fileno(), False)
                selection.register(child.stdin, selectors.EVENT_WRITE, 'stdin')
            while selection.get_map() or child.poll() is None:
                if time.monotonic() - started > seconds:
                    reason = 'CLI_TIMEOUT'
                    break
                for key, _ in selection.select(.05):
                    if key.data == 'stdin':
                        try:
                            offset += os.write(key.fileobj.fileno(), data[offset:offset + 65536])
                        except BrokenPipeError:
                            offset = len(data)
                        if offset == len(data):
                            selection.unregister(key.fileobj)
                            key.fileobj.close()
                    else:
                        raw = os.read(key.fileobj.fileno(), 65536)
                        if not raw:
                            selection.unregister(key.fileobj)
                            continue
                        if not buffers[key.data].add(raw):
                            reason = 'CLI_OUTPUT_LIMIT'
                            break
                if reason:
                    break
    finally:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            code = child.wait(timeout=3)
        except subprocess.TimeoutExpired:
            raise Refused('Remote process reaping is unconfirmed; preserve the execution evidence.') from None
        for pipe in (child.stdin, child.stdout, child.stderr):
            if pipe and not pipe.closed:
                pipe.close()
    return dict(exit_code=code, reason=reason, stdout=buffers['stdout'].kept(),
                stderr=buffers['stderr'].kept(), child_reaped=True,
                elapsed_seconds=round(time.monotonic() - started, 3))


def _windows_capture(argv, *, data, seconds, limit, env, cwd, keep_going=False):
    """Native pipes plus a kill-on-close Windows Job Object for descendants."""
    import ctypes as C
    from ctypes import wintypes as W
    import threading
    class Basic(C.Structure):
        _fields_=[('process_time',C.c_int64),('job_time',C.c_int64),('flags',W.DWORD),('minimum',C.c_size_t),('maximum',C.c_size_t),('active',W.DWORD),('affinity',C.c_size_t),('priority',W.DWORD),('scheduling',W.DWORD)]
    class Counters(C.Structure):
        _fields_=[(name,C.c_uint64) for name in ('read_ops','write_ops','other_ops','read_bytes','write_bytes','other_bytes')]
    class Extended(C.Structure):
        _fields_=[('basic',Basic),('io',Counters),('process_memory',C.c_size_t),('job_memory',C.c_size_t),('peak_process',C.c_size_t),('peak_job',C.c_size_t)]
    kernel=C.WinDLL('kernel32',use_last_error=True)
    kernel.CreateJobObjectW.restype=W.HANDLE
    kernel.CreateJobObjectW.argtypes=[C.c_void_p,W.LPCWSTR]
    kernel.SetInformationJobObject.argtypes=[W.HANDLE,C.c_int,C.c_void_p,W.DWORD]
    kernel.AssignProcessToJobObject.argtypes=[W.HANDLE,W.HANDLE]
    kernel.CloseHandle.argtypes=[W.HANDLE]
    job=kernel.CreateJobObjectW(None,None)
    info=Extended();info.basic.flags=0x2000
    if not job or not kernel.SetInformationJobObject(job,9,C.byref(info),C.sizeof(info)):
        if job:kernel.CloseHandle(job)
        raise Refused('Windows process-tree cleanup could not be armed; no command was started.')
    child=None;threads=[];buffers={'stdout':_Stream(limit,keep_going),'stderr':_Stream(limit,keep_going)};overflow=threading.Event();started=time.monotonic();reason=None
    try:
        child=subprocess.Popen(argv,stdin=subprocess.PIPE if data is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,cwd=cwd,creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        if not kernel.AssignProcessToJobObject(job,W.HANDLE(int(child._handle))):
            child.kill();child.wait(timeout=3)
            raise Refused('Windows process-tree ownership failed; command was stopped and no success is asserted.')
        def read(pipe,label):
            while True:
                chunk=pipe.read(4096)
                if not chunk:break
                if not buffers[label].add(chunk):overflow.set()
        for label in buffers:
            thread=threading.Thread(target=read,args=(getattr(child,label),label),daemon=True);thread.start();threads.append(thread)
        def write():
            try:child.stdin.write(data);child.stdin.close()
            except (BrokenPipeError,OSError):pass
        if data is not None:
            thread=threading.Thread(target=write,daemon=True);thread.start();threads.append(thread)
        while child.poll() is None:
            if overflow.is_set():reason='CLI_OUTPUT_LIMIT';break
            if time.monotonic()-started>seconds:reason='CLI_TIMEOUT';break
            time.sleep(.02)
    finally:
        kernel.CloseHandle(job)  # Kills every owned descendant even after parent exit.
        if child is not None:
            try:code=child.wait(timeout=3)
            except subprocess.TimeoutExpired:raise Refused('Windows process reaping unconfirmed; no cleanup success receipt.') from None
            for thread in threads:thread.join(timeout=3)
            if any(t.is_alive() for t in threads):raise Refused('Windows stream/process cleanup unconfirmed.')
            for pipe in (child.stdin,child.stdout,child.stderr):
                if pipe and not pipe.closed:pipe.close()
    if overflow.is_set():reason=reason or 'CLI_OUTPUT_LIMIT'
    return dict(exit_code=code,reason=reason,stdout=buffers['stdout'].kept(),stderr=buffers['stderr'].kept(),child_reaped=True,elapsed_seconds=round(time.monotonic()-started,3))
