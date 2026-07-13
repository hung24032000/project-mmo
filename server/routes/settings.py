from html import escape

from flask import Blueprint, jsonify, redirect, request, send_file
from sqlalchemy import func

from server.database import SessionLocal
from server.models import Worker
from server.ui import page_shell, status_badge, fmt_dt, lang_labels
from server.language_settings import (
    AVAILABLE_LANGUAGES,
    load_settings,
    set_default_languages,
    set_worker_languages,
    remove_worker_override,
    get_languages_for_worker,
)
from server.scan_settings import (
    load_scan_settings,
    set_default_scan_rois,
    set_default_viewer_roi,
    set_default_popup_timer_roi,
    set_worker_scan_settings,
    remove_worker_scan_override,
    get_scan_rois_for_worker,
    get_viewer_roi_for_worker,
    get_popup_timer_roi_for_worker,
    get_scan_settings_for,
)
from server.new_collector_settings import (
    load_new_collector_settings,
    set_default_country,
)
from server.group_scan_settings import (
    GROUPS as SCAN_GROUPS,
    get_enabled_groups,
    set_enabled_groups,
)
from server.i18n import tr, get_ui_language
from server.time_settings import (
    get_utc_offset,
    load_time_settings,
    set_utc_offset,
    timezone_label,
    MIN_UTC_OFFSET,
    MAX_UTC_OFFSET,
)
from server.adb_preview import capture_preview, list_adb_devices_with_size, preview_info, preview_path, safe_name
from server import live_crawler_runner
from server.models import AccountDiscoveryLog
from server.time_utils import utc_now

bp = Blueprint("settings", __name__)

ROI_PREVIEW_SCRIPT = """
<script>
(function(){
  function parseValue(raw, total){
    raw = String(raw || "").trim();
    if (!raw) return null;
    if (raw.endsWith("%")) {
      var pct = parseFloat(raw.slice(0, -1));
      return isNaN(pct) ? null : pct / 100 * total;
    }
    var value = parseFloat(raw);
    if (isNaN(value)) return null;
    if (value >= 0 && value <= 1) return value * total;
    return value;
  }
  function parseRois(raw){
    return String(raw || "").split(";").map(function(chunk){
      var parts = chunk.split(",").map(function(item){ return item.trim(); });
      if (parts.length !== 5) return null;
      return {name: parts[0] || "roi", x: parts[1], y: parts[2], w: parts[3], h: parts[4]};
    }).filter(Boolean);
  }
  function addBox(preview, roi, kind){
    var form = preview.closest("form.roi-editor");
    var widthInput = form && form.querySelector("[data-roi-width]");
    var heightInput = form && form.querySelector("[data-roi-height]");
    var baseW = parseFloat(widthInput && widthInput.value) || 720;
    var baseH = parseFloat(heightInput && heightInput.value) || 1280;
    preview.style.aspectRatio = baseW + " / " + baseH;
    var x = parseValue(roi.x, baseW), y = parseValue(roi.y, baseH);
    var w = parseValue(roi.w, baseW), h = parseValue(roi.h, baseH);
    if ([x,y,w,h].some(function(v){ return v === null || !isFinite(v); }) || w <= 0 || h <= 0) return;
    x = Math.max(0, Math.min(baseW, x)); y = Math.max(0, Math.min(baseH, y));
    w = Math.max(1, Math.min(baseW - x, w)); h = Math.max(1, Math.min(baseH - y, h));
    var box = document.createElement("div");
    box.className = "roi-box " + (kind || "");
    box.style.left = (x / baseW * 100) + "%";
    box.style.top = (y / baseH * 100) + "%";
    box.style.width = (w / baseW * 100) + "%";
    box.style.height = (h / baseH * 100) + "%";
    box.textContent = roi.name;
    preview.appendChild(box);
  }
  function updateForm(form){
    var preview = form.querySelector("[data-roi-preview]");
    if (!preview) return;
    preview.innerHTML = "";
    var widthInput = form.querySelector("[data-roi-width]");
    var heightInput = form.querySelector("[data-roi-height]");
    if (preview.dataset.bgSrc) {
      preview.style.backgroundImage = "url('" + preview.dataset.bgSrc + "')";
      preview.style.backgroundSize = "100% 100%";
      preview.style.backgroundPosition = "center";
      if (preview.dataset.bgWidth && widthInput && (!widthInput.value || widthInput.dataset.fromAdb === "1")) {
        widthInput.value = preview.dataset.bgWidth;
        widthInput.dataset.fromAdb = "1";
      }
      if (preview.dataset.bgHeight && heightInput && (!heightInput.value || heightInput.dataset.fromAdb === "1")) {
        heightInput.value = preview.dataset.bgHeight;
        heightInput.dataset.fromAdb = "1";
      }
    }
    var scan = form.querySelector("textarea[name$='scan_rois']");
    var viewer = form.querySelector("textarea[name$='viewer_roi']");
    var timer = form.querySelector("textarea[name$='popup_timer_roi']");
    parseRois(scan && scan.value).forEach(function(roi){ addBox(preview, roi, ""); });
    parseRois(viewer && viewer.value).forEach(function(roi){ addBox(preview, roi, "viewer"); });
    parseRois(timer && timer.value).forEach(function(roi){ addBox(preview, roi, "timer"); });
  }
  function updateAll(){
    document.querySelectorAll("form.roi-editor").forEach(updateForm);
  }
  document.addEventListener("input", function(event){
    if (event.target && (event.target.matches("textarea.roi-input") || event.target.matches("[data-roi-width]") || event.target.matches("[data-roi-height]"))) {
      if (event.target.matches("[data-roi-width]") || event.target.matches("[data-roi-height]")) {
        event.target.dataset.fromAdb = "0";
      }
      var form = event.target.closest("form.roi-editor");
      if (form) updateForm(form);
    }
  });
  document.addEventListener("change", function(event){
    if (event.target && event.target.matches("[data-roi-preset]")) {
      var form = event.target.closest("form.roi-editor");
      var parts = String(event.target.value || "").split("x");
      if (form && parts.length === 2) {
        form.querySelector("[data-roi-width]").value = parts[0];
        form.querySelector("[data-roi-height]").value = parts[1];
        updateForm(form);
      }
    }
    if (event.target && event.target.matches("[data-adb-device]")) {
      var form = event.target.closest("form.roi-editor");
      var option = event.target.options[event.target.selectedIndex];
      if (form && option && option.dataset.width && option.dataset.height) {
        form.querySelector("[data-roi-width]").value = option.dataset.width;
        form.querySelector("[data-roi-height]").value = option.dataset.height;
        form.querySelector("[data-roi-width]").dataset.fromAdb = "1";
        form.querySelector("[data-roi-height]").dataset.fromAdb = "1";
        updateForm(form);
      }
    }
  });
  updateAll();
})();
</script>
"""


