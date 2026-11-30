import json
import os
import sys
import threading

import pytest

from osdagbridge_desktop import crash_reporter


@pytest.fixture
def isolated_log_dir(tmp_path, monkeypatch):
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    monkeypatch.setattr(crash_reporter, "get_log_dir", lambda: log_dir)
    monkeypatch.setattr(crash_reporter, "_active_session_file", None)
    monkeypatch.setattr(crash_reporter, "_active_fault_file", None)
    monkeypatch.setattr(crash_reporter, "_fault_file_handle", None)
    return log_dir


def test_clean_session_lifecycle(isolated_log_dir):
    assert crash_reporter.begin_session() is None
    session_file = isolated_log_dir / "session.json"
    assert session_file.is_file()
    data = json.loads(session_file.read_text(encoding="utf-8"))
    assert data["pid"] == os.getpid()

    crash_reporter.end_session()
    assert not session_file.exists()


def test_detects_previous_native_crash(isolated_log_dir):
    log_file = isolated_log_dir / "osdagbridge.log"
    log_file.write_text("line1\n[OCC] rendering shape\n", encoding="utf-8")

    stale_fault = isolated_log_dir / "native_fault_999999.log"
    stale_fault.write_text("Windows fatal exception: access violation\n", encoding="utf-8")

    session_file = isolated_log_dir / "session.json"
    session_file.write_text(
        json.dumps({
            "pid": 999999,
            "started_at": "2026-11-30T17:00:00",
            "log_file": str(log_file),
            "fault_file": str(stale_fault),
        }),
        encoding="utf-8",
    )

    report_path = crash_reporter.begin_session()
    assert report_path is not None
    assert report_path.is_file()
    text = report_path.read_text(encoding="utf-8")
    assert "Windows fatal exception: access violation" in text
    assert "[OCC] rendering shape" in text
    assert "osdagbridge-desktop" in text
    assert not stale_fault.exists()

    crash_reporter.end_session()


def test_ignores_live_other_instance(isolated_log_dir, monkeypatch):
    session_file = isolated_log_dir / "session.json"
    session_file.write_text(
        json.dumps({"pid": 12345, "started_at": "2026-11-30T17:00:00"}),
        encoding="utf-8",
    )
    monkeypatch.setattr(crash_reporter, "_is_pid_running", lambda pid: pid == 12345)

    assert crash_reporter.begin_session() is None
    crash_reporter.end_session()


def test_exception_hooks_write_report_and_trigger_dialog(isolated_log_dir, monkeypatch):
    shown = []
    monkeypatch.setattr(
        crash_reporter,
        "show_crash_dialog",
        lambda path, summary="", details="", parent=None: shown.append((path, summary, details)),
    )
    monkeypatch.setattr(crash_reporter, "_hooks_installed", False)
    orig_sys = sys.excepthook
    orig_thread = threading.excepthook
    try:
        crash_reporter.install_exception_hooks()
        try:
            raise RuntimeError("boom in test")
        except RuntimeError as exc:
            sys.excepthook(type(exc), exc, exc.__traceback__)

        assert len(shown) == 1
        report_path, summary, details = shown[0]
        assert report_path.is_file()
        assert "RuntimeError: boom in test" in summary
        assert "RuntimeError: boom in test" in details
        assert "RuntimeError: boom in test" in report_path.read_text(encoding="utf-8")
    finally:
        sys.excepthook = orig_sys
        threading.excepthook = orig_thread
        monkeypatch.setattr(crash_reporter, "_hooks_installed", False)


def test_tee_stream_exposes_encoding_and_reconfigure(tmp_path):
    import io

    orig = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    log = open(tmp_path / "tee.log", "w", encoding="utf-8")
    try:
        tee = crash_reporter._TeeStream(orig, log)
        assert tee.encoding == "cp1252"
        tee.reconfigure(encoding="utf-8", errors="replace")
        assert tee.encoding == "utf-8"
        tee.write("hello\n")
        tee.flush()
    finally:
        log.close()
        orig.close()
    assert "hello" in (tmp_path / "tee.log").read_text(encoding="utf-8")
