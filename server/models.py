from sqlalchemy import Column, Date, Integer, String, Float, DateTime, Text
from server.database import Base
from server.time_utils import utc_now


class Account(Base):
    __tablename__ = "accounts"

    id = Column(Integer, primary_key=True)
    username = Column(String, unique=True, index=True)
    group = Column(String, default="C")
    group_name = Column(String, default="C")
    priority_score = Column(Float, default=0)
    last_scan_at = Column(DateTime, nullable=True)
    next_scan_at = Column(DateTime, default=utc_now)
    last_result = Column(String, default="")
    status = Column(String, default="active")
    source = Column(String, nullable=True)
    source_url = Column(Text, nullable=True)
    country_code = Column(String, nullable=True)
    country_name = Column(String, nullable=True)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now)
    last_live_at = Column(DateTime, nullable=True)
    last_chest_at = Column(DateTime, nullable=True)
    total_scan_count = Column(Integer, default=0)
    chest_count = Column(Integer, default=0)
    good_chest_count = Column(Integer, default=0)
    no_live_count = Column(Integer, default=0)
    error_count = Column(Integer, default=0)
    hot_until = Column(DateTime, nullable=True)


class Job(Base):
    __tablename__ = "jobs"

    id = Column(Integer, primary_key=True)
    account_id = Column(Integer, nullable=True)
    username = Column(String, index=True)
    status = Column(String, default="PENDING")
    worker_id = Column(String, nullable=True)
    locked_until = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utc_now)
    assigned_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)


class Worker(Base):
    __tablename__ = "workers"

    id = Column(Integer, primary_key=True)
    worker_id = Column(String, unique=True, index=True)
    status = Column(String, default="IDLE")
    current_job_id = Column(Integer, nullable=True)
    last_seen = Column(DateTime, default=utc_now)
    jobs_done_today = Column(Integer, default=0)
    errors_today = Column(Integer, default=0)
    stats_date = Column(Date, nullable=True)
    avg_scan_seconds = Column(Float, default=0)


class ScanResult(Base):
    __tablename__ = "scan_results"

    id = Column(Integer, primary_key=True)
    account_id = Column(Integer, nullable=True)
    job_id = Column(Integer, nullable=True)
    username = Column(String, index=True)
    worker_id = Column(String, index=True)
    detected_at = Column(DateTime, default=utc_now)
    status = Column(String, default="")
    total_reward = Column(Integer, nullable=True)
    slots = Column(Integer, nullable=True)
    participants = Column(Integer, nullable=True)
    viewers = Column(Integer, nullable=True)
    countdown_seconds = Column(Integer, nullable=True)
    true_rate = Column(Float, nullable=True)
    viewer_rate = Column(Float, nullable=True)
    join_ratio = Column(Float, nullable=True)
    avg_per_winner = Column(Float, nullable=True)
    quality_score = Column(Float, nullable=True)
    tasks = Column(Text, nullable=True)
    task_text = Column(Text, nullable=True)
    comment_text = Column(Text, nullable=True)
    task_level = Column(Integer, nullable=True)
    screenshot_path = Column(String, nullable=True)
    raw_ui_text = Column(Text, nullable=True)
    raw_ocr_text = Column(Text, nullable=True)


class AccountDiscoveryLog(Base):
    __tablename__ = "account_discovery_logs"

    id = Column(Integer, primary_key=True)
    username = Column(String, nullable=False, index=True)
    user_id = Column(String, nullable=True)
    sec_user_id = Column(Text, nullable=True)
    source = Column(String, nullable=True)
    source_url = Column(Text, nullable=True)
    country_code = Column(String, nullable=True)
    country_name = Column(String, nullable=True)
    discovered_by_worker_id = Column(String, nullable=True)
    device_id = Column(String, nullable=True)
    raw_text = Column(Text, nullable=True)
    inserted_to_accounts = Column(Integer, default=0)
    created_at = Column(DateTime, default=utc_now)


class ChestState(Base):
    """
    Theo dõi chu kỳ rương hiện tại của từng account.
    Top Accounts KHÔNG cộng theo số lần quét thấy cùng một rương.
    """
    __tablename__ = "chest_states"

    id = Column(Integer, primary_key=True)
    username = Column(String, unique=True, index=True)

    active_current = Column(Integer, default=0)
    first_seen_at = Column(DateTime, nullable=True)
    expected_end_at = Column(DateTime, nullable=True)
    last_seen_at = Column(DateTime, nullable=True)
    last_countdown_seconds = Column(Integer, nullable=True)

    alerted_ready = Column(Integer, default=0)
    baseline_completed = Column(Integer, default=0)

    session_index = Column(Integer, default=0)
    last_no_chest_at = Column(DateTime, nullable=True)
    last_session_counted_at = Column(DateTime, nullable=True)
    last_state = Column(String, default="")