def timezone_options(selected_offset):
    items = []
    for offset in range(MIN_UTC_OFFSET, MAX_UTC_OFFSET + 1):
        selected = "selected" if offset == selected_offset else ""
        items.append(f'<option value="{offset}" {selected}>{escape(timezone_label(offset))}</option>')
    return "".join(items)


@bp.route("/api/language-settings", methods=["GET", "POST"])
def api_language_settings():
    if request.method == "POST":
        data = request.json or {}
        worker_id = (data.get("worker_id") or "").strip()
        langs = data.get("enabled_languages") or []
        if worker_id:
            set_worker_languages(worker_id, langs)
        else:
            set_default_languages(langs)

    worker_id = request.args.get("worker_id", "")
    settings = load_settings()
    return jsonify({
        "ok": True,
        "available_languages": AVAILABLE_LANGUAGES,
        "default_enabled_languages": settings.get("default_enabled_languages", []),
        "worker_id": worker_id,
        "enabled_languages": get_languages_for_worker(worker_id),
        "workers": settings.get("workers", {}),
    })


@bp.route("/language-settings", methods=["GET", "POST"])
def language_settings_page():
    lang = get_ui_language()
    db = SessionLocal()
    try:
        if request.method == "POST":
            action = request.form.get("action", "")
            if action == "save_default":
                set_default_languages(request.form.getlist("default_languages"))
            elif action == "save_worker":
                worker_id = request.form.get("worker_id", "").strip()
                if worker_id:
                    set_worker_languages(worker_id, request.form.getlist("worker_languages"))
            elif action == "remove_worker":
                worker_id = request.form.get("worker_id", "").strip()
                if worker_id:
                    remove_worker_override(worker_id)
            return redirect("/language-settings")

        workers = db.query(Worker).order_by(Worker.worker_id).all()
        settings = load_settings()
        default_langs = settings.get("default_enabled_languages", [])

        default_checks = []
        for code, label in AVAILABLE_LANGUAGES.items():
            checked = "checked" if code in default_langs else ""
            default_checks.append(f'<label class="check-card"><input type="radio" name="default_languages" value="{code}" {checked}> {escape(label)} <span class="muted">({code})</span></label>')

        worker_rows = []
        if not workers:
            worker_rows.append(f'<tr><td colspan="6" class="muted">{tr("no_workers_run_first", lang)}</td></tr>')
        else:
            for w in workers:
                langs = get_languages_for_worker(w.worker_id)
                checks = []
                for code, label in AVAILABLE_LANGUAGES.items():
                    checked = "checked" if code in langs else ""
                    checks.append(f'<label class="check-card"><input type="radio" name="worker_languages" value="{code}" {checked}> {escape(label)}</label>')

                worker_rows.append(f"""
                <tr>
                  <td class="username">{escape(w.worker_id)}</td>
                  <td>{status_badge(w.status)}</td>
                  <td>{fmt_dt(w.last_seen)}</td>
                  <td>
                    <form method="post" class="form-row" data-ajax>
                      <input type="hidden" name="action" value="save_worker">
                      <input type="hidden" name="worker_id" value="{escape(w.worker_id)}">
                      {''.join(checks)}
                      <button class="btn primary" type="submit">{tr("save", lang)}</button>
                    </form>
                  </td>
                  <td>
                    <form method="post">
                      <input type="hidden" name="action" value="remove_worker">
                      <input type="hidden" name="worker_id" value="{escape(w.worker_id)}">
                      <button class="btn" type="submit">{tr("use_default", lang)}</button>
                    </form>
                  </td>
                </tr>
                """)

        content = f"""
        <div class="grid">
          <div class="card pad span-12"><div class="note">{tr("language_note", lang)}</div></div>
          <div class="card span-12">
            <div class="card-head"><div><h2>{tr("default_language_section", lang)}</h2><small>{tr("default_language_hint", lang)}</small></div><div class="lang-pills"><span class="pill">{tr("current_language", lang, value=escape(lang_labels(default_langs)))}</span></div></div>
            <div class="card pad"><form method="post" data-ajax><input type="hidden" name="action" value="save_default"><div class="form-row">{''.join(default_checks)}</div><br><button class="btn primary" type="submit">{tr("save_default", lang)}</button></form></div>
          </div>
          <div class="card span-12">
            <div class="card-head"><div><h2>{tr("worker_language_section", lang)}</h2><small>{tr("worker_language_hint", lang)}</small></div></div>
            <div class="table-wrap"><table><tr><th>{tr("workers", lang)}</th><th>{tr("status", lang)}</th><th>{tr("last_seen", lang)}</th><th>{tr("language", lang)}</th><th>{tr("override", lang)}</th></tr>{''.join(worker_rows)}</table></div>
          </div>
        </div>
        """
        return page_shell(tr("language_settings_title", lang), tr("language_settings_subtitle", lang), active="language", content=content, lang=lang)
    finally:
        db.close()


