"""Crash detection, logging, and reporting for OsdagBridge Desktop.

Handles three failure modes that previously caused silent exits under
``pythonw.exe`` / installed builds:

1. Native crashes (C++ access violations / SIGSEGV / SIGABRT in OpenCASCADE,
   Qt/OpenGL, or OpenSeesPy) via a per-PID ``faulthandler`` dump file paired
   with an active-session sentinel checked on the next launch.
2. Uncaught Python exceptions on the main thread (``sys.excepthook``), worker
   threads (``threading.excepthook``), and Qt fatal/critical log messages.
3. Startup failures before the main window appears.

Import-safe for ``multiprocessing`` ``spawn`` workers (e.g. ``setu``):
session sentinels and exception dialogs are only activated inside ``main()``
of the main GUI process.
"""

from __future__ import annotations

import atexit
from collections import deque
from datetime import datetime, timezone
import faulthandler
from importlib.metadata import PackageNotFoundError, version as pkg_version
import json
import multiprocessing
import os
from pathlib import Path
import platform
import sys
import tempfile
import threading
import traceback
from typing import Optional
from urllib.parse import quote

GITHUB_ISSUES_URL = "https://github.com/osdagbridge/OsdagBridge-Desktop/issues/new"
_MAX_LOG_BYTES = 5 * 1024 * 1024  # 5 MiB rotation cap
_LOG_TAIL_LINES = 80

_fault_file_handle = None
_active_session_file: Optional[Path] = None
_active_fault_file: Optional[Path] = None
_hooks_installed = False
_showing_dialog = False
_qt_bridge = None
_prev_excepthook = sys.excepthook
_prev_threading_excepthook = getattr(threading, "excepthook", None)
_prev_qt_handler = None


def get_log_dir() -> Path:
    """Return a writable per-user directory for OsdagBridge logs and crash dumps."""
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        candidate = Path(base) / "OsdagBridge" / "logs"
    else:
        base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "share")
        candidate = Path(base) / "OsdagBridge" / "logs"

    try:
        candidate.mkdir(parents=True, exist_ok=True)
        return candidate
    except OSError:
        fallback = Path(tempfile.gettempdir()) / "OsdagBridge" / "logs"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def _is_main_process() -> bool:
    return multiprocessing.current_process().name == "MainProcess"


class _TeeStream:
    """Mirror writes to the original stream (if any) and the log file."""

    def __init__(self, original, log_stream) -> None:
        self._original = original
        self._log_stream = log_stream
        self._lock = threading.Lock()

    def write(self, data: str) -> int:
        if not data:
            return 0
        with self._lock:
            if self._original is not None:
                try:
                    self._original.write(data)
                except Exception:
                    pass
            try:
                self._log_stream.write(data)
                if "\n" in data:
                    self._log_stream.flush()
            except Exception:
                pass
        return len(data)

    def flush(self) -> None:
        with self._lock:
            if self._original is not None:
                try:
                    self._original.flush()
                except Exception:
                    pass
            try:
                self._log_stream.flush()
            except Exception:
                pass

    @property
    def encoding(self) -> str:
        return getattr(self._original, "encoding", None) or getattr(self._log_stream, "encoding", "utf-8")

    @property
    def errors(self) -> str:
        return getattr(self._original, "errors", None) or getattr(self._log_stream, "errors", "replace")

    def writelines(self, lines) -> None:
        for line in lines:
            self.write(line)

    def reconfigure(self, *args, **kwargs) -> None:
        if self._original is not None and hasattr(self._original, "reconfigure"):
            try:
                self._original.reconfigure(*args, **kwargs)
            except Exception:
                pass

    def isatty(self) -> bool:
        return bool(self._original is not None and getattr(self._original, "isatty", lambda: False)())

    def fileno(self) -> int:
        if self._original is not None and hasattr(self._original, "fileno"):
            try:
                return self._original.fileno()
            except Exception:
                pass
        return self._log_stream.fileno()

    def __getattr__(self, name: str):
        target = self._original if self._original is not None else self._log_stream
        return getattr(target, name)


