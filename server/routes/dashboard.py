from html import escape

import config
from flask import Blueprint, jsonify, redirect, request
from sqlalchemy import func, text

from server.database import SessionLocal, engine
from server.models import Account, Worker, ScanResult, ChestState, AccountDiscoveryLog, Job
from server.time_utils import utc_now
from server.language_settings import load_settings, get_languages_for_worker
from server.i18n import tr, get_ui_language
from server.time_settings import timezone_label
from server.group_scan_settings import get_enabled_groups
from server.scan_control import is_scan_paused, load_scan_control, save_scan_control, set_worker_paused
from server.ui import (
    page_shell,
    status_badge,
    fmt_dt,
    fmt_delta,
    fmt_countdown,
    fmt_percent,
    fmt_num,
    fmt_tasks,
    lang_labels,
)

bp = Blueprint("dashboard", __name__)


@bp.route("/")
def home():
    return redirect("/dashboard")


@bp.route("/health")
@bp.route("/healthz")
def health():
    checks = {
        "server": "ok",
        "database": "unknown",
    }
    status_code = 200

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as exc:
        checks["database"] = f"error: {exc}"
        status_code = 500

    return jsonify(checks), status_code


@bp.route("/dashboard/scan-one", methods=["POST"])
def dashboard_scan_one():
    username = (request.form.get("username") or "").strip().lstrip("@")
    target_worker_id = (request.form.get("worker_id") or "").strip()
    if not username:
        return redirect("/dashboard")

    db = SessionLocal()
    try:
        account = db.query(Account).filter(Account.username == username).first()
        if account:
            existing = db.query(Job).filter(
                Job.username == username,
                Job.status.in_(["PENDING", "ASSIGNED", "RUNNING"]),
            ).first()
            if not existing:
                db.add(Job(
                    account_id=account.id,
                    username=username,
                    status="PENDING",
                    worker_id=target_worker_id or None,
                ))
                account.next_scan_at = utc_now()
                account.priority_score = float(account.priority_score or 0) + 100
                db.add(account)
                db.commit()
    finally:
        db.close()

    return redirect("/dashboard")


@bp.route("/dashboard/scan-control", methods=["POST"])
def dashboard_scan_control():
    action = (request.form.get("action") or "").strip()
    db = SessionLocal()
    try:
        if action == "start_all":
            save_scan_control(False, [])
            db.query(Account).update({Account.next_scan_at: utc_now()}, synchronize_session=False)
            db.commit()
        elif action == "stop":
            save_scan_control(True)
            db.query(Worker).filter(Worker.current_job_id.is_(None)).update(
                {Worker.status: "PAUSED"},
                synchronize_session=False,
            )
            db.commit()
        elif action == "pause_worker":
            worker_id = (request.form.get("worker_id") or "").strip()
            if worker_id:
                set_worker_paused(worker_id, True)
                db.query(Worker).filter(Worker.worker_id == worker_id, Worker.current_job_id.is_(None)).update(
                    {Worker.status: "PAUSED"},
                    synchronize_session=False,
                )
                db.commit()
        elif action == "resume_worker":
            worker_id = (request.form.get("worker_id") or "").strip()
            if worker_id:
                set_worker_paused(worker_id, False)
                db.query(Worker).filter(Worker.worker_id == worker_id, Worker.status == "PAUSED").update(
                    {Worker.status: "IDLE"},
                    synchronize_session=False,
                )
                db.commit()
    finally:
        db.close()

    return redirect("/dashboard")


@bp.route("/api/discovery-logs")
def api_discovery_logs():
    db = SessionLocal()
    try:
        rows = db.query(AccountDiscoveryLog).order_by(AccountDiscoveryLog.created_at.desc()).limit(100).all()
        return jsonify({
            "ok": True,
            "logs": [
                {
                    "id": row.id,
                    "username": row.username,
                    "source": row.source,
                    "source_url": row.source_url,
                    "country_code": row.country_code,
                    "country_name": row.country_name,
                    "worker_id": row.discovered_by_worker_id,
                    "device_id": row.device_id,
                    "inserted_to_accounts": row.inserted_to_accounts,
                    "created_at": row.created_at.isoformat() if row.created_at else None,
                }
                for row in rows
            ],
        })
    finally:
        db.close()


