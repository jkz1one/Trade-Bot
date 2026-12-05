"""Bounded failure metadata without messages, source text, locals or credentials."""

from pathlib import Path
import sqlite3

APP_ROOT = Path(__file__).resolve().parents[1]
ERROR_TYPES = (
    {
        ("builtins", name)
        for name in (
            "ValueError",
            "TypeError",
            "KeyError",
            "RuntimeError",
            "TimeoutError",
            "OSError",
            "PermissionError",
            "FileNotFoundError",
            "MemoryError",
            "AssertionError",
        )
    }
    | {
        ("app.execution.process", name)
        for name in ("FixtureProcessTimeout", "FixtureProcessFailed", "FixtureProcessProtocolError")
    }
    | {
        ("sqlite3", name)
        for name in ("OperationalError", "DatabaseError", "IntegrityError", "ProgrammingError")
    }
    | {
        ("asyncio.exceptions", "CancelledError"),
        ("app.execution.engine", "ExecutionBlocked"),
    }
)


def failure_details(exc):
    kind = type(exc)
    result = {
        "error_class": kind.__name__
        if (kind.__module__, kind.__name__) in ERROR_TYPES
        else "OTHER_ERROR",
        "frames": [],
    }
    # Fixed SQLite constants distinguish interruption, capacity and I/O without
    # exposing exception messages, query text, paths or arbitrary attributes.
    if kind.__module__ == 'sqlite3' and (kind.__module__, kind.__name__) in ERROR_TYPES:
        code, name = getattr(exc, 'sqlite_errorcode', None), getattr(exc, 'sqlite_errorname', None)
        if (type(code) is int and 0 < code <= 65535 and isinstance(name, str)
                and name.startswith('SQLITE_') and len(name) <= 80 and getattr(sqlite3, name, None) == code):
            result.update(sqlite_errorcode=code, sqlite_errorname=name)
    if (kind.__module__, kind.__name__) == ("app.execution.process", "FixtureProcessTimeout"):
        from app.options.process_trace import OptionProcessDiagnostics

        diagnostic = getattr(exc, "option_process_diagnostics", None)
        if type(diagnostic) is OptionProcessDiagnostics:
            public = diagnostic.public()
            if public is not None:
                result["option_process"] = public
    trace = exc.__traceback__
    while trace is not None:
        code = trace.tb_frame.f_code
        try:
            relative = Path(code.co_filename).relative_to(APP_ROOT)
        except ValueError:
            pass
        else:
            # Only installed application locations; never messages or user paths.
            if ".." not in relative.parts:
                result["frames"].append({"file": "app/" + str(relative), "line": trace.tb_lineno})
                result["frames"] = result["frames"][-8:]
        trace = trace.tb_next
    return result