@bp.route("/api/scan-settings", methods=["GET", "POST"])
def api_scan_settings():
    if request.method == "POST":
        data = request.json or {}
        worker_id = (data.get("worker_id") or "").strip()
        raw = data.get("scan_rois") or ""
        viewer_roi = data.get("viewer_roi") or ""
        popup_timer_roi = data.get("popup_timer_roi") or ""
        if worker_id:
            set_worker_scan_settings(worker_id, scan_rois=raw, viewer_roi=viewer_roi, popup_timer_roi=popup_timer_roi)
        else:
            set_default_scan_rois(raw)
            if viewer_roi:
                set_default_viewer_roi(viewer_roi)
            if popup_timer_roi:
                set_default_popup_timer_roi(popup_timer_roi)

    worker_id = request.args.get("worker_id", "")
    device_id = request.args.get("device_id", "")
    settings = load_scan_settings()
    selected = get_scan_settings_for(worker_id, device_id)
    return jsonify({
        "ok": True,
        "default_scan_rois": settings.get("default_scan_rois", ""),
        "default_viewer_roi": settings.get("default_viewer_roi", ""),
        "default_popup_timer_roi": settings.get("default_popup_timer_roi", ""),
        "worker_id": worker_id,
        "device_id": device_id,
        "scan_rois": selected["scan_rois"],
        "viewer_roi": selected["viewer_roi"],
        "popup_timer_roi": selected["popup_timer_roi"],
        "roi_source": selected["roi_source"],
        "workers": settings.get("workers", {}),
        "devices": settings.get("devices", {}),
    })


