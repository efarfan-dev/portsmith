"""Bounded remote process capture, with an explicit credential-free environment."""
import os
import selectors
import signal
import subprocess
import time
from backend.app.worker_data import Refused

def capture(argv, *, data=None, seconds=15, limit=16384, env=None, cwd=None):
    """Bound streams/lifetime and reap the process group after each command."""
    if os.name == 'nt':
        return _windows_capture(argv, data=data, seconds=seconds, limit=limit, env=env, cwd=cwd)
    child = subprocess.Popen(argv, stdin=subprocess.PIPE if data is not None else subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=cwd, start_new_session=True)
    buffers = {'stdout': bytearray(), 'stderr': bytearray()}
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
                        remaining = limit - len(buffers[key.data])
                        buffers[key.data].extend(raw[:remaining])
                        if len(raw) > remaining:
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
    return dict(exit_code=code, reason=reason, stdout=bytes(buffers['stdout']),
                stderr=bytes(buffers['stderr']), child_reaped=True,
                elapsed_seconds=round(time.monotonic() - started, 3))


def _windows_capture(argv, *, data, seconds, limit, env, cwd):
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
    child=None;threads=[];buffers={'stdout':bytearray(),'stderr':bytearray()};overflow=threading.Event();started=time.monotonic();reason=None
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
                remaining=limit-len(buffers[label]);buffers[label].extend(chunk[:remaining])
                if len(chunk)>remaining:overflow.set()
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
    return dict(exit_code=code,reason=reason,stdout=bytes(buffers['stdout']),stderr=bytes(buffers['stderr']),child_reaped=True,elapsed_seconds=round(time.monotonic()-started,3))