def _rotate_if_oversized(log_path: Path) -> None:
    try:
        if log_path.is_file() and log_path.stat().st_size > _MAX_LOG_BYTES:
            backup = log_path.with_suffix(".log.1")
            if backup.exists():
                backup.unlink()
            log_path.rename(backup)
    except OSError:
        pass


def init_crash_logging() -> Path:
    """Configure persistent log redirection and native ``faulthandler``.

    Must run early in ``__main__``. Safe to import from spawned worker processes.
    """
    global _fault_file_handle, _active_fault_file

    log_dir = get_log_dir()
    log_path = log_dir / "osdagbridge.log"
    is_main = _is_main_process()

    if is_main:
        _rotate_if_oversized(log_path)

    try:
        log_stream = open(log_path, "a", buffering=1, encoding="utf-8", errors="replace")
    except OSError:
        log_stream = open(os.devnull, "w", encoding="utf-8")

    if is_main:
        try:
            log_stream.write(
                f"\n=== OsdagBridge session started {datetime.now().isoformat(timespec='seconds')} (PID {os.getpid()}) ===\n"
            )
            log_stream.flush()
        except Exception:
            pass

    if sys.stdout is None:
        sys.stdout = log_stream
    elif is_main and not isinstance(sys.stdout, _TeeStream):
        sys.stdout = _TeeStream(sys.stdout, log_stream)

    if sys.stderr is None:
        sys.stderr = log_stream
    elif is_main and not isinstance(sys.stderr, _TeeStream):
        sys.stderr = _TeeStream(sys.stderr, log_stream)

    if is_main:
        fault_path = log_dir / f"native_fault_{os.getpid()}.log"
        try:
            _fault_file_handle = open(fault_path, "a", buffering=1, encoding="utf-8", errors="replace")
            _active_fault_file = fault_path
            faulthandler.enable(file=_fault_file_handle, all_threads=True)
        except Exception:
            try:
                faulthandler.enable(all_threads=True)
            except Exception:
                pass

    return log_path


