"""Use the compiled dispatcher or the unchanged Python source entry points."""
from pathlib import Path
import os
import subprocess
import sys
from app_paths import APP_DIR, APP_EXE, IS_COMPILED

ROOT = APP_DIR


def watch_onefile_parent(on_exit):
    """Notify the GUI when its actual onefile bootstrap process is terminated."""
    if not IS_COMPILED or os.name != 'nt': return None
    try: parent = int(os.environ.get('NUITKA_ONEFILE_PARENT', '0'))
    except ValueError: return None
    if parent <= 0 or parent != os.getppid(): return None
    import ctypes
    from ctypes import wintypes
    import threading

    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.CloseHandle.restype = wintypes.BOOL
    # A wait requires SYNCHRONIZE. Keep this handle so PID reuse cannot select
    # another process, including when an external tool retains the dead parent.
    handle = kernel.OpenProcess(0x00100000, False, parent)
    if not handle:
        if ctypes.get_last_error() == 87: on_exit()  # Already gone.
        return None

    def monitor():
        try: exited = kernel.WaitForSingleObject(handle, 0xffffffff) == 0
        finally: kernel.CloseHandle(handle)
        if exited: on_exit()  # The callback queues work; it must not call Tk.

    thread = threading.Thread(target=monitor, daemon=True, name='launcher-parent')
    try: thread.start()
    except Exception:
        kernel.CloseHandle(handle)
        raise
    return thread


def child_environment():
    env=os.environ.copy()
    for name in tuple(env):
        if name.startswith('NUITKA_ONEFILE_') or name=='NUITKA_ORIGINAL_ARGV0': env.pop(name)
    return env


def terminate_child(child):
    if child.poll() is not None: return
    if IS_COMPILED and os.name=='nt':
        subprocess.run(['taskkill','/PID',str(child.pid),'/T','/F'],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW,check=False)
    else: child.terminate()
    child.wait(15)


def child_command(kind, *arguments):
    if IS_COMPILED:
        return [str(APP_EXE), '--'+kind, *map(str, arguments)]
    python=Path(sys.executable).with_name('python.exe')
    if not python.is_file(): python=Path(sys.executable)
    entries={'runtime':['launcher_runtime.py'],
             'multiplayer-hub':[str(Path(__file__).resolve().parent/'multiplayer_host.py')],
             'serve':['-m','authorization_server.server']}
    return [str(python),'-X','utf8',*entries[kind],*map(str,arguments)]


