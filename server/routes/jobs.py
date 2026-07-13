import datetime
import json
import re
import threading

from flask import Blueprint, jsonify, request
from sqlalchemy import case, func, or_

from server.database import SessionLocal
from server.models import Account, Job, Worker, ScanResult
from server.scheduler import update_account_after_result
from server.telegram import send_message
from server.time_utils import utc_now
from server.group_scan_settings import get_enabled_groups
from server.scan_control import is_scan_paused

bp = Blueprint("jobs", __name__)
JOB_ASSIGN_LOCK = threading.Lock()


def reset_worker_daily_stats(worker, now):
    today = now.date()
    if worker.stats_date != today:
        worker.stats_date = today
        worker.jobs_done_today = 0
        worker.errors_today = 0

ACCOUNT_GROUP = func.coalesce(Account.group_name, Account.group)

GROUP_PRIORITY_RANK = case(
    (func.upper(ACCOUNT_GROUP) == "S", 0),
    (func.upper(ACCOUNT_GROUP) == "A", 1),
    (func.upper(ACCOUNT_GROUP) == "B", 2),
    (func.upper(ACCOUNT_GROUP) == "C", 3),
    (func.upper(ACCOUNT_GROUP) == "D", 4),
    else_=5,
)


@bp.route("/worker/heartbeat", methods=["POST"])
def heartbeat():
    data = request.json or {}
    worker_id = data.get("worker_id")
    if not worker_id:
        return jsonify({"ok": False, "error": "missing worker_id"}), 400

    db = SessionLocal()
    try:
        worker = db.query(Worker).filter(Worker.worker_id == worker_id).first()
        if not worker:
            worker = Worker(worker_id=worker_id)
        incoming_status = data.get("status", worker.status)
        worker.status = "PAUSED" if is_scan_paused(worker_id) and not data.get("current_job_id") else incoming_status
        worker.current_job_id = data.get("current_job_id")
        worker.last_seen = utc_now()
        reset_worker_daily_stats(worker, worker.last_seen)
        db.add(worker)

        if worker.current_job_id:
            job = db.query(Job).filter(Job.id == worker.current_job_id).first()
            # Extend the lock only for the worker that owns the job; a late
            # heartbeat must not steal a job already reassigned elsewhere.
            if job and job.status in ["ASSIGNED", "RUNNING"] and (not job.worker_id or job.worker_id == worker_id):
                job.status = "RUNNING"
                job.worker_id = worker_id
                job.locked_until = utc_now() + datetime.timedelta(seconds=90)
                db.add(job)

        db.commit()
        return jsonify({"ok": True})
    finally:
        db.close()


