from __future__ import annotations

import os

from suride import create_app


def main() -> None:
    app = create_app()
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    host = os.environ.get("FLASK_RUN_HOST", "127.0.0.1")
    port = int(os.environ.get("FLASK_RUN_PORT", "5000"))
    app.run(host=host, port=port, debug=debug)


if __name__ == "__main__":
    main()
