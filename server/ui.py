import json
from html import escape

from server.language_settings import AVAILABLE_LANGUAGES
from server.i18n import tr, get_ui_language
from server.time_utils import utc_now

ONLINE_TEXTS = {
    tr("online", "vi").lower(),
    tr("online", "en").lower(),
    tr("online", "th").lower(),
}
OFFLINE_TEXTS = {
    tr("offline", "vi").lower(),
    tr("offline", "en").lower(),
    tr("offline", "th").lower(),
}

STYLE = """
<style>
:root{
  --bg:#eef4fb;--panel:#fff;--text:#172033;--muted:#6b7a90;--line:#e1e8f0;
  --blue:#2563eb;--blue2:#1d4ed8;--green:#16a34a;--orange:#f59e0b;--purple:#7c3aed;
  --shadow:0 12px 30px rgba(31,44,71,.08);--radius:18px;
}
*{box-sizing:border-box}
body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif;color:var(--text);
  background:radial-gradient(circle at top left,rgba(37,99,235,.15),transparent 32%),
  radial-gradient(circle at top right,rgba(124,58,237,.13),transparent 28%),var(--bg);}
a{color:inherit;text-decoration:none}.wrap{max-width:1500px;margin:0 auto;padding:24px}
.topbar{display:flex;align-items:center;justify-content:space-between;gap:16px;margin-bottom:22px}
.brand{display:flex;align-items:center;gap:14px}.logo{width:58px;height:52px;border-radius:16px;background:linear-gradient(135deg,#2563eb,#7c3aed);color:#fff;display:flex;align-items:center;justify-content:center;font-size:18px;font-weight:900;box-shadow:var(--shadow);overflow:hidden;text-align:center;line-height:1.05}
.title h1{font-size:28px;line-height:1.1;margin:0}.title p{margin:6px 0 0;color:var(--muted);font-size:14px}
.actions{display:flex;gap:10px;flex-wrap:wrap;justify-content:flex-end}
.btn{border:1px solid var(--line);background:#fff;color:var(--text);border-radius:12px;padding:10px 14px;font-weight:800;font-size:14px;cursor:pointer;display:inline-flex;align-items:center;gap:8px;box-shadow:0 4px 14px rgba(31,44,71,.05)}
.btn.primary{background:linear-gradient(135deg,#2563eb,#1d4ed8);color:#fff;border-color:transparent}.btn.danger{background:linear-gradient(135deg,#ef4444,#b91c1c);color:#fff;border-color:transparent}.btn:hover{transform:translateY(-1px)}
.grid{display:grid;grid-template-columns:repeat(12,1fr);gap:16px}.card{background:rgba(255,255,255,.92);border:1px solid rgba(225,232,240,.9);border-radius:var(--radius);box-shadow:var(--shadow);overflow:hidden}.card.pad{padding:18px}
.card-head{padding:16px 18px;display:flex;align-items:center;justify-content:space-between;gap:12px;border-bottom:1px solid var(--line);background:linear-gradient(180deg,#fff,#fbfdff)}
.card-head h2{margin:0;font-size:17px}.card-head small{color:var(--muted)}
.kpi{grid-column:span 3;padding:18px}.kpi .label{color:var(--muted);font-size:13px;font-weight:800;text-transform:uppercase;letter-spacing:.04em}.kpi .value{font-size:30px;font-weight:900;margin-top:8px}.kpi .hint{font-size:13px;color:var(--muted);margin-top:6px}
.kpi.blue{border-top:4px solid var(--blue)}.kpi.green{border-top:4px solid var(--green)}.kpi.orange{border-top:4px solid var(--orange)}.kpi.purple{border-top:4px solid var(--purple)}
.span-3{grid-column:span 3}.span-5{grid-column:span 5}.span-6{grid-column:span 6}.span-7{grid-column:span 7}.span-12{grid-column:span 12}.table-wrap{overflow:auto;max-height:460px;scrollbar-gutter:stable;border-bottom-left-radius:var(--radius);border-bottom-right-radius:var(--radius)}
table{width:100%;border-collapse:separate;border-spacing:0}th{text-align:left;font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:#64748b;background:#f8fbff;padding:12px 14px;border-bottom:1px solid var(--line);white-space:nowrap;position:sticky;top:0;z-index:2}td{padding:12px 14px;border-bottom:1px solid #edf2f7;font-size:14px;white-space:nowrap}tr:hover td{background:#fbfdff}
.badge{display:inline-flex;align-items:center;gap:6px;padding:5px 9px;border-radius:999px;font-size:12px;font-weight:900}
.b-idle{background:#eef2ff;color:#3730a3}.b-running{background:#dcfce7;color:#166534}.b-error{background:#fee2e2;color:#991b1b}.b-warn{background:#fef3c7;color:#92400e}.b-info{background:#dbeafe;color:#1e40af}.b-muted{background:#f1f5f9;color:#475569}.b-ready{background:#dcfce7;color:#166534}.b-chest{background:#ede9fe;color:#5b21b6}
.username{font-weight:900;color:#0f172a}.muted{color:var(--muted)}.note{padding:14px 16px;border-radius:16px;background:linear-gradient(135deg,#eff6ff,#f5f3ff);border:1px solid #dbeafe;color:#334155}
.lang-pills,.form-row{display:flex;flex-wrap:wrap;gap:10px;align-items:center}.pill{display:inline-flex;align-items:center;gap:7px;padding:8px 11px;border-radius:999px;background:#f8fafc;border:1px solid var(--line);font-weight:900;font-size:13px}
.check-card{display:inline-flex;align-items:center;gap:8px;border:1px solid var(--line);background:#fff;border-radius:14px;padding:10px 12px;font-weight:800}.check-card input{width:16px;height:16px}.footer-space{height:30px}
textarea.roi-input{width:100%;min-height:74px;border:1px solid var(--line);border-radius:12px;padding:10px 12px;font:13px Consolas,monospace;color:var(--text);background:#fff;resize:vertical;box-shadow:inset 0 1px 2px rgba(15,23,42,.03)}
.roi-editor{display:grid;gap:14px}
.roi-layout{display:grid;grid-template-columns:minmax(360px,1fr) 310px;gap:20px;align-items:start}
.roi-fields{display:grid;gap:12px}
.roi-field{display:grid;grid-template-columns:108px minmax(240px,1fr);gap:12px;align-items:start}
.roi-label{color:var(--muted);font-weight:900;padding-top:10px}
.roi-editor .roi-input{width:100%;min-height:62px}
.roi-actions{display:flex;justify-content:flex-end;gap:10px}
.roi-preview-wrap{border:1px solid var(--line);border-radius:16px;background:linear-gradient(180deg,#f8fbff,#fff);padding:14px;position:sticky;top:16px}
.roi-preview-title{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:10px;font-weight:900;color:#334155}
.roi-preview{position:relative;width:220px;max-width:100%;margin:0 auto;aspect-ratio:9/16;border:1px solid #334155;border-radius:18px;background:linear-gradient(180deg,#0f172a,#1e293b);overflow:hidden;box-shadow:inset 0 0 0 7px rgba(255,255,255,.06),0 14px 26px rgba(15,23,42,.18)}
.roi-box{position:absolute;border:2px solid #a78bfa;background:rgba(167,139,250,.18);border-radius:7px;color:#fff;font-size:10px;font-weight:900;padding:2px 4px;overflow:hidden;white-space:nowrap;text-shadow:0 1px 2px rgba(0,0,0,.45)}
.roi-box.viewer{border-color:#38bdf8;background:rgba(56,189,248,.18)}
.roi-box.timer{border-color:#f59e0b;background:rgba(245,158,11,.2)}
.roi-preview-note{font-size:12px;color:var(--muted);margin-top:8px;max-width:260px}
.roi-preview-controls{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0;align-items:center}
.roi-preview-controls input,.roi-preview-controls select{border:1px solid var(--line);border-radius:10px;padding:7px 8px;font:12px Consolas,monospace;background:#fff;color:var(--text)}
.roi-preview-controls input{width:78px}
.worker-card{border-top:1px solid var(--line);padding:16px 18px}
.worker-card:first-child{border-top:0}
.worker-head{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:14px}
.worker-title{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.worker-title .username{font-size:15px}
.override-cell form{display:flex;justify-content:flex-end}
.toast{position:fixed;right:18px;bottom:18px;z-index:50;background:#0f172a;color:#fff;border-radius:12px;padding:11px 14px;font-weight:900;box-shadow:var(--shadow);opacity:0;transform:translateY(8px);transition:.18s ease}
.toast.show{opacity:1;transform:translateY(0)}
@media(max-width:1100px){.kpi,.span-3,.span-5,.span-6,.span-7{grid-column:span 12}.topbar{align-items:flex-start;flex-direction:column}.actions{justify-content:flex-start}}
@media(max-width:900px){.roi-layout{grid-template-columns:1fr}.roi-preview-wrap{position:static}.roi-preview{width:200px}}
@media(max-width:760px){.roi-editor{min-width:0}.roi-field{grid-template-columns:1fr}.roi-label{padding-top:0}.roi-actions,.worker-head{justify-content:flex-start}.worker-head{align-items:flex-start;flex-direction:column}td{white-space:normal}}
</style>
"""