@bp.route("/job/next")
def next_job():
    worker_id = request.args.get("worker_id")
    if not worker_id:
        return jsonify({"ok": False, "error": "missing worker_id"}), 400

    now = utc_now()
    lock_until = now + datetime.timedelta(seconds=90)

    with JOB_ASSIGN_LOCK:
        db = SessionLocal()
        try:
            if is_scan_paused(worker_id):
                worker = db.query(Worker).filter(Worker.worker_id == worker_id).first()
                if not worker:
                    worker = Worker(worker_id=worker_id)
                worker.status = "PAUSED"
                worker.current_job_id = None
                worker.last_seen = now
                db.add(worker)
                db.commit()
                return jsonify({"ok": True, "job": None, "paused": True})

            timeout_jobs = db.query(Job).filter(Job.status.in_(["ASSIGNED", "RUNNING"]), Job.locked_until < now).all()
            for job in timeout_jobs:
                job.status = "PENDING"
                job.worker_id = None
                job.locked_until = None
                account = db.query(Account).filter(Account.username == job.username).first()
                if account and account.next_scan_at and account.next_scan_at > now:
                    account.next_scan_at = now
                    db.add(account)

            pending_usernames = [
                username for (username,) in db.query(Job.username)
                .filter(Job.status == "PENDING")
                .all()
            ]
            if pending_usernames:
                reserved_accounts = db.query(Account).filter(
                    Account.username.in_(pending_usernames),
                    Account.next_scan_at > now,
                ).all()
                for reserved_account in reserved_accounts:
                    reserved_account.next_scan_at = now
                    db.add(reserved_account)

            busy_usernames = [
                username for (username,) in db.query(Job.username)
                .filter(Job.status.in_(["ASSIGNED", "RUNNING"]), Job.locked_until >= now)
                .all()
            ]

            pending_job_query = db.query(Job).filter(
                Job.status == "PENDING",
                or_(Job.worker_id.is_(None), Job.worker_id == "", Job.worker_id == worker_id),
            )
            if busy_usernames:
                pending_job_query = pending_job_query.filter(~Job.username.in_(busy_usernames))
            pending_job = pending_job_query.order_by(Job.created_at.asc()).first()
            if pending_job:
                pending_job.status = "ASSIGNED"
                pending_job.worker_id = worker_id
                pending_job.locked_until = lock_until
                pending_job.assigned_at = now
                db.add(pending_job)

                worker = db.query(Worker).filter(Worker.worker_id == worker_id).first()
                if not worker:
                    worker = Worker(worker_id=worker_id)
                worker.status = "RUNNING"
                worker.last_seen = now
                db.add(worker)
                db.commit()

                return jsonify({"ok": True, "job": {
                    "job_id": pending_job.id,
                    "username": pending_job.username,
                    "live_url": f"https://www.tiktok.com/@{pending_job.username}/live",
                    "lock_until": lock_until.isoformat(),
                }})

            enabled_groups = get_enabled_groups()
            account_query = db.query(Account).filter(
                Account.next_scan_at <= now,
                func.upper(ACCOUNT_GROUP).in_(enabled_groups),
            )
            if busy_usernames:
                account_query = account_query.filter(~Account.username.in_(busy_usernames))

            account = account_query.order_by(
                GROUP_PRIORITY_RANK.asc(),
                Account.next_scan_at.asc(),
                Account.priority_score.desc(),
            ).first()
            if not account:
                db.commit()
                return jsonify({"ok": True, "job": None})

            job = Job(account_id=account.id, username=account.username, status="ASSIGNED", worker_id=worker_id, locked_until=lock_until, assigned_at=now)
            db.add(job)

            worker = db.query(Worker).filter(Worker.worker_id == worker_id).first()
            if not worker:
                worker = Worker(worker_id=worker_id)
            worker.status = "RUNNING"
            worker.last_seen = now
            db.add(worker)
            db.commit()

            return jsonify({"ok": True, "job": {
                "job_id": job.id,
                "username": job.username,
                "live_url": f"https://www.tiktok.com/@{job.username}/live",
                "lock_until": lock_until.isoformat(),
            }})
        finally:
            db.close()


@bp.route("/job/scan-one", methods=["POST"])
def scan_one():
    data = request.form or request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip().lstrip("@")
    if not username:
        return jsonify({"ok": False, "error": "missing username"}), 400

    db = SessionLocal()
    try:
        account = db.query(Account).filter(Account.username == username).first()
        if not account:
            return jsonify({"ok": False, "error": "account not found"}), 404

        existing = db.query(Job).filter(
            Job.username == username,
            Job.status.in_(["PENDING", "ASSIGNED", "RUNNING"]),
        ).first()
        if existing:
            return jsonify({"ok": True, "job_id": existing.id, "status": existing.status, "message": "already queued"})

        target_worker_id = str(data.get("worker_id") or "").strip()
        job = Job(account_id=account.id, username=username, status="PENDING", worker_id=target_worker_id or None)
        account.next_scan_at = utc_now()
        account.priority_score = float(account.priority_score or 0) + 100
        db.add(job)
        db.add(account)
        db.commit()
        return jsonify({"ok": True, "job_id": job.id, "status": job.status, "message": "queued"})
    finally:
        db.close()


@bp.route("/job/result", methods=["POST"])
def job_result():
    data = request.json or {}
    job_id = data.get("job_id")
    worker_id = data.get("worker_id")
    username = (data.get("username") or "").lstrip("@")

    if not worker_id or not username:
        return jsonify({"ok": False, "error": "missing worker_id or username"}), 400

    db = SessionLocal()
    try:
        if job_id:
            job = db.query(Job).filter(Job.id == job_id).first()
            if job:
                job.status = "DONE"
                job.finished_at = utc_now()
                job.locked_until = None
                db.add(job)

        acc = db.query(Account).filter(Account.username == username).first()
        if acc:
            update_account_after_result(db, acc, data)

        result_status = data.get("account_status") or data.get("status")

        result = ScanResult(
            account_id=acc.id if acc else None, job_id=job_id, username=username, worker_id=worker_id, status=result_status,
            total_reward=data.get("total_reward"), slots=data.get("slots"), participants=data.get("participants"),
            viewers=data.get("viewers"), countdown_seconds=data.get("countdown_seconds"),
            true_rate=data.get("true_rate"), viewer_rate=data.get("viewer_rate"), join_ratio=data.get("join_ratio"),
            avg_per_winner=data.get("avg_per_winner"), quality_score=data.get("quality_score"),
            tasks=json.dumps(data.get("tasks") or [], ensure_ascii=False),
            task_text=data.get("task_text"), comment_text=data.get("comment_text"), task_level=data.get("task_level"),
            screenshot_path=data.get("screenshot_path"), raw_ui_text=data.get("raw_ui_text"), raw_ocr_text=data.get("raw_ocr_text")
        )
        db.add(result)

        worker = db.query(Worker).filter(Worker.worker_id == worker_id).first()
        if worker:
            worker.status = "IDLE"
            worker.current_job_id = None
            worker.last_seen = utc_now()
            reset_worker_daily_stats(worker, worker.last_seen)
            worker.jobs_done_today = (worker.jobs_done_today or 0) + 1
            if data.get("status") == "ERROR":
                worker.errors_today = (worker.errors_today or 0) + 1
            db.add(worker)

        db.commit()

        if data.get("_send_alert") is True:
            caption = build_alert_caption(data, result_status)
            send_message(caption)

        return jsonify({"ok": True, "account_status": result_status, "send_alert": data.get("_send_alert")})
    finally:
        db.close()


