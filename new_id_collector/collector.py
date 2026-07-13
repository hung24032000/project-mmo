from dataclasses import dataclass
from pathlib import Path

from new_id_collector.parser import parse_discovery_line


@dataclass
class CollectorStats:
    total_lines: int = 0
    parsed_success: int = 0
    inserted_new: int = 0
    already_exists: int = 0
    errors: int = 0


def is_url(text):
    value = (text or "").strip().lower()
    return value.startswith(("http://", "https://", "www."))


class NewIdCollector:
    def __init__(
        self,
        input_file,
        writer,
        worker_id,
        device_id,
        source="manual_file",
        logger=None,
        default_country_code=None,
        default_country_name=None,
    ):
        self.input_file = Path(input_file)
        self.writer = writer
        self.worker_id = worker_id
        self.device_id = device_id
        self.source = source
        self.logger = logger
        self.default_country_code = default_country_code
        self.default_country_name = default_country_name

    def log(self, message):
        print(message)
        if self.logger:
            self.logger.info(message)

    def iter_lines(self):
        if not self.input_file.exists():
            self.input_file.parent.mkdir(parents=True, exist_ok=True)
            self.input_file.write_text("", encoding="utf-8")
            return []

        return self.input_file.read_text(encoding="utf-8").splitlines()

    def run(self):
        stats = CollectorStats()
        for line in self.iter_lines():
            raw_text = line.strip()
            if not raw_text:
                continue

            stats.total_lines += 1
            parsed = parse_discovery_line(raw_text)
            username = parsed["username"]
            if not username:
                stats.errors += 1
                self.log(f"[skip] Cannot parse username: {raw_text}")
                continue

            stats.parsed_success += 1
            try:
                source_text = parsed["source_text"]
                country_code = parsed["country_code"] or self.default_country_code
                country_name = parsed["country_name"] or self.default_country_name
                inserted = self.writer.add_discovered_account(
                    username=username,
                    source=self.source,
                    source_url=source_text if is_url(source_text) else None,
                    device_id=self.device_id,
                    worker_id=self.worker_id,
                    raw_text=raw_text,
                    country_code=country_code,
                    country_name=country_name,
                )
            except Exception as exc:
                stats.errors += 1
                self.log(f"[error] @{username}: {exc}")
                continue

            if inserted == 1:
                stats.inserted_new += 1
                self.log(f"[new] @{username} country={country_code or '-'}")
            elif inserted == 0:
                stats.already_exists += 1
                self.log(f"[exists] @{username} country={country_code or '-'}")
            else:
                stats.errors += 1
                self.log(f"[invalid] @{username}")

        return stats
