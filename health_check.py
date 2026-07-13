import os
import sys
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen


PROJECT_ROOT = Path(__file__).resolve().parent


def load_env(path):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def check(label, fn):
    try:
        detail = fn()
        print(f"[OK] {label}: {detail}")
        return True
    except Exception as exc:
        print(f"[FAIL] {label}: {exc}")
        return False


def check_python():
    version = sys.version_info
    if version.major != 3 or version.minor < 12:
        raise RuntimeError(f"Python {version.major}.{version.minor} detected, Python 3.12+ recommended")
    return sys.version.split()[0]


def check_env():
    env_path = PROJECT_ROOT / ".env"
    if not env_path.exists():
        raise RuntimeError(".env is missing")
    required = ["DB_ENGINE", "DB_HOST", "DB_PORT", "DB_NAME", "DB_USER"]
    missing = [key for key in required if not os.getenv(key)]
    if missing:
        raise RuntimeError("missing env values: " + ", ".join(missing))
    return f"DB={os.getenv('DB_ENGINE')}://{os.getenv('DB_HOST')}:{os.getenv('DB_PORT')}/{os.getenv('DB_NAME')}"


def check_database():
    from server.database import engine

    with engine.connect() as conn:
        conn.exec_driver_sql("SELECT 1")
    return "connection ok"


def check_migration():
    from server.startup import init_database

    init_database()
    return "schema ok"


def check_input_file():
    input_file = PROJECT_ROOT / os.getenv("NEW_COLLECTOR_INPUT_FILE", "data/new_links.txt")
    if not input_file.exists():
        raise RuntimeError(f"missing {input_file}")
    return str(input_file)


def check_server_endpoint():
    url = os.getenv("SERVER_URL", "http://127.0.0.1:5050").rstrip("/") + "/health"
    try:
        with urlopen(url, timeout=3) as response:
            body = response.read(200).decode("utf-8", errors="replace")
        return f"{url} {body}"
    except URLError as exc:
        raise RuntimeError(f"server not reachable at {url}: {exc}")


def main():
    load_env(PROJECT_ROOT / ".env")

    checks = [
        ("Python", check_python),
        (".env", check_env),
        ("PostgreSQL", check_database),
        ("Database migration", check_migration),
        ("New collector input", check_input_file),
        ("Server /health", check_server_endpoint),
    ]

    ok = True
    for label, fn in checks:
        ok = check(label, fn) and ok

    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
