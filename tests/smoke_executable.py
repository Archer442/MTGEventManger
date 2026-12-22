"""Start the built executable and check that the main window really opens.

python tests/smoke_executable.py "dist/MTGA Event Manager"

A running process is not enough: a windowed app that fails at the start stays open to show the error.
The app uses a temporary home, so the real data are never touched.
"""
import os
import subprocess
import sys
import tempfile
import time

STARTUP_TIMEOUT = 40  # the first start of a one-file executable has to unpack itself
SETTLE_TIME = 5


def smoke_test(executable):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
        data_dir = os.path.join(home, "Documents" if sys.platform == "win32" else "data", "MTGA_Event_Manager")
        env = {**os.environ, "HOME": home, "USERPROFILE": home, "XDG_DATA_HOME": os.path.join(home, "data")}
        process = subprocess.Popen([os.path.abspath(executable)], env=env, stderr=subprocess.PIPE, text=True)
        try:
            deadline = time.monotonic() + STARTUP_TIMEOUT
            while not os.path.isdir(os.path.join(data_dir, "events")):
                if process.poll() is not None:
                    return f"closed at the start:\n{process.stderr.read()}"
                if time.monotonic() > deadline:
                    return "the main window did not open"
                time.sleep(0.2)
            time.sleep(SETTLE_TIME)
            if process.poll() is not None:
                return f"closed after opening:\n{process.stderr.read()}"
            with open(os.path.join(data_dir, "app_files", "errors.log"), encoding="utf-8") as f:
                error_log = f.read()
            return error_log if "ERROR in" in error_log else None
        finally:
            if sys.platform == "win32":  # the one-file executable runs the app in a child process
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
            else:
                process.terminate()
            process.wait()


if __name__ == "__main__":
    problem = smoke_test(sys.argv[1])
    sys.exit(f"The executable does not work: {problem}" if problem else None)