@bp.route("/dashboard")
def dashboard():
    lang = get_ui_language()
    db = SessionLocal()
    try:
        now = utc_now()
        workers = db.query(Worker).order_by(Worker.worker_id).all()
        queue_accounts = db.query(Account).order_by(Account.next_scan_at.asc(), Account.priority_score.desc()).limit(120).all()
        top_accounts = db.query(Account).order_by(Account.good_chest_count.desc(), Account.chest_count.desc(), Account.priority_score.desc()).limit(50).all()
        states = {s.username: s for s in db.query(ChestState).all()}
        results = db.query(ScanResult).order_by(ScanResult.detected_at.desc()).limit(100).all()

        total_accounts = db.query(Account).count()
        due_now = db.query(Account).filter(Account.next_scan_at <= now).count()
        running_workers = sum(1 for w in workers if (w.status or "").upper() == "RUNNING")
        online_workers = sum(1 for w in workers if w.last_seen and (now - w.last_seen).total_seconds() <= 120)
        ready_recent = sum(1 for r in results if "READY" in (r.status or "").upper() or "ALERT" in (r.status or "").upper())
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

        group_counts = dict(
            db.query(func.coalesce(Account.group_name, Account.group), func.count(Account.id))
            .group_by(func.coalesce(Account.group_name, Account.group))
            .all()
        )
        status_counts = dict(
            db.query(func.coalesce(Account.status, "active"), func.count(Account.id))
            .group_by(func.coalesce(Account.status, "active"))
            .all()
        )
        new_accounts = status_counts.get("new", 0)
        discoveries_today = db.query(AccountDiscoveryLog).filter(AccountDiscoveryLog.created_at >= today_start).count()
        recovery_count = db.query(Account).filter(Account.last_result.like("%GROUP_RECOVERY_D_TO_%")).count()
        recent_discoveries = db.query(AccountDiscoveryLog).order_by(AccountDiscoveryLog.created_at.desc()).limit(40).all()
        enabled_scan_groups = get_enabled_groups()
        scan_paused = is_scan_paused()
        scan_control_label = tr("scan_control_paused", lang) if scan_paused else tr("scan_control_running", lang)
        scan_control_badge = status_badge("PAUSED" if scan_paused else "RUNNING")

        settings = load_settings()
        default_langs = settings.get("default_enabled_languages", [])
        worker_overrides = settings.get("workers", {})
        lang_override_text = ", ".join([f"{escape(k)}={escape(','.join(v))}" for k, v in worker_overrides.items()]) or tr("no_worker_override", lang)
        timing_text = (
            f"{tr('timezone_section', lang)}: {timezone_label()}"
            " - "
            f"{tr('scan_load', lang)}: {config.LIVE_LOAD_SECONDS:g}s"
            f" - {tr('scan_check_end', lang)}: {config.LIVE_ENDED_POLL_SECONDS:g}s"
            f" - {tr('scan_confirm_end', lang)}: {config.LIVE_ENDED_CONFIRM_SECONDS:g}s"
            f" - {tr('scan_realtime', lang)}: {config.REALTIME_SCAN_SECONDS:g}s"
            f" - {tr('scan_frame_interval', lang)}: {config.REALTIME_FRAME_INTERVAL_SECONDS:g}s"
            f" - {tr('scan_confirm_chest', lang)}: {config.FRAME_CONFIRM_REQUIRED}/{config.FRAME_CONFIRM_TOTAL}+"
        )

        control_state = load_scan_control()
        paused_workers = set(control_state.get("paused_workers", []))
        worker_options = "".join([f'<option value="{escape(w.worker_id)}">{escape(w.worker_id)}</option>' for w in workers])
        worker_select = f'<select class="btn" name="worker_id"><option value="">{escape(tr("all_devices", lang))}</option>{worker_options}</select>'

        worker_rows = []
        for w in workers:
            langs = ",".join(get_languages_for_worker(w.worker_id))
            online = tr("online", lang) if w.last_seen and (now - w.last_seen).total_seconds() <= 120 else tr("offline", lang)
            effective_status = "PAUSED" if is_scan_paused(w.worker_id) and not w.current_job_id else w.status
            worker_control = (
                f"<form method='post' action='/dashboard/scan-control' class='form-row'>"
                f"<input type='hidden' name='worker_id' value='{escape(w.worker_id)}'>"
                f"<button class='btn' name='action' value='resume_worker' type='submit'>{escape(tr('btn_resume_worker', lang))}</button>"
                f"<button class='btn' name='action' value='pause_worker' type='submit'>{escape(tr('btn_pause_worker', lang))}</button>"
                f"</form>"
            )
            worker_rows.append(f"<tr><td class='username'>{escape(w.worker_id)}</td><td>{status_badge(effective_status)}</td><td>{status_badge(online)}</td><td>{escape(str(w.current_job_id or '-'))}</td><td>{fmt_dt(w.last_seen)}</td><td>{w.jobs_done_today}</td><td>{w.errors_today}</td><td>{escape(langs)}</td><td>{worker_control}</td></tr>")

        queue_rows = []
        for a in queue_accounts:
            st = states.get(a.username)
            expected = fmt_dt(st.expected_end_at) if st else "-"
            last_cd = fmt_countdown(st.last_countdown_seconds, lang) if st and st.last_countdown_seconds is not None else "-"
            display_group = a.group_name or a.group or "-"
            scan_btn = f"<form method='post' action='/dashboard/scan-one' class='form-row'><input type='hidden' name='username' value='{escape(a.username)}'>{worker_select}<button class='btn' type='submit'>{escape(tr('scan_action', lang))}</button></form>"
            queue_rows.append(f"<tr><td class='username'>@{escape(a.username)}</td><td>{escape(display_group)}</td><td>{float(a.priority_score or 0):.1f}</td><td>{status_badge(a.last_result)}</td><td>{fmt_delta(a.next_scan_at, lang)}</td><td>{fmt_dt(a.next_scan_at)}</td><td>{a.chest_count or 0}</td><td>{expected}</td><td>{last_cd}</td><td>{scan_btn}</td></tr>")

        top_rows = []
        for a in top_accounts:
            st = states.get(a.username)
            state_label = st.last_state if st else ""
            display_group = a.group_name or a.group or "-"
            scan_btn = f"<form method='post' action='/dashboard/scan-one' class='form-row'><input type='hidden' name='username' value='{escape(a.username)}'>{worker_select}<button class='btn' type='submit'>{escape(tr('scan_action', lang))}</button></form>"
            top_rows.append(f"<tr><td class='username'>@{escape(a.username)}</td><td>{escape(display_group)}</td><td>{float(a.priority_score or 0):.1f}</td><td>{a.chest_count or 0}</td><td>{a.good_chest_count or 0}</td><td>{status_badge(a.last_result)}</td><td>{status_badge(state_label)}</td><td>{scan_btn}</td></tr>")

        recent_rows = []
        for r in results:
            task_display = fmt_tasks(r.tasks, r.task_text, r.comment_text, lang)
            recent_rows.append(
                f"<tr><td>{fmt_dt(r.detected_at)}</td>"
                f"<td class='username'>@{escape(r.username)}</td>"
                f"<td>{status_badge(r.status)}</td>"
                f"<td>{fmt_countdown(r.countdown_seconds, lang)}</td>"
                f"<td>{fmt_num(r.total_reward, lang)}</td>"
                f"<td>{fmt_num(r.slots, lang)}</td>"
                f"<td>{fmt_num(r.participants, lang)}</td>"
                f"<td>{fmt_num(r.viewers, lang)}</td>"
                f"<td>{fmt_percent(r.true_rate, lang) if r.true_rate is not None else '-'}</td>"
                f"<td>{fmt_num(r.quality_score, lang)}</td>"
                f"<td>{fmt_num(r.task_level, lang)}</td>"
                f"<td>{escape(task_display)}</td></tr>"
            )

        group_order = ["S", "A", "B", "C", "D"]
        group_summary = " | ".join([f"{group}: {group_counts.get(group, 0)}" for group in group_order])
        status_summary = " | ".join([f"{escape(str(k or '-'))}: {v}" for k, v in sorted(status_counts.items())])

        discovery_rows = []
        for log in recent_discoveries:
            inserted = "new" if int(log.inserted_to_accounts or 0) == 1 else "exists"
            country = " ".join([part for part in [log.country_code, log.country_name] if part]) or "-"
            discovery_rows.append(
                f"<tr><td>{fmt_dt(log.created_at)}</td>"
                f"<td class='username'>@{escape(log.username)}</td>"
                f"<td>{status_badge(inserted)}</td>"
                f"<td>{escape(country)}</td>"
                f"<td>{escape(log.source or '-')}</td>"
                f"<td>{escape(log.discovered_by_worker_id or '-')}</td>"
                f"<td>{escape(log.device_id or '-')}</td>"
                f"<td>{escape((log.source_url or log.raw_text or '-')[:120])}</td></tr>"
            )

        content = f"""
        <div class="grid">
          <div class="card kpi blue"><div class="label">{tr('total_accounts', lang)}</div><div class="value">{total_accounts}</div><div class="hint">{tr('managed', lang)}</div></div>
          <div class="card kpi green"><div class="label">{tr('worker_online', lang)}</div><div class="value">{online_workers}/{len(workers)}</div><div class="hint">{tr('worker_scanning', lang, count=running_workers)}</div></div>
          <div class="card kpi orange"><div class="label">{tr('due_now', lang)}</div><div class="value">{due_now}</div><div class="hint">{tr('queue_waiting', lang)}</div></div>
          <div class="card kpi purple"><div class="label">{tr('ready_recent', lang)}</div><div class="value">{ready_recent}</div><div class="hint">{tr('latest_results_hint', lang)}</div></div>
          <div class="card kpi blue"><div class="label">{escape(tr('kpi_new_ids', lang))}</div><div class="value">{new_accounts}</div><div class="hint">{escape(tr('kpi_new_ids_hint', lang))}</div></div>
          <div class="card kpi green"><div class="label">{escape(tr('kpi_discovered_today', lang))}</div><div class="value">{discoveries_today}</div><div class="hint">{escape(tr('kpi_discovered_today_hint', lang))}</div></div>
          <div class="card kpi orange"><div class="label">{escape(tr('kpi_d_recovery', lang))}</div><div class="value">{recovery_count}</div><div class="hint">{escape(tr('kpi_d_recovery_hint', lang))}</div></div>
          <div class="card kpi purple"><div class="label">{escape(tr('kpi_groups', lang))}</div><div class="value">{group_counts.get('S', 0)}/{group_counts.get('A', 0)}/{group_counts.get('B', 0)}/{group_counts.get('C', 0)}/{group_counts.get('D', 0)}</div><div class="hint">S/A/B/C/D</div></div>

          <div class="card pad span-12"><div class="note"><b>{tr('default_language', lang)}:</b> {escape(lang_labels(default_langs))} &nbsp; - &nbsp; <b>{tr('worker_override', lang)}:</b> {lang_override_text} &nbsp; - &nbsp; <a href="/language-settings"><b>{tr('edit_language', lang)}</b></a></div></div>
          <div class="card pad span-12">
            <form method="post" action="/dashboard/scan-control" class="form-row">
              <b>{escape(tr('scan_control_title', lang))}:</b>
              {scan_control_badge}
              <span class="muted">{escape(scan_control_label)}</span>
              <button class="btn primary" name="action" value="start_all" type="submit">{escape(tr('btn_start_all', lang))}</button>
              <button class="btn" name="action" value="stop" type="submit">{escape(tr('btn_stop_scan', lang))}</button>
              <span class="muted">{escape(tr('stop_scan_hint', lang))}</span>
            </form>
          </div>
          <div class="card pad span-12">
            <form method="post" action="/dashboard/scan-one" class="form-row">
              <b>{escape(tr('scan_one_title', lang))}:</b>
              <input class="btn" style="min-width:260px;text-align:left" name="username" placeholder="{escape(tr('scan_one_placeholder', lang))}">
              {worker_select}
              <button class="btn primary" type="submit">{escape(tr('btn_queue_scan', lang))}</button>
              <span class="muted">{escape(tr('scan_one_hint', lang))}</span>
            </form>
          </div>
          <div class="card pad span-12"><div class="note"><b>{tr('scan_timing', lang)}:</b> {escape(timing_text)}</div></div>
          <div class="card pad span-12"><div class="note"><b>{escape(tr('group_summary', lang))}:</b> {escape(group_summary)} &nbsp; - &nbsp; <b>{escape(tr('scanning_groups', lang))}:</b> {escape(', '.join(enabled_scan_groups))} &nbsp; - &nbsp; <b>{escape(tr('status', lang))}:</b> {status_summary} &nbsp; - &nbsp; <a href="/group-scan-settings"><b>{escape(tr('edit_groups', lang))}</b></a> &nbsp; - &nbsp; <a href="/health"><b>{escape(tr('health_link', lang))}</b></a></div></div>

          <div class="card span-12"><div class="card-head"><div><h2>{tr('workers', lang)}</h2><small>{tr('workers_hint', lang)} - {escape(tr('paused_workers_label', lang))}: {escape(', '.join(sorted(paused_workers)) or '-')}</small></div></div><div class="table-wrap"><table><tr><th>{tr('workers', lang)}</th><th>{tr('status', lang)}</th><th>{tr('online', lang)}</th><th>{tr('job', lang)}</th><th>{tr('last_seen', lang)}</th><th>{tr('done', lang)}</th><th>{tr('error', lang)}</th><th>{tr('language', lang)}</th><th>{escape(tr('control', lang))}</th></tr>{''.join(worker_rows) if worker_rows else f'<tr><td colspan="9" class="muted">{tr("no_workers_connected", lang)}</td></tr>'}</table></div></div>

          <div class="card span-7"><div class="card-head"><div><h2>{tr('next_queue', lang)}</h2><small>{tr('next_queue_hint', lang)}</small></div></div><div class="table-wrap"><table><tr><th>{tr('user', lang)}</th><th>{tr('group', lang)}</th><th>{tr('priority', lang)}</th><th>{tr('last_result', lang)}</th><th>{tr('remaining', lang)}</th><th>{tr('next_scan', lang)}</th><th>{tr('sessions', lang)}</th><th>{tr('expected_end', lang)}</th><th>{tr('last_cd', lang)}</th><th>{escape(tr('scan_action', lang))}</th></tr>{''.join(queue_rows) if queue_rows else f'<tr><td colspan="10" class="muted">{tr("queue_empty", lang)}</td></tr>'}</table></div></div>

          <div class="card span-5"><div class="card-head"><div><h2>{tr('top_accounts', lang)}</h2><small>{tr('top_accounts_hint', lang)}</small></div></div><div class="table-wrap"><table><tr><th>{tr('user', lang)}</th><th>{tr('group', lang)}</th><th>{tr('score', lang)}</th><th>{tr('sessions', lang)}</th><th>{tr('good', lang)}</th><th>{tr('last', lang)}</th><th>{tr('state', lang)}</th><th>{escape(tr('scan_action', lang))}</th></tr>{''.join(top_rows) if top_rows else f'<tr><td colspan="8" class="muted">{tr("no_top_accounts", lang)}</td></tr>'}</table></div></div>

          <div class="card span-12"><div class="card-head"><div><h2>{tr('recent_results', lang)}</h2><small>{tr('recent_results_hint', lang)}</small></div></div><div class="table-wrap"><table><tr><th>{tr('time', lang)}</th><th>{tr('user', lang)}</th><th>{tr('status', lang)}</th><th>{tr('countdown', lang)}</th><th>{tr('coins', lang)}</th><th>{tr('slots', lang)}</th><th>{tr('participants', lang)}</th><th>{tr('viewer', lang)}</th><th>{tr('rate', lang)}</th><th>{tr('score', lang)}</th><th>{tr('level', lang)}</th><th>{tr('tasks', lang)}</th></tr>{''.join(recent_rows) if recent_rows else f'<tr><td colspan="12" class="muted">{tr("no_recent_results", lang)}</td></tr>'}</table></div></div>
          <div class="card span-12"><div class="card-head"><div><h2>{escape(tr('recent_discoveries', lang))}</h2><small>{escape(tr('recent_discoveries_hint', lang))}</small></div></div><div class="table-wrap"><table><tr><th>{tr('time', lang)}</th><th>{tr('user', lang)}</th><th>{escape(tr('result', lang))}</th><th>{escape(tr('country', lang))}</th><th>{escape(tr('source', lang))}</th><th>{escape(tr('worker', lang))}</th><th>{escape(tr('device', lang))}</th><th>{escape(tr('raw_link', lang))}</th></tr>{''.join(discovery_rows) if discovery_rows else f'<tr><td colspan="8" class="muted">{escape(tr("no_discovery_logs", lang))}</td></tr>'}</table></div></div>
        </div>
        """
        return page_shell(tr("dashboard_title", lang), tr("dashboard_subtitle", lang), active="dashboard", content=content, lang=lang)
    finally:
        db.close()