@bp.route("/scan-settings/capture-preview", methods=["POST"])
def capture_scan_preview():
    worker_id = (request.form.get("worker_id") or "").strip()
    device_id = (request.form.get("device_id") or "").strip()
    key = worker_id or device_id or "default"
    capture_preview(key, device_id=device_id or None)
    return redirect("/scan-settings")


@bp.route("/scan-settings/preview-image/<key>")
def scan_preview_image(key):
    path = preview_path(safe_name(key))
    if not path.exists():
        return ("not found", 404)
    return send_file(path.resolve(), mimetype="image/png")


@bp.route("/api/new-collector-settings", methods=["GET", "POST"])
def api_new_collector_settings():
    if request.method == "POST":
        data = request.json or {}
        set_default_country(
            data.get("default_country_code"),
            data.get("default_country_name"),
        )

    settings = load_new_collector_settings()
    return jsonify({"ok": True, **settings})


@bp.route("/api/group-scan-settings", methods=["GET", "POST"])
def api_group_scan_settings():
    if request.method == "POST":
        data = request.json or {}
        set_enabled_groups(data.get("enabled_groups") or [])
    return jsonify({"ok": True, "enabled_groups": get_enabled_groups(), "available_groups": SCAN_GROUPS})


@bp.route("/api/time-settings", methods=["GET", "POST"])
def api_time_settings():
    if request.method == "POST":
        data = request.json or {}
        set_utc_offset(data.get("utc_offset_hours"))

    settings = load_time_settings()
    offset = settings.get("utc_offset_hours")
    return jsonify({
        "ok": True,
        "utc_offset_hours": offset,
        "timezone_label": timezone_label(offset),
    })


@bp.route("/time-settings", methods=["GET", "POST"])
def time_settings_page():
    lang = get_ui_language()
    if request.method == "POST":
        set_utc_offset(request.form.get("utc_offset_hours"))
        return redirect("/time-settings")

    offset = get_utc_offset()
    content = f"""
    <div class="grid">
      <div class="card pad span-12"><div class="note">{tr("timezone_note", lang)}</div></div>
      <div class="card span-12">
        <div class="card-head"><div><h2>{tr("timezone_section", lang)}</h2><small>{tr("timezone_hint", lang)}</small></div><div class="lang-pills"><span class="pill">{tr("current_timezone", lang, value=escape(timezone_label(offset)))}</span></div></div>
        <div class="card pad">
          <form method="post" class="form-row" data-ajax>
            <select class="btn" name="utc_offset_hours">{timezone_options(offset)}</select>
            <button class="btn primary" type="submit">{tr("save", lang)}</button>
          </form>
        </div>
      </div>
    </div>
    """
    return page_shell(tr("timezone_settings_title", lang), tr("timezone_settings_subtitle", lang), active="time", content=content, lang=lang)


@bp.route("/new-collector-settings", methods=["GET", "POST"])
def new_collector_settings_page():
    if request.method == "POST":
        set_default_country(
            request.form.get("default_country_code"),
            request.form.get("default_country_name"),
        )
        return redirect("/new-collector-settings")

    settings = load_new_collector_settings()
    default_country_code = settings.get("default_country_code", "")
    default_country_name = settings.get("default_country_name", "")
    country_label = " ".join([x for x in [default_country_code, default_country_name] if x]) or "Not set"

    content = f"""
    <div class="grid">
      <div class="card pad span-12"><div class="note">This country is used by new_id_collector when a line in data/new_links.txt does not include its own country. A line can still override it, for example: https://www.tiktok.com/@abc/live|VN|Vietnam</div></div>
      <div class="card span-12">
        <div class="card-head"><div><h2>New ID Collector Country</h2><small>Default country for newly discovered usernames</small></div><div class="lang-pills"><span class="pill">Current: {escape(country_label)}</span></div></div>
        <div class="card pad">
          <form method="post" class="roi-editor" data-ajax>
            <label class="roi-field">
              <span class="roi-label">Country code</span>
              <input class="btn" style="max-width:220px;text-align:left" name="default_country_code" value="{escape(default_country_code)}" placeholder="VN">
            </label>
            <label class="roi-field">
              <span class="roi-label">Country name</span>
              <input class="btn" style="max-width:360px;text-align:left" name="default_country_name" value="{escape(default_country_name)}" placeholder="Vietnam">
            </label>
            <div class="roi-actions"><button class="btn primary" type="submit">Save</button></div>
          </form>
        </div>
      </div>
    </div>
    """
    return page_shell("New ID Collector Settings", "Default country for new TikTok IDs", active="collector", content=content)


