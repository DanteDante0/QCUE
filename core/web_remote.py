"""Zero-dependency local-network Web Remote HTTP server for QCue."""

from __future__ import annotations

import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

from core.engine import CueEngine
from core.show_model import CueState


def get_local_ip() -> str:
    """Return the machine's primary LAN IPv4 address (best effort)."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("8.8.8.8", 80))
            return str(sock.getsockname()[0])
        finally:
            sock.close()
    except OSError:
        return "127.0.0.1"


_INDEX_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
<title>QCue Web Remote</title>
<style>
  :root {
    --bg: #14171c;
    --panel: #1d222a;
    --border: #2e3642;
    --text: #e8eef8;
    --muted: #8b95a5;
    --go: #1f8a4c;
    --go-hover: #26a35a;
    --stop: #b83232;
    --stop-hover: #d13d3d;
    --pause: #c4841d;
    --pause-hover: #db9627;
    --standby: #263b5e;
    --running: #1b4d32;
    --paused: #4f3a15;
    --accent: #5b8cff;
  }
  * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
  body {
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    display: flex;
    flex-direction: column;
    height: 100dvh;
    overflow: hidden;
  }
  header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 10px 14px;
    background: var(--panel);
    border-bottom: 1px solid var(--border);
  }
  header h1 {
    margin: 0;
    font-size: 16px;
    font-weight: 600;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .status-dot {
    width: 9px; height: 9px; border-radius: 50%;
    background: #3fb950; flex-shrink: 0;
  }
  .status-dot.weak { background: #e3a230; }
  .status-dot.offline { background: #f85149; }

  .transport {
    display: grid;
    grid-template-columns: 1.4fr 1fr 1fr;
    gap: 8px;
    padding: 10px 12px;
    background: var(--panel);
    border-bottom: 1px solid var(--border);
  }
  .btn {
    border: none;
    border-radius: 8px;
    color: #fff;
    font-size: 15px;
    font-weight: 700;
    padding: 14px 10px;
    cursor: pointer;
    letter-spacing: 0.3px;
  }
  .btn:active { transform: scale(0.98); }
  .btn-go { background: var(--go); }
  .btn-go:hover { background: var(--go-hover); }
  .btn-pause { background: var(--pause); }
  .btn-pause:hover { background: var(--pause-hover); }
  .btn-stop { background: var(--stop); }
  .btn-stop:hover { background: var(--stop-hover); }

  main {
    flex: 1;
    overflow-y: auto;
    padding: 10px 12px 24px;
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .section {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 8px;
    overflow: hidden;
  }
  .section-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 10px 12px;
    font-size: 13px;
    font-weight: 600;
    color: var(--muted);
    text-transform: uppercase;
    letter-spacing: 0.5px;
    cursor: pointer;
    user-select: none;
    border-bottom: 1px solid var(--border);
  }
  .section-header.collapsed { border-bottom: none; }
  .section-body.hidden { display: none; }

  .cards-grid {
    display: grid;
    gap: 8px;
    padding: 10px;
  }
  .card-btn {
    aspect-ratio: 1 / 1;
    width: 100%;
    min-height: 32px;
    padding: 3px 4px;
    border-radius: 6px;
    border: 1px solid #4c6ea8;
    background: #2c3545;
    color: var(--text);
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    text-align: center;
    overflow: hidden;
    line-height: 1.15;
  }
  .card-label {
    display: block;
    width: 100%;
    max-height: 100%;
    white-space: pre-line;
    overflow-wrap: anywhere;
    word-break: break-word;
  }
  .card-btn.empty {
    background: #1a1e24;
    border: 1px dashed #3a414c;
    color: #5d6673;
    cursor: default;
  }
  .card-btn.running { background: var(--running); border-color: #3fb950; }
  .card-btn.paused { background: var(--paused); border-color: #e3a230; }
  .card-btn.missing { background: #3a2626; border-color: #8c4646; color: #f0b0b0; }

  .cue-list {
    display: flex;
    flex-direction: column;
  }
  .cue-row {
    display: grid;
    grid-template-columns: 56px 1fr auto;
    align-items: center;
    gap: 8px;
    padding: 11px 12px;
    border-bottom: 1px solid #262c36;
    cursor: pointer;
  }
  .cue-row:last-child { border-bottom: none; }
  .cue-row.standby { background: var(--standby); border-left: 4px solid var(--accent); padding-left: 8px; }
  .cue-row.running { background: var(--running); }
  .cue-row.paused { background: var(--paused); }
  .cue-num { font-weight: 700; font-size: 14px; color: #c7d4ea; }
  .cue-name { font-size: 14px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .cue-badge {
    font-size: 11px;
    padding: 2px 7px;
    border-radius: 10px;
    background: #2b323d;
    color: var(--muted);
    text-transform: uppercase;
  }
  .cue-row.running .cue-badge { background: #238636; color: #fff; }
  .cue-row.paused .cue-badge { background: #b57b1b; color: #fff; }
  .cue-row.standby .cue-badge { background: #385898; color: #fff; }
  .empty-msg { padding: 14px; text-align: center; color: var(--muted); font-size: 13px; }

  .offline-overlay {
    position: fixed;
    inset: 0;
    background: rgba(14, 17, 22, 0.9);
    backdrop-filter: blur(4px);
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 9999;
    padding: 20px;
  }
  .offline-overlay.hidden { display: none; }
  .offline-card {
    max-width: 380px;
    width: 100%;
    background: var(--panel);
    border: 2px solid #d13d3d;
    border-radius: 12px;
    padding: 22px 20px;
    text-align: center;
    box-shadow: 0 12px 36px rgba(0, 0, 0, 0.55);
  }
  .offline-card h2 {
    margin: 0 0 8px;
    font-size: 18px;
    color: #ff8080;
  }
  .offline-card p {
    margin: 0 0 12px;
    font-size: 13px;
    line-height: 1.45;
    color: var(--muted);
  }
  .offline-meta {
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 12px;
    color: var(--text);
    background: #14171c;
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 6px 10px;
    margin-bottom: 14px;
    word-break: break-all;
  }
  .btn-reconnect {
    width: 100%;
    background: #2f5fb8;
    padding: 11px 14px;
    font-size: 14px;
  }
  .btn-reconnect:hover { background: #3b71d6; }
  .btn:disabled, .card-btn:disabled { opacity: 0.45; cursor: not-allowed; }
</style>
</head>
<body>
  <div id="offlineOverlay" class="offline-overlay hidden" role="alertdialog" aria-modal="true">
    <div class="offline-card">
      <h2>Disconnected from QCue</h2>
      <p>QCue may be closed, the Web Remote port may have changed, or your device lost network connection. Triggers are blocked and will not queue while offline.</p>
      <div class="offline-meta" id="offlineMeta"></div>
      <button class="btn btn-reconnect" id="reconnectBtn">Reconnect Now</button>
    </div>
  </div>

  <header>
    <h1 id="showName">QCue Web Remote</h1>
    <div id="statusDot" class="status-dot" title="Connected"></div>
  </header>

  <div class="transport">
    <button class="btn btn-go" id="goBtn">GO</button>
    <button class="btn btn-pause" id="pauseBtn">Pause</button>
    <button class="btn btn-stop" id="stopBtn">Stop</button>
  </div>

  <main>
    <!-- Cue List (default open) -->
    <section class="section">
      <div class="section-header" id="cueToggle">
        <span>Cue List</span>
        <span id="cueArrow">▾</span>
      </div>
      <div class="section-body" id="cueBody">
        <div id="cueList" class="cue-list">
          <div class="empty-msg">Loading cues…</div>
        </div>
      </div>
    </section>

    <!-- Cards View (collapsible, starts collapsed) -->
    <section class="section">
      <div class="section-header collapsed" id="cardsToggle">
        <span>Cards</span>
        <span id="cardsArrow">▸</span>
      </div>
      <div class="section-body hidden" id="cardsBody">
        <div id="cardsGrid" class="cards-grid"></div>
      </div>
    </section>
  </main>

<script>
const $ = id => document.getElementById(id);

let isConnected = false;
let actionInFlight = false;
let refreshInFlight = false;
let consecutiveFailures = 0;
let lastOkAt = 0;
const DISCONNECT_FAIL_THRESHOLD = 3;
const DISCONNECT_GRACE_MS = 2000;

function setWeakSignal(reason) {
  const dot = $('statusDot');
  dot.classList.remove('offline');
  dot.classList.add('weak');
  dot.title = `Weak signal — retrying${reason ? ' (' + reason + ')' : ''}`;
}

function setConnected(connected, reason) {
  isConnected = connected;
  const dot = $('statusDot');
  dot.classList.remove('weak');
  dot.classList.toggle('offline', !connected);
  dot.title = connected ? 'Connected' : 'Disconnected';
  $('offlineOverlay').classList.toggle('hidden', connected);
  $('goBtn').disabled = !connected;
  $('pauseBtn').disabled = !connected;
  $('stopBtn').disabled = !connected;
  if (!connected) {
    $('offlineMeta').textContent = `${location.host}${reason ? ' — ' + reason : ''}`;
  }
}

function recordFailure(reason, forceImmediate = false) {
  consecutiveFailures += 1;
  const elapsed = lastOkAt ? (Date.now() - lastOkAt) : DISCONNECT_GRACE_MS;
  if (forceImmediate || (consecutiveFailures >= DISCONNECT_FAIL_THRESHOLD && elapsed >= DISCONNECT_GRACE_MS)) {
    setConnected(false, reason);
  } else {
    setWeakSignal(reason);
  }
}

function toggleSection(headerId, bodyId, arrowId, onExpand) {
  const h = $(headerId), b = $(bodyId), a = $(arrowId);
  h.addEventListener('click', () => {
    const hidden = b.classList.toggle('hidden');
    h.classList.toggle('collapsed', hidden);
    a.textContent = hidden ? '▸' : '▾';
    if (!hidden && onExpand) onExpand();
  });
}
toggleSection('cueToggle', 'cueBody', 'cueArrow');
toggleSection('cardsToggle', 'cardsBody', 'cardsArrow', () => {
  document.querySelectorAll('#cardsGrid .card-btn').forEach(btn => {
    const lbl = btn.querySelector('.card-label');
    if (lbl) fitCardText(btn, lbl);
  });
});

async function fetchWithTimeout(url, options, timeoutMs = 2000) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: ctrl.signal });
  } finally {
    clearTimeout(timer);
  }
}

async function post(path, body) {
  // Never queue or replay triggers when disconnected or while another trigger is in flight
  if (!isConnected || actionInFlight) return;
  actionInFlight = true;
  try {
    const res = await fetchWithTimeout(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: body ? JSON.stringify(body) : '{}',
    }, 2000);
    if (!res.ok) throw new Error(res.statusText || `HTTP ${res.status}`);
    await refresh();
  } catch (e) {
    recordFailure(e && e.name === 'AbortError' ? 'Request timed out' : 'Connection lost', true);
  } finally {
    actionInFlight = false;
  }
}

$('goBtn').addEventListener('click', () => post('/api/go'));
$('stopBtn').addEventListener('click', () => post('/api/stop'));
$('pauseBtn').addEventListener('click', () => post('/api/pause_resume'));
$('reconnectBtn').addEventListener('click', () => refresh());

function isLightHex(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex || '');
  if (!m) return false;
  const n = parseInt(m[1], 16);
  const r = (n >> 16) & 255, g = (n >> 8) & 255, b = n & 255;
  return (0.299 * r + 0.587 * g + 0.114 * b) > 155;
}

function fitCardText(btn, label) {
  let size = 13;
  label.style.fontSize = size + 'px';
  const maxW = btn.clientWidth - 6;
  const maxH = btn.clientHeight - 4;
  if (maxW <= 0 || maxH <= 0) return;
  while (size > 8 && (label.scrollHeight > maxH || label.scrollWidth > maxW)) {
    size -= 0.5;
    label.style.fontSize = size + 'px';
  }
}

function render(state) {
  $('showName').textContent = state.show_name || 'QCue Web Remote';
  $('pauseBtn').textContent = state.paused ? 'Resume' : 'Pause';

  // Cue list
  const cueList = $('cueList');
  cueList.innerHTML = '';
  if (!state.cues || !state.cues.length) {
    cueList.innerHTML = '<div class="empty-msg">No cues in show.</div>';
  } else {
    for (const c of state.cues) {
      const row = document.createElement('div');
      row.className = 'cue-row';
      if (c.state === 'running') row.classList.add('running');
      else if (c.state === 'paused') row.classList.add('paused');
      else if (c.is_standby) row.classList.add('standby');

      const num = document.createElement('div');
      num.className = 'cue-num';
      num.textContent = c.number ? `Q${c.number}` : '—';

      const name = document.createElement('div');
      name.className = 'cue-name';
      name.textContent = c.name || c.type;

      const badge = document.createElement('div');
      badge.className = 'cue-badge';
      if (c.state === 'running') badge.textContent = 'Running';
      else if (c.state === 'paused') badge.textContent = 'Paused';
      else if (c.is_standby) badge.textContent = 'Next';
      else badge.textContent = c.type;

      row.append(num, name, badge);
      row.addEventListener('click', () => post('/api/standby', { cue_id: c.id }));
      cueList.appendChild(row);
    }
  }

  // Cards grid
  const cards = state.cards || { rows: 3, cols: 4, slots: [] };
  const grid = $('cardsGrid');
  grid.style.gridTemplateColumns = `repeat(${Math.max(1, cards.cols || 4)}, minmax(0, 1fr))`;
  grid.innerHTML = '';
  const slotMap = new Map();
  for (const s of (cards.slots || [])) {
    slotMap.set(`${s.row},${s.col}`, s);
  }
  const rows = Math.max(1, cards.rows || 3);
  const cols = Math.max(1, cards.cols || 4);
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const s = slotMap.get(`${r},${c}`);
      const btn = document.createElement('button');
      btn.className = 'card-btn';
      const lbl = document.createElement('span');
      lbl.className = 'card-label';
      if (!s || !s.cue_number) {
        btn.classList.add('empty');
        lbl.textContent = '—';
        btn.disabled = true;
      } else {
        const title = s.label || s.cue_name || 'Missing Cue';
        lbl.textContent = `Q${s.cue_number}\n${title}`;
        if (!s.cue_id) {
          btn.classList.add('missing');
          btn.disabled = true;
        } else {
          if (s.color && /^#[0-9a-f]{6}$/i.test(s.color)) {
            btn.style.backgroundColor = s.color;
            btn.style.color = isLightHex(s.color) ? '#111111' : '#f2f5f9';
            btn.style.borderColor = s.color;
          }
          if (s.state === 'running') {
            btn.classList.add('running');
            btn.style.borderColor = '#3fb950';
            btn.style.borderWidth = '2px';
          } else if (s.state === 'paused') {
            btn.classList.add('paused');
            btn.style.borderColor = '#e3a230';
            btn.style.borderWidth = '2px';
          }
          btn.addEventListener('click', () => post('/api/trigger', { cue_id: s.cue_id }));
        }
      }
      btn.appendChild(lbl);
      grid.appendChild(btn);
      fitCardText(btn, lbl);
    }
  }
}

async function refresh() {
  if (refreshInFlight) return;
  refreshInFlight = true;
  try {
    const res = await fetchWithTimeout('/api/state', { cache: 'no-store' }, 2000);
    if (!res.ok) throw new Error(res.statusText || `HTTP ${res.status}`);
    const data = await res.json();
    consecutiveFailures = 0;
    lastOkAt = Date.now();
    setConnected(true);
    render(data);
  } catch (e) {
    recordFailure(e && e.name === 'AbortError' ? 'Timed out' : 'Unreachable');
  } finally {
    refreshInFlight = false;
  }
}

setWeakSignal('Connecting…');
refresh();
setInterval(refresh, 1000);
</script>
</body>
</html>
"""