AUTO_REFRESH_SCRIPT = """
<script>
(function(){
  var refreshMs = 10000;
  var dirty = false;
  document.addEventListener("input", function(){ dirty = true; }, true);
  document.addEventListener("change", function(){ dirty = true; }, true);
  window.setInterval(function(){
    var active = document.activeElement;
    var editing = active && ["INPUT","SELECT","TEXTAREA","BUTTON"].indexOf(active.tagName) >= 0;
    if (dirty || editing) return;
    fetch(window.location.href, {cache: "no-store"})
      .then(function(response){ return response.text(); })
      .then(function(html){
        var parser = new DOMParser();
        var doc = parser.parseFromString(html, "text/html");
        var nextWrap = doc.querySelector(".wrap");
        var currentWrap = document.querySelector(".wrap");
        if (nextWrap && currentWrap) {
          currentWrap.innerHTML = nextWrap.innerHTML;
          document.title = doc.title;
        }
      })
      .catch(function(){});
  }, refreshMs);
})();
</script>
"""

AJAX_FORM_SCRIPT = """
<script>
(function(){
  function toast(message, ok){
    var el = document.querySelector(".toast");
    if (!el) {
      el = document.createElement("div");
      el.className = "toast";
      document.body.appendChild(el);
    }
    el.textContent = message || (ok ? "Saved" : "Error");
    el.style.background = ok ? "#0f172a" : "#991b1b";
    el.classList.add("show");
    window.clearTimeout(el._timer);
    el._timer = window.setTimeout(function(){ el.classList.remove("show"); }, 1800);
  }
  document.addEventListener("submit", function(event){
    var form = event.target;
    if (!form || !form.matches("form[data-ajax]")) return;
    var submitter = event.submitter;
    if (submitter && submitter.matches("[data-no-ajax]")) return;
    event.preventDefault();
    var button = submitter || form.querySelector("button[type='submit']");
    var oldText = button ? button.textContent : "";
    if (button) {
      button.disabled = true;
      button.textContent = "Saving...";
    }
    var action = (submitter && submitter.getAttribute("formaction")) || form.getAttribute("action") || window.location.href;
    var method = (submitter && submitter.getAttribute("formmethod")) || form.getAttribute("method") || "post";
    fetch(action, {
      method: method.toUpperCase(),
      body: new FormData(form),
      headers: {"X-Requested-With": "fetch"},
      cache: "no-store"
    }).then(function(response){
      if (!response.ok) throw new Error("save failed");
      toast("Da luu", true);
    }).catch(function(){
      toast("Luu loi", false);
    }).finally(function(){
      if (button) {
        button.disabled = false;
        button.textContent = oldText;
      }
    });
  }, true);
})();
</script>
"""