@bp.route("/live-collector/start", methods=["POST"])
def live_collector_start():
    result = live_crawler_runner.start(
        seed=request.form.get("seed"),
        device=request.form.get("device"),
        max_rooms=request.form.get("max_rooms"),
        mode=request.form.get("mode"),
    )
    if request.headers.get("X-Requested-With") == "fetch" or request.args.get("json"):
        return jsonify(result)
    return redirect("/live-collector")


@bp.route("/live-collector/stop", methods=["POST"])
def live_collector_stop():
    result = live_crawler_runner.stop()
    if request.headers.get("X-Requested-With") == "fetch" or request.args.get("json"):
        return jsonify(result)
    return redirect("/live-collector")


@bp.route("/live-collector")
def live_collector_page():
    state = live_crawler_runner.status()
    running = bool(state.get("running"))
    devices = [d["device_id"] for d in list_adb_devices_with_size()]

    device_options = ['<option value="">Thiết bị mặc định (ANDROID_DEVICE_ID)</option>']
    for d in devices:
        sel = "selected" if d == state.get("device") else ""
        device_options.append(f'<option value="{escape(d)}" {sel}>{escape(d)}</option>')
    device_select = f'<select class="btn" name="device">{"".join(device_options)}</select>'

    cur_mode = state.get("mode") or "daily_ranking"
    mode_options = "".join(
        f'<option value="{m}" {"selected" if m == cur_mode else ""}>{label}</option>'
        for m, label in (("daily_ranking", "Bảng xếp hạng hằng ngày (cần seed)"), ("feed", "LIVE feed (không cần seed)"))
    )
    mode_select = f'<select class="btn" name="mode" id="lc-mode">{mode_options}</select>'
    if 'value="popular"' not in mode_options:
        popular_selected = "selected" if cur_mode == "popular" else ""
        mode_select = mode_select.replace(
            "</select>",
            f'<option value="popular" {popular_selected}>LIVE Thinh hanh / Popular (can seed)</option></select>',
        )

    status_line = (
        f'{status_badge("RUNNING")} <span class="muted">Đang thu: mode={escape(str(state.get("mode") or "-"))}'
        f' seed={escape(str(state.get("seed") or "-"))} device={escape(str(state.get("device") or "default"))}'
        f' max_rooms={escape(str(state.get("max_rooms") or "-"))} (từ {escape(str(state.get("started_at") or "-"))})</span>'
        if running else
        f'{status_badge("IDLE")} <span class="muted">Không có phiên nào đang chạy.</span>'
    )

    db = SessionLocal()
    try:
        today_start = utc_now().replace(hour=0, minute=0, second=0, microsecond=0)
        counts = dict(
            db.query(AccountDiscoveryLog.source, func.count(AccountDiscoveryLog.id))
            .filter(AccountDiscoveryLog.created_at >= today_start)
            .group_by(AccountDiscoveryLog.source)
            .all()
        )
        recent = (
            db.query(AccountDiscoveryLog)
            .filter(AccountDiscoveryLog.source.in_(["feed", "daily_ranking", "popular"]))
            .order_by(AccountDiscoveryLog.created_at.desc())
            .limit(40)
            .all()
        )
        rows = []
        for r in recent:
            inserted = "new" if int(r.inserted_to_accounts or 0) == 1 else "exists"
            rows.append(
                f"<tr><td>{fmt_dt(r.created_at)}</td><td class='username'>@{escape(r.username)}</td>"
                f"<td>{status_badge(r.source or '-')}</td><td>{status_badge(inserted)}</td>"
                f"<td>{escape(r.device_id or '-')}</td><td>{escape((r.raw_text or '-')[:60])}</td></tr>"
            )
    finally:
        db.close()

    feed_today = counts.get("feed", 0)
    rank_today = counts.get("daily_ranking", 0)
    popular_today = counts.get("popular", 0)
    stop_btn = (
        '<form method="post" action="/live-collector/stop" class="form-row" style="display:inline">'
        '<button class="btn danger" type="submit">Dừng phiên</button></form>' if running else ""
    )

    content = f"""
    <div class="grid">
      <div class="card pad span-12"><div class="note">Nhập một seed đang LIVE (ví dụ <b>userA</b>) rồi bấm Bắt đầu: công cụ vào live của họ, mở Bảng xếp hạng hằng ngày và thu username. Hoặc chọn chế độ <b>LIVE feed</b> để lướt feed lấy ID (không cần seed). <b>Không</b> chạy trên thiết bị đang được worker quét.</div></div>

      <div class="card kpi blue span-3"><div class="label">Feed hôm nay</div><div class="value">{feed_today}</div><div class="hint">source=feed</div></div>
      <div class="card kpi purple span-3"><div class="label">Ranking hôm nay</div><div class="value">{rank_today}</div><div class="hint">source=daily_ranking</div></div>
      <div class="card pad span-6"><div class="note"><b>Trạng thái:</b><br>{status_line} {stop_btn}</div></div>

      <div class="card span-12">
        <div class="card-head"><div><h2>Bắt đầu thu ID</h2><small>Chọn chế độ, seed và thiết bị</small></div></div>
        <div class="card pad">
          <form method="post" action="/live-collector/start" class="form-row">
            <label class="roi-field"><span class="roi-label">Chế độ</span>{mode_select}</label>
            <label class="roi-field"><span class="roi-label">Seed username</span>
              <input class="btn" style="min-width:220px;text-align:left" name="seed" value="{escape(str(state.get('seed') or ''))}" placeholder="userA (cho daily_ranking)"></label>
            <label class="roi-field"><span class="roi-label">Thiết bị</span>{device_select}</label>
            <label class="roi-field"><span class="roi-label">Số ID tối đa</span>
              <input class="btn" style="max-width:110px;text-align:left" name="max_rooms" value="{escape(str(state.get('max_rooms') or 20))}"></label>
            <div class="roi-actions"><button class="btn primary" type="submit" {"disabled" if running else ""}>Bắt đầu thu</button></div>
          </form>
          <div class="muted" style="margin-top:8px">Trang tự làm mới mỗi vài giây để cập nhật kết quả.</div>
        </div>
      </div>

      <div class="card span-12"><div class="card-head"><div><h2>ID vừa thu (feed + ranking)</h2><small>40 bản ghi mới nhất</small></div></div>
        <div class="table-wrap"><table><tr><th>Thời gian</th><th>User</th><th>Nguồn</th><th>Kết quả</th><th>Thiết bị</th><th>Ghi chú</th></tr>
        {''.join(rows) if rows else '<tr><td colspan="6" class="muted">Chưa có ID nào.</td></tr>'}</table></div></div>
    </div>
    <script>
      (function(){{
        var seed = document.querySelector('input[name=seed]');
        var mode = document.getElementById('lc-mode');
        function sync(){{ if(seed && mode) seed.placeholder = mode.value === 'daily_ranking' ? 'userA (bắt buộc)' : '(không cần cho feed)'; }}
        if(mode) mode.addEventListener('change', sync); sync();
      }})();
    </script>
    """
    return page_shell("Thu ID LIVE", "Thu username mới từ LIVE feed / Bảng xếp hạng", active="collector", content=content, auto_refresh=running)


