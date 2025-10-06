# suride

⚠️ Vibecode warning ⚠️

A minimal Flask web application that lets you upload a PCAP capture and execute a custom Suricata rule against it. The Suricata output and generated logs are displayed in the browser for quick inspection.

## Prerequisites

- Python 3.11+
- Suricata installed and available on your `PATH`

## Installation with `uv`

```bash
uv venv
source .venv/bin/activate
uv pip install -e .
```

## Running the app

```bash
python main.py
```

Set `FLASK_DEBUG=1` to enable the development reloader, and use `FLASK_RUN_HOST` / `FLASK_RUN_PORT` to change the bind address or port.

## Docker

Build the production image and start the container (publishing port 5000 by default). The image installs Suricata, runs the app with Gunicorn, and stores uploaded captures under `/data/library` (mounted as a volume for persistence):

```bash
docker build -t suride .
docker run --rm -p 5000:5000 -v "$(pwd)/pcap-library:/data/library" suride
```