class WebRemoteServer:
    """Background HTTP server exposing QCue transport, cue list, and cards to the LAN."""

    def __init__(self, engine: CueEngine, host: str = "0.0.0.0", port: int = 7777) -> None:
        self._engine = engine
        self.host = host
        self.port = port
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def is_running(self) -> bool:
        return self._httpd is not None

    @property
    def url(self) -> str:
        return f"http://{get_local_ip()}:{self.port}"

    def _build_state(self) -> dict[str, Any]:
        show = self._engine.show
        standby_id = self._engine.standby_cue_id
        by_number: dict[str, Any] = {}
        cues_out: list[dict[str, Any]] = []
        any_paused = False
        any_running = False

        for cue in show.cues:
            state = self._engine.get_state(cue.id)
            if state == CueState.PAUSED:
                any_paused = True
            elif state == CueState.RUNNING:
                any_running = True
            num = str(cue.number or "").strip()
            if num and num not in by_number:
                by_number[num] = (cue, state)
            cues_out.append(
                {
                    "id": cue.id,
                    "number": num,
                    "name": cue.name or "",
                    "type": str(getattr(cue, "type", "cue")),
                    "state": state.value.lower(),
                    "is_standby": cue.id == standby_id,
                }
            )

        cfg = show.cards_grid if isinstance(show.cards_grid, dict) else {}
        slots_out: list[dict[str, Any]] = []
        for slot in cfg.get("slots", []):
            try:
                num = str(slot.get("cue_number", "")).strip()
                match = by_number.get(num)
                slots_out.append(
                    {
                        "row": int(slot["row"]),
                        "col": int(slot["col"]),
                        "cue_number": num,
                        "label": str(slot.get("label", "")).strip(),
                        "color": str(slot.get("color", "")).strip(),
                        "cue_id": match[0].id if match else None,
                        "cue_name": match[0].name if match else "",
                        "state": match[1].value.lower() if match else "missing",
                    }
                )
            except (KeyError, TypeError, ValueError):
                continue

        return {
            "show_name": show.show_name,
            "standby_cue_id": standby_id,
            "paused": any_paused and not any_running,
            "cues": cues_out,
            "cards": {
                "rows": int(cfg.get("rows", 3)),
                "cols": int(cfg.get("cols", 4)),
                "slots": slots_out,
            },
        }

    def _toggle_pause_resume(self) -> None:
        active = list(self._engine.active_cue_ids())
        if not active:
            return
        states = {cid: self._engine.get_state(cid) for cid in active}
        has_running = any(st == CueState.RUNNING for st in states.values())
        if has_running:
            for cid, st in states.items():
                if st == CueState.RUNNING:
                    self._engine.pause_resume_cue(cid)
        else:
            for cid, st in states.items():
                if st == CueState.PAUSED:
                    self._engine.pause_resume_cue(cid)

    def start(self) -> str:
        if self._httpd is not None:
            return self.url

        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return  # Keep booth stdout quiet

            def _send_json(self, payload: dict[str, Any], code: int = 200) -> None:
                data = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _read_json(self) -> dict[str, Any]:
                length = int(self.headers.get("Content-Length", "0") or 0)
                if length <= 0:
                    return {}
                raw = self.rfile.read(length)
                try:
                    return json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    return {}

            def do_GET(self) -> None:  # noqa: N802
                path = urlparse(self.path).path
                if path in ("/", "/index.html"):
                    data = _INDEX_HTML.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                elif path == "/api/state":
                    self._send_json(server._build_state())
                else:
                    self._send_json({"error": "not_found"}, 404)

            def do_POST(self) -> None:  # noqa: N802
                path = urlparse(self.path).path
                body = self._read_json()
                if path == "/api/go":
                    server._engine.go()
                    self._send_json({"ok": True})
                elif path == "/api/stop":
                    server._engine.panic()
                    self._send_json({"ok": True})
                elif path == "/api/pause_resume":
                    server._toggle_pause_resume()
                    self._send_json({"ok": True})
                elif path == "/api/trigger":
                    cue_id = str(body.get("cue_id", "")).strip()
                    if cue_id:
                        server._engine.trigger_out_of_band(cue_id, source="web")
                    self._send_json({"ok": True})
                elif path == "/api/standby":
                    cue_id = str(body.get("cue_id", "")).strip()
                    if cue_id:
                        server._engine.set_standby(cue_id)
                    self._send_json({"ok": True})
                else:
                    self._send_json({"error": "not_found"}, 404)

        self._httpd = ThreadingHTTPServer((self.host, self.port), Handler)
        self.port = self._httpd.server_address[1]
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self.url

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
        self._thread = None