def page_shell(title, subtitle, active="dashboard", content="", auto_refresh=True, lang=None):
    lang = lang or get_ui_language()
    nav_dashboard = "primary" if active == "dashboard" else ""
    nav_lang = "primary" if active == "language" else ""
    nav_scan = "primary" if active == "scan" else ""
    nav_time = "primary" if active == "time" else ""
    nav_collector = "primary" if active == "collector" else ""
    nav_groups = "primary" if active == "groups" else ""
    refresh_script = AUTO_REFRESH_SCRIPT if auto_refresh else ""
    return f"""<!doctype html><html lang="{escape(lang)}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{escape(title)}</title>{STYLE}</head>
<body><div class="wrap"><div class="topbar"><div class="brand"><div class="logo">{escape(tr("app_logo", lang))}</div><div class="title"><h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div></div>
<div class="actions"><a class="btn {nav_dashboard}" href="/dashboard">{escape(tr("nav_dashboard", lang))}</a><a class="btn {nav_lang}" href="/language-settings">{escape(tr("nav_language", lang))}</a><a class="btn {nav_scan}" href="/scan-settings">{escape(tr("nav_scan", lang))}</a><a class="btn {nav_groups}" href="/group-scan-settings">{escape(tr("nav_groups", lang))}</a><a class="btn {nav_collector}" href="/live-collector">{escape(tr("nav_collector", lang))}</a><a class="btn {nav_time}" href="/time-settings">{escape(tr("nav_time", lang))}</a><a class="btn" href="/api/language-settings" target="_blank">{escape(tr("api", lang))}</a></div></div>
{content}<div class="footer-space"></div></div>{AJAX_FORM_SCRIPT}{refresh_script}</body></html>"""


