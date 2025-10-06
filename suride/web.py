from __future__ import annotations

import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from flask import Flask, render_template, request
from werkzeug.utils import secure_filename


def create_app() -> Flask:
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("SURIDE_SECRET_KEY", "dev")

    @app.route("/", methods=["GET", "POST"])
    def index() -> str:
        errors: list[str] = []
        results: dict[str, Any] | None = None
        rule_text = (
            request.form.get("rule_text", "") if request.method == "POST" else ""
        )

        if request.method == "POST":
            pcap_file = request.files.get("pcap_file")
            if not pcap_file or pcap_file.filename == "":
                errors.append("Select a pcap file to upload.")

            if not rule_text.strip():
                errors.append("Enter a Suricata rule.")

            if not errors:
                with TemporaryDirectory(prefix="suride-") as tmpdir:
                    tmpdir_path = Path(tmpdir)
                    pcap_filename = (
                        secure_filename(pcap_file.filename) or "capture.pcap"
                    )
                    pcap_path = tmpdir_path / pcap_filename
                    pcap_file.save(pcap_path)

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
                        errors.append(
                            "Suricata executable not found. Install Suricata and make sure it is available on PATH."
                        )
                    else:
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

                        results = {
                            "returncode": process.returncode,
                            "stdout": stdout,
                            "stderr": stderr,
                            "fast_log": fast_log,
                            "eve_json": eve_json,
                            "logs": filtered_logs,
                            "has_output": any(content for _, _, content in log_streams),
                            "status": "success" if process.returncode == 0 else "error",
                            "status_text": "Completed without errors"
                            if process.returncode == 0
                            else "Exited with issues",
                            "pcap_filename": pcap_filename,
                        }

        return render_template(
            "index.html",
            errors=errors,
            results=results,
            rule_text=rule_text,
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
