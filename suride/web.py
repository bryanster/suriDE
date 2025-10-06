from __future__ import annotations

import os
import subprocess
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from flask import Flask, render_template, request
from werkzeug.utils import secure_filename

ALLOWED_PCAP_EXTENSIONS = {".pcap", ".pcapng"}


def create_app() -> Flask:
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("SURIDE_SECRET_KEY", "dev")

    instance_path = Path(app.instance_path)
    instance_path.mkdir(parents=True, exist_ok=True)

    library_dir = Path(
        os.environ.get("SURIDE_PCAP_LIBRARY", instance_path / "pcap_library")
    )
    library_dir.mkdir(parents=True, exist_ok=True)
    app.config["PCAP_LIBRARY_DIR"] = library_dir

    @app.route("/", methods=["GET", "POST"])
    def index() -> str:
        errors: list[str] = []
        library_errors: list[str] = []
        library_success: list[str] = []
        results: list[dict[str, Any]] = []
        rule_text = (
            request.form.get("rule_text", "") if request.method == "POST" else ""
        )
        library_dir = Path(app.config["PCAP_LIBRARY_DIR"])
        library_entries = _list_pcap_library(library_dir)
        selected_library = (
            request.form.getlist("library_files") if request.method == "POST" else []
        )
        results_summary = {"status": "idle", "text": "Idle", "success": 0, "total": 0}

        if request.method == "POST":
            form_action = request.form.get("form_action", "run")

            if form_action == "upload_to_library":
                library_file = request.files.get("library_pcap")
                if not library_file or not library_file.filename:
                    library_errors.append(
                        "Select a capture file to add to the library."
                    )
                else:
                    saved_name = _save_to_library(library_file, library_dir)
                    if saved_name:
                        library_success.append(
                            f"Added {saved_name} to the capture library."
                        )
                    else:
                        library_errors.append(
                            "Only .pcap and .pcapng files can be stored in the library."
                        )

                library_entries = _list_pcap_library(library_dir)
            else:
                available_library = {entry["name"] for entry in library_entries}

                invalid_selection = [
                    name for name in selected_library if name not in available_library
                ]
                if invalid_selection:
                    errors.append(
                        "One or more selected captures are no longer available in the library."
                    )

                if not rule_text.strip():
                    errors.append("Enter a Suricata rule.")

                pcap_file = request.files.get("pcap_file")
                has_upload = bool(pcap_file and pcap_file.filename)
                has_library_selection = any(
                    name in available_library for name in selected_library
                )

                if not has_upload and not has_library_selection:
                    errors.append(
                        "Upload a capture or choose at least one library capture to run."
                    )

                if not errors:
                    run_results: list[dict[str, Any]] = []

                    if pcap_file and pcap_file.filename:
                        upload_name = (
                            secure_filename(pcap_file.filename) or "capture.pcap"
                        )
                        with TemporaryDirectory(prefix="suride-upload-") as upload_tmp:
                            upload_tmp_path = Path(upload_tmp)
                            upload_path = upload_tmp_path / upload_name
                            pcap_file.save(upload_path)
                            run_results.append(
                                _execute_suricata(
                                    rule_text,
                                    upload_path,
                                    upload_name,
                                    source="uploaded",
                                )
                            )

                    for name in selected_library:
                        if name in available_library:
                            run_results.append(
                                _execute_suricata(
                                    rule_text,
                                    library_dir / name,
                                    name,
                                    source="library",
                                )
                            )

                    results = run_results
                    results_summary = _summarize_runs(run_results)

        return render_template(
            "index.html",
            errors=errors,
            results=results,
            rule_text=rule_text,
            library_entries=library_entries,
            library_errors=library_errors,
            library_success=library_success,
            selected_library=selected_library,
            results_summary=results_summary,
        )

    return app


def _read_optional_text(path: Path) -> str:
    """Return the file contents if the file exists, else an empty string."""
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""
    except UnicodeDecodeError:
        return "<binary data>"