def status_badge(value):
    raw = str(value or "")
    upper = raw.upper()
    raw_lower = raw.lower()
    if "RUNNING" in upper or raw_lower in ONLINE_TEXTS:
        cls = "b-running"
    elif "ERROR" in upper or "FAILED" in upper or raw_lower in OFFLINE_TEXTS:
        cls = "b-error"
    elif "READY" in upper or "ALERT" in upper:
        cls = "b-ready"
    elif "CHEST" in upper:
        cls = "b-chest"
    elif "NOT_LIVE" in upper or "NO_CHEST" in upper:
        cls = "b-warn"
    elif "IDLE" in upper:
        cls = "b-idle"
    elif not raw:
        cls, raw = "b-muted", "-"
    else:
        cls = "b-info"
    return f'<span class="badge {cls}">{escape(raw)}</span>'


def fmt_percent(v, lang=None):
    lang = lang or get_ui_language()
    if v is None:
        return tr("cannot_read", lang)
    return f"{float(v):.2f}%"


def fmt_num(v, lang=None):
    lang = lang or get_ui_language()
    if v is None:
        return tr("cannot_read", lang)
    if isinstance(v, float):
        return f"{v:.2f}"
    return str(v)


def fmt_tasks(tasks_raw, task_text=None, comment_text=None, lang=None):
    lang = lang or get_ui_language()
    labels = []
    if tasks_raw:
        try:
            tasks = json.loads(tasks_raw) if isinstance(tasks_raw, str) else tasks_raw
        except Exception:
            tasks = []
        for task in tasks or []:
            label = task.get("label") or task.get("type") or ""
            value = task.get("value")
            if value:
                label = f"{label}: {value}"
            if label:
                labels.append(label)
    if not labels and comment_text:
        labels.append(f"{tr('comment', lang)}: {comment_text}")
    if task_text:
        for line in str(task_text).splitlines():
            line = line.strip()
            if line and line not in labels:
                labels.append(line)
    return "; ".join(labels) if labels else "-"


def fmt_countdown(seconds, lang=None):
    lang = lang or get_ui_language()
    if seconds is None:
        return tr("cannot_read", lang)
    seconds = int(seconds)
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def fmt_dt(dt):
    if not dt:
        return "-"
    try:
        return dt.strftime("%H:%M:%S %d/%m")
    except Exception:
        return str(dt)


def fmt_delta(dt, lang=None):
    lang = lang or get_ui_language()
    if not dt:
        return "-"
    diff = (dt - utc_now()).total_seconds()
    if diff <= 0:
        return tr("due", lang)
    if diff < 60:
        return f"{int(diff)}s"
    if diff < 3600:
        return f"{int(diff//60)}m {int(diff%60)}s"
    return f"{int(diff//3600)}h {int((diff%3600)//60)}m"


def lang_labels(codes):
    return ", ".join([AVAILABLE_LANGUAGES.get(c, c) for c in codes or []])