@bp.route("/group-scan-settings", methods=["GET", "POST"])
def group_scan_settings_page():
    if request.method == "POST":
        set_enabled_groups(request.form.getlist("enabled_groups"))
        return redirect("/group-scan-settings")

    enabled = set(get_enabled_groups())
    checks = []
    for group in SCAN_GROUPS:
        checked = "checked" if group in enabled else ""
        checks.append(f'<label class="check-card"><input type="checkbox" name="enabled_groups" value="{group}" {checked}> Group {group}</label>')

    content = f"""
    <div class="grid">
      <div class="card pad span-12"><div class="note">Worker only picks jobs from enabled groups. If you turn off a group, its accounts stay in database but are skipped until you enable it again.</div></div>
      <div class="card span-12">
        <div class="card-head"><div><h2>Scan Groups</h2><small>Choose which S/A/B/C/D groups are allowed to scan</small></div><div class="lang-pills"><span class="pill">Enabled: {escape(', '.join(get_enabled_groups()))}</span></div></div>
        <div class="card pad">
          <form method="post" data-ajax>
            <div class="form-row">{''.join(checks)}</div>
            <br>
            <button class="btn primary" type="submit">Save</button>
          </form>
        </div>
      </div>
    </div>
    """
    return page_shell("Scan Group Settings", "Enable or disable scanning by group", active="groups", content=content)