def format_countdown_short(seconds):
    try:
        seconds = int(seconds)
    except Exception:
        return "??"

    minutes, seconds = divmod(max(0, seconds), 60)
    return f"{minutes:02d}:{seconds:02d}s"


def format_number_short(value):
    if value is None:
        return "?"
    try:
        if float(value).is_integer():
            return str(int(value))
    except Exception:
        pass
    return str(value)


def format_rate_short(value):
    if value is None:
        return "?"
    try:
        return f"{float(value):.1f}"
    except Exception:
        return str(value)


def combined_text_from_result(data):
    return "\n".join([
        str(data.get("raw_ui_text") or ""),
        str(data.get("raw_ocr_text") or ""),
        str(data.get("task_text") or ""),
        str(data.get("comment_text") or ""),
    ])


def extract_first(pattern, text, default="?"):
    match = re.search(pattern, text or "", re.IGNORECASE)
    if not match:
        return default
    return match.group(1).strip()


def extract_link(text, username):
    link = extract_first(r"(https?://[^\s]+)", text, "")
    if link:
        return link
    return f"https://www.tiktok.com/@{username}/live"


def extract_country(text):
    flags = re.findall(r"[\U0001F1E6-\U0001F1FF]{2}", text or "")
    return " / ".join(flags) if flags else "?"


def extract_run_time(text):
    return extract_first(r"(\d{1,2}:\d{2}\s+\d{1,2}[-/]\d{1,2}\s+\(\d+h\))", text)


def extract_live_value(text, fallback):
    return extract_first(r"Live\s*:\s*([^\n\r]+)", text, fallback)


def extract_job_code(data):
    job_id = data.get("job_id")
    username = data.get("username") or ""
    prefix = "BT" if str(username).startswith(".") else "T"
    return f"{prefix}{job_id}" if job_id is not None else "?"


def build_alert_caption(data, status=""):
    username = data.get("username")
    countdown = data.get("countdown_seconds")
    source_text = combined_text_from_result(data)
    end_time = "--:--:--"

    try:
        if countdown is not None:
            end_time = (utc_now() + datetime.timedelta(seconds=int(countdown))).strftime("%H:%M:%S")
    except Exception:
        pass

    comment = data.get("comment_text") or data.get("task_text") or ""
    country = extract_country(source_text)
    country_suffix = f" {country}" if country != "?" else ""

    lines = [
        f"## {extract_job_code(data)} › {username}",
        f"⏳ TIME : {format_countdown_short(countdown)} - {end_time}",
        f"🟪 BAG : {format_number_short(data.get('total_reward'))}/{format_number_short(data.get('slots'))}{country_suffix}",
        f"📈 Rate : {format_rate_short(data.get('true_rate'))} 👀 {format_number_short(data.get('viewers'))}",
        f"🎯 Level: {format_number_short(data.get('task_level'))} 👥 {format_number_short(data.get('participants'))}",
    ]

    if comment:
        lines.append(f"💬 {comment}")

    detection_reasons = str(data.get("detection_evidence_reasons") or "").strip()
    if detection_reasons:
        lines.append(f"Detect: {detection_reasons[:140]}")

    lines.extend([
        f"> {extract_link(source_text, username)}",
        f"🕘 {extract_run_time(source_text)}",
        f"✅ Live: {extract_live_value(source_text, format_number_short(data.get('viewers')))}",
    ])

    return "\n".join(lines)