def _is_pid_running(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes

            process_query_limited_info = 0x1000
            still_active = 259
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenProcess(process_query_limited_info, False, int(pid))
            if not handle:
                return False
            try:
                exit_code = ctypes.c_ulong()
                if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                    return False
                return exit_code.value == still_active
            finally:
                kernel32.CloseHandle(handle)
        except Exception:
            return False
    else:
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except OSError:
            return False


def _pkg_ver(name: str) -> str:
    try:
        return pkg_version(name)
    except PackageNotFoundError:
        return "not installed"
    except Exception:
        return "unknown"


def collect_system_info() -> dict[str, str]:
    """Collect lightweight version and platform diagnostics without heavy imports."""
    return {
        "Timestamp (UTC)": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "OS": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "Python": platform.python_version(),
        "osdagbridge-desktop": _pkg_ver("osdagbridge-desktop"),
        "osdagbridge-core": _pkg_ver("osdagbridge-core"),
        "setu": _pkg_ver("setu"),
        "osdag / osdag-core": f"{_pkg_ver('osdag')} / {_pkg_ver('osdag-core')}",
        "PySide6": _pkg_ver("PySide6"),
        "openseespy": _pkg_ver("openseespy"),
    }


def _read_log_tail(log_path: Path, max_lines: int = _LOG_TAIL_LINES) -> str:
    if not log_path.is_file():
        return "(log file not found)"
    try:
        with open(log_path, "r", encoding="utf-8", errors="replace") as f:
            lines = deque(f, maxlen=max_lines)
        return "".join(lines).strip() or "(log file is empty)"
    except OSError as exc:
        return f"(could not read log file: {exc})"


def write_crash_report(
    kind: str,
    summary: str,
    details: str,
    log_path: Optional[Path] = None,
) -> Path:
    """Write a structured crash report file and return its path."""
    log_dir = get_log_dir()
    crashes_dir = log_dir / "crashes"
    crashes_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    report_path = crashes_dir / f"crash_{stamp}.txt"

    sys_info = collect_system_info()
    info_block = "\n".join(f"  {k}: {v}" for k, v in sys_info.items())
    tail = _read_log_tail(log_path or (log_dir / "osdagbridge.log"))

    body = (
        f"OsdagBridge Crash Report\n"
        f"========================\n"
        f"Type: {kind}\n"
        f"Summary: {summary}\n\n"
        f"Environment\n"
        f"-----------\n"
        f"{info_block}\n\n"
        f"Details / Traceback\n"
        f"-------------------\n"
        f"{details.strip() or '(no traceback captured)'}\n\n"
        f"Recent Log Output (last {_LOG_TAIL_LINES} lines)\n"
        f"------------------------------------------\n"
        f"{tail}\n"
    )
    report_path.write_text(body, encoding="utf-8", errors="replace")
    return report_path


def begin_session() -> Optional[Path]:
    """Check if the previous GUI session ended unexpectedly, then mark this session active.

    Returns the path to the generated crash report if an unclean previous exit
    was detected, otherwise ``None``.
    """
    global _active_session_file

    log_dir = get_log_dir()
    session_file = log_dir / "session.json"
    _active_session_file = session_file
    previous_report: Optional[Path] = None

    if session_file.is_file():
        try:
            prev = json.loads(session_file.read_text(encoding="utf-8"))
        except Exception:
            prev = {}

        prev_pid = int(prev.get("pid") or 0)
        if prev_pid != os.getpid() and not _is_pid_running(prev_pid):
            prev_fault_path = Path(prev["fault_file"]) if prev.get("fault_file") else None
            fault_text = ""
            if prev_fault_path and prev_fault_path.is_file():
                try:
                    fault_text = prev_fault_path.read_text(encoding="utf-8", errors="replace").strip()
                except OSError:
                    fault_text = ""

            started_at = prev.get("started_at", "unknown time")
            if fault_text:
                summary = f"Native crash detected in previous session (started {started_at}, PID {prev_pid})"
                details = fault_text
            else:
                summary = f"OsdagBridge closed unexpectedly during previous session (started {started_at}, PID {prev_pid})"
                details = (
                    "The application terminated without completing shutdown (for example due to a "
                    "native C++/OpenGL/OpenCASCADE crash or forced termination). Check the recent "
                    "log lines below for the last action before exit."
                )

            prev_log = Path(prev["log_file"]) if prev.get("log_file") else (log_dir / "osdagbridge.log")
            previous_report = write_crash_report("Unclean Shutdown / Native Crash", summary, details, prev_log)

            if prev_fault_path and prev_fault_path.is_file():
                try:
                    prev_fault_path.unlink()
                except OSError:
                    pass

    # Clean up any leftover empty fault files from earlier runs
    for old_fault in log_dir.glob("native_fault_*.log"):
        if old_fault != _active_fault_file:
            try:
                if old_fault.stat().st_size == 0:
                    old_fault.unlink()
            except OSError:
                pass

    session_data = {
        "pid": os.getpid(),
        "started_at": datetime.now().isoformat(timespec="seconds"),
        "log_file": str(log_dir / "osdagbridge.log"),
        "fault_file": str(_active_fault_file) if _active_fault_file else "",
    }
    try:
        session_file.write_text(json.dumps(session_data, indent=2), encoding="utf-8")
    except OSError:
        pass

    atexit.register(end_session)
    return previous_report


def end_session() -> None:
    """Remove the active-session marker on clean shutdown."""
    global _fault_file_handle
    try:
        if _active_session_file and _active_session_file.is_file():
            data = json.loads(_active_session_file.read_text(encoding="utf-8"))
            if int(data.get("pid") or 0) == os.getpid():
                _active_session_file.unlink()
    except Exception:
        pass

    if _fault_file_handle is not None:
        try:
            faulthandler.disable()
        except Exception:
            pass
        try:
            _fault_file_handle.close()
        except Exception:
            pass
        _fault_file_handle = None

    if _active_fault_file and _active_fault_file.is_file():
        try:
            if _active_fault_file.stat().st_size == 0:
                _active_fault_file.unlink()
        except OSError:
            pass


def _build_github_issue_url(summary: str, report_text: str) -> str:
    title = f"[Crash Report] {summary}"[:180]
    snippet = report_text[:1500]
    body = (
        "### What were you doing when the crash happened?\n"
        "<!-- Describe the steps (e.g. opening a project, running analysis, 3D view) -->\n\n"
        "### Crash Report\n"
        f"```text\n{snippet}\n```\n"
    )
    return f"{GITHUB_ISSUES_URL}?title={quote(title)}&body={quote(body)}"


def show_crash_dialog(
    report_path: Path,
    summary: str = "",
    details: str = "",
    parent=None,
) -> None:
    """Show a self-contained crash report dialog with copy/save/open/report actions."""
    global _showing_dialog
    if _showing_dialog:
        return
    _showing_dialog = True
    try:
        from PySide6.QtCore import Qt, QTimer, QUrl
        from PySide6.QtGui import QDesktopServices, QFont, QIcon
        from PySide6.QtWidgets import (
            QApplication,
            QDialog,
            QFileDialog,
            QHBoxLayout,
            QLabel,
            QPlainTextEdit,
            QPushButton,
            QVBoxLayout,
        )

        app = QApplication.instance()
        created_app = False
        if app is None:
            app = QApplication(sys.argv[:1])
            created_app = True

        try:
            report_text = report_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            report_text = details or summary

        dlg = QDialog(parent)
        dlg.setWindowTitle("OsdagBridge Crash Report")
        dlg.setMinimumSize(680, 460)
        dlg.setWindowModality(Qt.WindowModality.ApplicationModal)

        try:
            from importlib.resources import files

            ico = files("osdagbridge_desktop.resources").joinpath("osdagbridge.ico")
            if ico.is_file():
                dlg.setWindowIcon(QIcon(str(ico)))
        except Exception:
            pass

        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        headline = QLabel(summary or "OsdagBridge encountered an unexpected error.", dlg)
        headline.setWordWrap(True)
        hfont = QFont()
        hfont.setBold(True)
        hfont.setPointSize(10)
        headline.setFont(hfont)
        layout.addWidget(headline)

        sub = QLabel(
            f"A crash report has been saved to:\n{report_path}\n\n"
            "You can copy this report or open a GitHub issue to help us fix it.",
            dlg,
        )
        sub.setWordWrap(True)
        sub.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(sub)

        viewer = QPlainTextEdit(dlg)
        viewer.setReadOnly(True)
        mono = QFont("Consolas" if os.name == "nt" else "Monospace", 9)
        mono.setStyleHint(QFont.StyleHint.Monospace)
        viewer.setFont(mono)
        viewer.setPlainText(report_text)
        layout.addWidget(viewer, 1)

        btn_row = QHBoxLayout()
        btn_copy = QPushButton("Copy Report", dlg)
        btn_save = QPushButton("Save As...", dlg)
        btn_logs = QPushButton("Open Logs Folder", dlg)
        btn_issue = QPushButton("Report on GitHub", dlg)
        btn_close = QPushButton("Close", dlg)
        btn_close.setDefault(True)

        def on_copy():
            cb = QApplication.clipboard()
            if cb is not None:
                cb.setText(report_text)
                btn_copy.setText("Copied!")
                QTimer.singleShot(2000, lambda: btn_copy.setText("Copy Report"))

        def on_save():
            dest, _ = QFileDialog.getSaveFileName(
                dlg,
                "Save Crash Report",
                str(Path.home() / report_path.name),
                "Text Files (*.txt);;All Files (*)",
            )
            if dest:
                try:
                    Path(dest).write_text(report_text, encoding="utf-8")
                except OSError:
                    pass

        def on_open_logs():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(get_log_dir())))

        def on_report_issue():
            url = _build_github_issue_url(summary or "Unexpected crash", report_text)
            QDesktopServices.openUrl(QUrl(url))

        btn_copy.clicked.connect(on_copy)
        btn_save.clicked.connect(on_save)
        btn_logs.clicked.connect(on_open_logs)
        btn_issue.clicked.connect(on_report_issue)
        btn_close.clicked.connect(dlg.accept)

        btn_row.addWidget(btn_copy)
        btn_row.addWidget(btn_save)
        btn_row.addWidget(btn_logs)
        btn_row.addWidget(btn_issue)
        btn_row.addStretch()
        btn_row.addWidget(btn_close)
        layout.addLayout(btn_row)

        dlg.exec()
        if created_app:
            app.quit()
    except Exception:
        traceback.print_exc()
    finally:
        _showing_dialog = False