@bp.route("/scan-settings", methods=["GET", "POST"])
def scan_settings_page():
    lang = get_ui_language()
    db = SessionLocal()
    try:
        if request.method == "POST":
            action = request.form.get("action", "")
            if action == "save_default":
                set_default_scan_rois(request.form.get("default_scan_rois", ""))
                set_default_viewer_roi(request.form.get("default_viewer_roi", ""))
                set_default_popup_timer_roi(request.form.get("default_popup_timer_roi", ""))
            elif action == "save_worker":
                worker_id = request.form.get("worker_id", "").strip()
                if worker_id:
                    set_worker_scan_settings(
                        worker_id,
                        scan_rois=request.form.get("worker_scan_rois", ""),
                        viewer_roi=request.form.get("worker_viewer_roi", ""),
                        popup_timer_roi=request.form.get("worker_popup_timer_roi", ""),
                    )
            elif action == "remove_worker":
                worker_id = request.form.get("worker_id", "").strip()
                if worker_id:
                    remove_worker_scan_override(worker_id)
            return redirect("/scan-settings")

        workers = db.query(Worker).order_by(Worker.worker_id).all()
        settings = load_scan_settings()
        default_rois = settings.get("default_scan_rois", "")
        default_viewer_roi = settings.get("default_viewer_roi", "")
        default_popup_timer_roi = settings.get("default_popup_timer_roi", "")
        adb_devices = list_adb_devices_with_size()

        def preview_block(key="default", worker_id=""):
            info = preview_info(key)
            bg_attrs = ""
            if info:
                bg_attrs = (
                    f' data-bg-src="{escape(info["url"])}"'
                    f' data-bg-width="{escape(str(info.get("width") or ""))}"'
                    f' data-bg-height="{escape(str(info.get("height") or ""))}"'
                )
            width_value = info.get("width") if info and info.get("width") else 720
            height_value = info.get("height") if info and info.get("height") else 1280
            device_options = ['<option value="">ADB default</option>']
            for device in adb_devices:
                device_id = device["device_id"]
                size = device.get("size")
                size_label = f" - {size[0]}x{size[1]}" if size else ""
                size_attrs = f' data-width="{size[0]}" data-height="{size[1]}"' if size else ""
                selected = "selected" if device_id == worker_id else ""
                device_options.append(f'<option value="{escape(device_id)}" {selected}{size_attrs}>{escape(device_id + size_label)}</option>')
            captured_text = "ADB screenshot" if info else "Screen model"
            return f"""
            <div class="roi-preview-wrap">
              <div class="roi-preview-title"><span>Preview</span><span class="muted">{captured_text}</span></div>
              <div class="roi-preview" data-roi-preview{bg_attrs}></div>
              <div class="roi-preview-controls">
                <select data-roi-preset>
                  <option value="720x1280">720x1280</option>
                  <option value="720x1600">720x1600</option>
                  <option value="1080x1920">1080x1920</option>
                  <option value="1080x2400">1080x2400</option>
                  <option value="1440x3200">1440x3200</option>
                </select>
                <input data-roi-width value="{escape(str(width_value))}" title="Screen width">
                <input data-roi-height value="{escape(str(height_value))}" title="Screen height">
                <select class="btn" name="device_id" data-adb-device>
                  {''.join(device_options)}
                </select>
                <button class="btn" type="submit" formaction="/scan-settings/capture-preview" formmethod="post" data-no-ajax>Chup man hinh</button>
              </div>
              <div class="roi-preview-note">Purple = chest/bag scan, blue = viewer, orange = countdown. Screenshot uses ADB screen size when available.</div>
            </div>
            """

        worker_cards = []
        if not workers:
            worker_cards.append(f'<div class="card pad"><div class="muted">{tr("no_workers_run_first", lang)}</div></div>')
        else:
            for w in workers:
                raw = get_scan_rois_for_worker(w.worker_id)
                viewer_roi = get_viewer_roi_for_worker(w.worker_id)
                popup_timer_roi = get_popup_timer_roi_for_worker(w.worker_id)
                has_override = w.worker_id in settings.get("workers", {})
                override_label = tr("custom", lang) if has_override else tr("default", lang)
                worker_cards.append(f"""
                <div class="worker-card">
                  <div class="worker-head">
                    <div class="worker-title">
                      <span class="username">{escape(w.worker_id)}</span>
                      {status_badge(w.status)}
                      {status_badge(override_label)}
                    </div>
                    <form method="post">
                      <input type="hidden" name="action" value="remove_worker">
                      <input type="hidden" name="worker_id" value="{escape(w.worker_id)}">
                      <button class="btn" type="submit">{tr("use_default", lang)}</button>
                    </form>
                  </div>
                  <form method="post" class="roi-editor" data-ajax>
                    <div class="roi-layout">
                      <div class="roi-fields">
                        <input type="hidden" name="action" value="save_worker">
                        <input type="hidden" name="worker_id" value="{escape(w.worker_id)}">
                        <label class="roi-field">
                          <span class="roi-label">{tr("chest", lang)}</span>
                        <textarea class="roi-input" name="worker_scan_rois">{escape(raw)}</textarea>
                      </label>
                      <label class="roi-field">
                        <span class="roi-label">{tr("viewer", lang)}</span>
                        <textarea class="roi-input" name="worker_viewer_roi">{escape(viewer_roi)}</textarea>
                      </label>
                        <label class="roi-field">
                          <span class="roi-label">Countdown</span>
                          <textarea class="roi-input" name="worker_popup_timer_roi">{escape(popup_timer_roi)}</textarea>
                        </label>
                        <div class="roi-actions"><button class="btn primary" type="submit">{tr("save", lang)}</button></div>
                      </div>
                      {preview_block(w.worker_id, w.worker_id)}
                    </div>
                  </form>
                </div>
                """)

        content = f"""
        <div class="grid">
          <div class="card pad span-12"><div class="note">{tr("scan_note", lang)}</div></div>
          <div class="card span-12">
            <div class="card-head"><div><h2>{tr("default_scan_roi", lang)}</h2><small>{tr("default_scan_roi_hint", lang)}</small></div></div>
            <div class="card pad">
              <form method="post" class="roi-editor" data-ajax>
                <input type="hidden" name="action" value="save_default">
                <div class="roi-layout">
                  <div class="roi-fields">
                    <label class="roi-field">
                      <span class="roi-label">{tr("chest", lang)}</span>
                      <textarea class="roi-input" name="default_scan_rois">{escape(default_rois)}</textarea>
                    </label>
                    <label class="roi-field">
                      <span class="roi-label">{tr("viewer", lang)}</span>
                      <textarea class="roi-input" name="default_viewer_roi">{escape(default_viewer_roi)}</textarea>
                    </label>
                    <label class="roi-field">
                      <span class="roi-label">Countdown</span>
                      <textarea class="roi-input" name="default_popup_timer_roi">{escape(default_popup_timer_roi)}</textarea>
                    </label>
                    <div class="roi-actions"><button class="btn primary" type="submit">{tr("save_default", lang)}</button></div>
                  </div>
                  {preview_block("default", "")}
                </div>
              </form>
                    </div>
          </div>
          <div class="card span-12">
            <div class="card-head"><div><h2>{tr("worker_scan_roi", lang)}</h2><small>{tr("worker_scan_roi_hint", lang)}</small></div></div>
            {''.join(worker_cards)}
          </div>
        </div>
        {ROI_PREVIEW_SCRIPT}
        """
        return page_shell(tr("scan_settings_title", lang), tr("scan_settings_subtitle", lang), active="scan", content=content, auto_refresh=False, lang=lang)
    finally:
        db.close()