def _save_to_library(file_storage: Any, library_dir: Path) -> str | None:
    """Store an uploaded capture in the library and return the saved name."""

    original_name = secure_filename(file_storage.filename or "")
    if not original_name:
        original_name = "capture.pcap"

    if Path(original_name).suffix.lower() not in ALLOWED_PCAP_EXTENSIONS:
        return None

    target_name = original_name
    base = Path(original_name).stem
    suffix = Path(original_name).suffix
    counter = 1

    while (library_dir / target_name).exists():
        target_name = f"{base}_{counter}{suffix}"
        counter += 1

    file_storage.save(library_dir / target_name)
    return target_name


def _list_pcap_library(library_dir: Path) -> list[dict[str, Any]]:
    """Return metadata for captures stored in the library."""

    entries: list[dict[str, Any]] = []
    for path in library_dir.iterdir():
        if not path.is_file():
            continue
        if path.suffix.lower() not in ALLOWED_PCAP_EXTENSIONS:
            continue

        try:
            stat = path.stat()
        except OSError:
            continue

        entries.append(
            {
                "name": path.name,
                "size": _format_bytes(stat.st_size),
                "modified": stat.st_mtime,
                "modified_display": _format_timestamp(stat.st_mtime),
            }
        )

    entries.sort(key=lambda item: item["modified"], reverse=True)
    return entries


def _format_bytes(value: int) -> str:
    """Return a human-friendly file size string."""

    if value < 1024:
        return f"{value} B"
    units = ["KB", "MB", "GB", "TB"]
    size = float(value)
    for unit in units:
        size /= 1024.0
        if size < 1024.0:
            return f"{size:.1f} {unit}"
    return f"{size:.1f} PB"


def _format_timestamp(timestamp: float) -> str:
    """Format a timestamp for display."""

    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


def _summarize_runs(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a user-facing summary for a collection of Suricata runs."""

    if not runs:
        return {"status": "idle", "text": "Idle", "success": 0, "total": 0}

    total = len(runs)
    success = sum(1 for run in runs if run.get("status") == "success")

    if success == total:
        status = "success"
        text = "All runs completed successfully"
    elif success == 0:
        status = "error"
        text = "All runs exited with issues"
    else:
        status = "error"
        text = f"{success} of {total} runs succeeded"

    return {"status": status, "text": text, "success": success, "total": total}


def _execute_suricata(
    rule_text: str, pcap_path: Path, display_name: str, *, source: str
) -> dict[str, Any]:
    """Execute Suricata for a single capture and return structured output."""

    with TemporaryDirectory(prefix="suride-run-") as tmpdir:
        tmpdir_path = Path(tmpdir)

        rule_path = tmpdir_path / "inline.rules"
        rule_path.write_text(rule_text, encoding="utf-8")

        output_dir = tmpdir_path / "suricata-output"
        output_dir.mkdir(parents=True, exist_ok=True)

        try:
            process = subprocess.run(
                [
                    "suricata",
                    "-S",
                    str(rule_path),
                    "-r",
                    str(pcap_path),
                    "-l",
                    str(output_dir),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
        except FileNotFoundError:
            return {
                "pcap_filename": display_name,
                "status": "error",
                "status_text": "Suricata executable not found",
                "returncode": None,
                "stdout": "",
                "stderr": "",
                "logs": [],
                "has_output": False,
                "source": source,
            }

        stdout = process.stdout.strip()
        stderr = process.stderr.strip()
        fast_log = _read_optional_text(output_dir / "fast.log")
        eve_json = _read_optional_text(output_dir / "eve.json")

        log_streams: list[tuple[str, str, str]] = [
            ("stdout", "STDOUT", stdout),
            ("stderr", "STDERR", stderr),
            ("fast", "fast.log", fast_log),
            ("eve", "eve.json", eve_json),
        ]

        filtered_logs = [
            (identifier, label, content)
            for identifier, label, content in log_streams
            if content
        ]

        return {
            "returncode": process.returncode,
            "stdout": stdout,
            "stderr": stderr,
            "fast_log": fast_log,
            "eve_json": eve_json,
            "logs": filtered_logs,
            "has_output": any(content for _, _, content in log_streams),
            "status": "success" if process.returncode == 0 else "error",
            "status_text": (
                "Completed without errors"
                if process.returncode == 0
                else "Exited with issues"
            ),
            "pcap_filename": display_name,
            "source": source,
        }