def _handle_python_exception(kind: str, exc_type, exc_value, exc_tb) -> None:
    tb_text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    summary = f"{exc_type.__name__}: {exc_value}"
    print(f"\n[CRASH] {kind}: {summary}\n{tb_text}", file=sys.stderr, flush=True)

    report_path = write_crash_report(kind, summary, tb_text)

    try:
        from PySide6.QtCore import QThread
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
        if app is not None and _qt_bridge is not None and QThread.currentThread() is not app.thread():
            _qt_bridge.crash_occurred.emit(str(report_path), summary, tb_text)
            return
    except Exception:
        pass

    show_crash_dialog(report_path, summary, tb_text)


def install_qt_crash_bridge(app) -> None:
    """Bind a main-thread Qt signal bridge and Qt critical/fatal log handler."""
    global _qt_bridge, _prev_qt_handler
    from PySide6.QtCore import QObject, QtMsgType, Signal, qInstallMessageHandler

    class _CrashSignalBridge(QObject):
        crash_occurred = Signal(str, str, str)

    if _qt_bridge is None:
        bridge = _CrashSignalBridge(app)
        bridge.crash_occurred.connect(
            lambda path_str, summary, details: show_crash_dialog(Path(path_str), summary, details)
        )
        _qt_bridge = bridge

    def _qt_message_handler(mode, context, message):
        level = {
            QtMsgType.QtFatalMsg: "QT FATAL",
            QtMsgType.QtCriticalMsg: "QT CRITICAL",
            QtMsgType.QtWarningMsg: "QT WARNING",
        }.get(mode)
        if level:
            try:
                print(f"[{level}] {message}", file=sys.stderr, flush=True)
            except Exception:
                pass
        if mode == QtMsgType.QtFatalMsg:
            try:
                write_crash_report("Qt Fatal Error", message, f"{context.file}:{context.line} {message}")
            except Exception:
                pass

    if _prev_qt_handler is None:
        _prev_qt_handler = qInstallMessageHandler(_qt_message_handler)


def install_exception_hooks() -> None:
    """Install global Python main-thread and worker-thread uncaught exception hooks."""
    global _hooks_installed
    if _hooks_installed:
        return
    _hooks_installed = True

    def _sys_hook(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            _prev_excepthook(exc_type, exc_value, exc_tb)
            return
        _handle_python_exception("Unhandled Exception", exc_type, exc_value, exc_tb)

    def _thread_hook(args):
        if issubclass(args.exc_type, (KeyboardInterrupt, SystemExit)):
            if _prev_threading_excepthook is not None:
                _prev_threading_excepthook(args)
            return
        tname = getattr(args.thread, "name", "unknown")
        _handle_python_exception(
            f"Unhandled Thread Exception ({tname})",
            args.exc_type,
            args.exc_value,
            args.exc_traceback,
        )

    sys.excepthook = _sys_hook
    if hasattr(threading, "excepthook"):
        threading.excepthook = _thread_hook
