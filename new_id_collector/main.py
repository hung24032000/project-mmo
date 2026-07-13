import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from new_id_collector.collector import NewIdCollector
from new_id_collector.db_writer import DiscoveryWriter
from server.new_collector_settings import load_new_collector_settings


def setup_logger(log_file):
    log_path = Path(log_file)
    if not log_path.is_absolute():
        log_path = PROJECT_ROOT / log_path
    log_path.parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger("new_id_collector")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    handler = logging.FileHandler(log_path, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    return logger, log_path


def main():
    input_file = os.getenv("NEW_COLLECTOR_INPUT_FILE", "data/new_links.txt")
    worker_id = os.getenv("NEW_COLLECTOR_WORKER_ID", "new_collector_01")
    device_id = os.getenv("NEW_COLLECTOR_DEVICE_ID", "manual_pc")
    log_file = os.getenv("NEW_COLLECTOR_LOG_FILE", "data/new_collector.log")
    logger, log_path = setup_logger(log_file)
    collector_settings = load_new_collector_settings()

    collector = NewIdCollector(
        input_file=PROJECT_ROOT / input_file,
        writer=DiscoveryWriter(),
        worker_id=worker_id,
        device_id=device_id,
        logger=logger,
        default_country_code=collector_settings.get("default_country_code") or None,
        default_country_name=collector_settings.get("default_country_name") or None,
    )
    logger.info(
        "collector started input_file=%s worker_id=%s device_id=%s default_country=%s/%s",
        collector.input_file,
        worker_id,
        device_id,
        collector.default_country_code,
        collector.default_country_name,
    )
    stats = collector.run()

    summary_lines = [
        "",
        "New ID collector summary",
        f"Input file: {collector.input_file}",
        f"Log file: {log_path}",
        f"Default country: {' '.join([x for x in [collector.default_country_code, collector.default_country_name] if x]) or '-'}",
        f"Total lines read: {stats.total_lines}",
        f"Parsed usernames: {stats.parsed_success}",
        f"Inserted new accounts: {stats.inserted_new}",
        f"Already existed: {stats.already_exists}",
        f"Error lines: {stats.errors}",
    ]
    for line in summary_lines:
        print(line)
        logger.info(line)


if __name__ == "__main__":
    main()
