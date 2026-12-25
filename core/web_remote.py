"""Zero-dependency local-network Web Remote HTTP server for QCue."""

from __future__ import annotations

import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

from core.engine import CueEngine
from core.show_model import CueState, GroupCue, default_control_points, effective_cue_duration_ms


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
    flex-shrink: 0;
  }
  .section-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 6px 14px;
    font-size: 14px;
    font-weight: 600;
    color: var(--muted);
    text-transform: uppercase;
    letter-spacing: 0.5px;
    cursor: pointer;
    user-select: none;
    border-bottom: 1px solid var(--border);
    min-height: 36px;
  }
  .section-header.collapsed { border-bottom: none; }
  .section-arrow {
    font-size: 26px;
    line-height: 1;
    color: #c7d4ea;
    padding: 0 4px;
    flex-shrink: 0;
  }
  .section-title-group {
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
  }
  .panel-drag-handle {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 28px;
    height: 28px;
    border-radius: 5px;
    color: #8f9bb0;
    font-size: 18px;
    line-height: 1;
    cursor: grab;
    touch-action: none;
    user-select: none;
    flex-shrink: 0;
  }
  .panel-drag-handle:hover {
    background: #232831;
    color: #e6ecf5;
  }
  .panel-drag-handle:active {
    cursor: grabbing;
  }
  .section.dragging {
    opacity: 0.88;
    border-color: #5b8cff;
    box-shadow: 0 6px 20px rgba(0, 0, 0, 0.45);
    position: relative;
    z-index: 10;
  }
  .section-body.hidden { display: none; }

  .cards-grid {
    display: grid;
    gap: 8px;
    padding: 10px;
  }
  .card-btn {
    width: 100%;
    min-height: 58px;
    max-height: 110px;
    aspect-ratio: 4 / 3;
    padding: 6px 8px;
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
    grid-template-columns: 56px 1fr auto auto 28px;
    align-items: center;
    gap: 8px;
    padding: 5px 12px;
    border-bottom: 1px solid #262c36;
    cursor: pointer;
  }
  .cue-stop-x {
    width: 24px;
    height: 24px;
    border: none;
    border-radius: 4px;
    background: transparent;
    color: #b8c2d0;
    font-size: 16px;
    font-weight: 700;
    line-height: 1;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 0;
  }
  .cue-stop-x:hover { background: #b83232; color: #fff; }
  .cue-stop-spacer { width: 24px; height: 24px; }
  .cue-row:last-child { border-bottom: none; }
  .cue-row.standby { background: var(--standby); border-left: 4px solid var(--accent); padding-left: 8px; }
  .cue-row.running { background: var(--running); }
  .cue-row.paused { background: var(--paused); }
  .cue-row.child { padding-left: 26px; border-left: 3px solid #3b5b6e; }
  .cue-row.child.standby { border-left: 4px solid var(--accent); padding-left: 25px; }
  .cue-row.group { background: #212732; }
  .group-toggle {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 28px;
    height: 28px;
    margin-right: 6px;
    border: 1px solid #3c4656;
    border-radius: 6px;
    background: #181c24;
    color: #c7d4ea;
    font-size: 16px;
    cursor: pointer;
    flex-shrink: 0;
    padding: 0;
    touch-action: manipulation;
  }
  .group-toggle:hover { background: #2b3444; border-color: var(--accent); }
  .cue-name-wrap { display: flex; align-items: center; min-width: 0; }
  .cue-num { font-weight: 700; font-size: 14px; color: #c7d4ea; }
  .cue-name { font-size: 14px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .cue-time {
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 12px;
    color: var(--muted);
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  .cue-row.running .cue-time { color: #9be9a8; }
  .cue-row.paused .cue-time { color: #f2cc60; }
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

  .map-toolbar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
    padding: 8px 10px;
    border-bottom: 1px solid var(--border);
  }
  .map-select {
    background: #14171c;
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 5px 8px;
    font-size: 13px;
    min-width: 140px;
    flex: 1;
  }
  .map-btn {
    background: #262c36;
    color: var(--text);
    border: 1px solid #3c4656;
    border-radius: 6px;
    padding: 5px 10px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    white-space: nowrap;
  }
  .map-btn:hover { background: #313946; }
  .map-btn.active { background: #1e5631; border-color: #50c878; color: #e6ece8; }
  .map-canvas-wrap {
    padding: 8px;
    background: #0a0c0f;
  }
  #mapCanvas {
    display: block;
    width: 100%;
    height: 300px;
    background: #040605;
    border: 1px solid #262c36;
    border-radius: 6px;
    touch-action: none;
    cursor: grab;
  }
  .map-hint {
    padding: 6px 10px 8px;
    font-size: 11px;
    color: var(--muted);
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }
  .map-dot-controls {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    padding: 0 10px 8px;
    font-size: 12px;
  }
  .map-dot-lbl { color: #9be9a8; font-weight: 700; white-space: nowrap; }
  .map-axis-group {
    display: inline-flex;
    align-items: center;
    gap: 4px;
  }
  .map-step-btn {
    width: 38px;
    height: 36px;
    border-radius: 6px;
    border: 1px solid #3c4656;
    background: #262c36;
    color: var(--text);
    font-size: 20px;
    font-weight: 700;
    line-height: 1;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 0;
    touch-action: manipulation;
  }
  .map-step-btn:active { background: #3b4658; }
  .map-dot-input {
    width: 72px;
    height: 36px;
    background: #14171c;
    color: var(--text);
    border: 1px solid #3c4656;
    border-radius: 6px;
    padding: 4px 5px;
    text-align: center;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 12px;
  }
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
    <button class="btn btn-go" id="goBtn">GO [Space]</button>
    <button class="btn btn-pause" id="pauseBtn">Pause [P]</button>
    <button class="btn btn-stop" id="stopBtn">Stop [Esc]</button>
  </div>

  <main id="panelsContainer">
    <!-- Cue List (default open) -->
    <section class="section" data-panel="cuelist">
      <div class="section-header" id="cueToggle">
        <div class="section-title-group">
          <span class="panel-drag-handle" title="Drag to reorder panel" aria-label="Drag to reorder Cue List">⠿</span>
          <span>Cue List</span>
        </div>
        <span class="section-arrow" id="cueArrow">▾</span>
      </div>
      <div class="section-body" id="cueBody">
        <div id="cueList" class="cue-list">
          <div class="empty-msg">Loading cues…</div>
        </div>
      </div>
    </section>

    <!-- Cards View (collapsible, starts collapsed) -->
    <section class="section" data-panel="cards">
      <div class="section-header collapsed" id="cardsToggle">
        <div class="section-title-group">
          <span class="panel-drag-handle" title="Drag to reorder panel" aria-label="Drag to reorder Cards">⠿</span>
          <span>Cards</span>
        </div>
        <span class="section-arrow" id="cardsArrow">▸</span>
      </div>
      <div class="section-body hidden" id="cardsBody">
        <div id="cardsGrid" class="cards-grid"></div>
      </div>
    </section>

    <!-- Mapping View (collapsible, starts collapsed) -->
    <section class="section" data-panel="mapping">
      <div class="section-header collapsed" id="mapToggle">
        <div class="section-title-group">
          <span class="panel-drag-handle" title="Drag to reorder panel" aria-label="Drag to reorder Mapping">⠿</span>
          <span>Mapping</span>
        </div>
        <span class="section-arrow" id="mapArrow">▸</span>
      </div>
      <div class="section-body hidden" id="mapBody">
        <div class="map-toolbar">
          <select id="mapSurfaceSelect" class="map-select"></select>
          <button type="button" class="map-btn" id="mapTestBtn">Test Pattern</button>
          <button type="button" class="map-btn" id="mapZoomOutBtn" title="Zoom out">−</button>
          <button type="button" class="map-btn" id="mapZoomResetBtn" title="Reset zoom &amp; pan">100%</button>
          <button type="button" class="map-btn" id="mapZoomInBtn" title="Zoom in">+</button>
          <button type="button" class="map-btn" id="mapResetMeshBtn" title="Reset corners to 2x2">Reset Mesh</button>
        </div>
        <div class="map-canvas-wrap">
          <canvas id="mapCanvas"></canvas>
        </div>
        <div class="map-dot-controls">
          <span class="map-dot-lbl" id="mapDotLbl">Dot (0,0):</span>
          <div class="map-axis-group">
            <span>X</span>
            <button type="button" class="map-step-btn" id="mapXDec" title="Decrease X">−</button>
            <input type="number" step="0.001" min="-3" max="4" id="mapDotX" class="map-dot-input">
            <button type="button" class="map-step-btn" id="mapXInc" title="Increase X">+</button>
          </div>
          <div class="map-axis-group">
            <span>Y</span>
            <button type="button" class="map-step-btn" id="mapYDec" title="Decrease Y">−</button>
            <input type="number" step="0.001" min="-3" max="4" id="mapDotY" class="map-dot-input">
            <button type="button" class="map-step-btn" id="mapYInc" title="Increase Y">+</button>
          </div>
          <button type="button" class="map-step-btn" id="mapDotResetBtn" title="Reset selected dot to default position" style="font-size:16px;width:auto;padding:0 10px;">↺ Reset</button>
        </div>
        <div class="map-hint">
          <span>Drag dots anywhere (even outside frame) · Drag empty space to pan · Wheel/pinch to zoom</span>
          <span id="mapCoordReadout"></span>
        </div>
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

const PANEL_META = {
  cuelist: { headerId: 'cueToggle', bodyId: 'cueBody', arrowId: 'cueArrow' },
  cards: {
    headerId: 'cardsToggle',
    bodyId: 'cardsBody',
    arrowId: 'cardsArrow',
    onExpand: () => {
      document.querySelectorAll('#cardsGrid .card-btn').forEach(btn => {
        const lbl = btn.querySelector('.card-label');
        if (lbl) fitCardText(btn, lbl);
      });
    },
  },
  mapping: {
    headerId: 'mapToggle',
    bodyId: 'mapBody',
    arrowId: 'mapArrow',
    onExpand: () => {
      if (typeof resizeMapCanvas === 'function') resizeMapCanvas();
      if (typeof drawMap === 'function') drawMap();
    },
  },
};
const VALID_PANELS = ['cuelist', 'cards', 'mapping'];
let currentLayout = {
  order: ['cuelist', 'cards', 'mapping'],
  expanded: { cuelist: true, cards: false, mapping: false },
};
let appliedLayoutKey = '';

let draggingPanelKey = null;

function setPanelExpanded(key, expanded) {
  const meta = PANEL_META[key];
  if (!meta) return;
  const h = $(meta.headerId), b = $(meta.bodyId), a = $(meta.arrowId);
  const hidden = !expanded;
  b.classList.toggle('hidden', hidden);
  h.classList.toggle('collapsed', hidden);
  a.textContent = hidden ? '▸' : '▾';
  if (expanded && meta.onExpand) meta.onExpand();
}

function applyLayout(layout) {
  if (draggingPanelKey || !layout || !Array.isArray(layout.order)) return;
  const order = layout.order.filter(k => VALID_PANELS.includes(k));
  for (const k of VALID_PANELS) {
    if (!order.includes(k)) order.push(k);
  }
  const expanded = {};
  for (const k of VALID_PANELS) {
    expanded[k] = layout.expanded && typeof layout.expanded[k] === 'boolean'
      ? layout.expanded[k]
      : currentLayout.expanded[k];
  }
  const key = JSON.stringify({ order, expanded });
  if (key === appliedLayoutKey) return;
  appliedLayoutKey = key;
  currentLayout = { order, expanded };

  const container = $('panelsContainer');
  for (const k of order) {
    const sec = container.querySelector(`section[data-panel="${k}"]`);
    if (sec) container.appendChild(sec);
    setPanelExpanded(k, expanded[k]);
  }
}

async function saveLayout() {
  const key = JSON.stringify(currentLayout);
  appliedLayoutKey = key;
  try {
    await fetchWithTimeout('/api/layout', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: key,
    }, 2000);
  } catch (e) {
    // Ignore transient network errors; next poll reconciles state
  }
}

for (const key of VALID_PANELS) {
  const meta = PANEL_META[key];
  const h = $(meta.headerId);
  h.addEventListener('click', e => {
    if (e.target.closest('.panel-drag-handle')) return;
    const nextExpanded = !currentLayout.expanded[key];
    currentLayout.expanded[key] = nextExpanded;
    setPanelExpanded(key, nextExpanded);
    saveLayout();
  });
}

(function initPanelDrag() {
  const container = $('panelsContainer');
  let activeSec = null;
  let activePtrId = null;
  let startOrderKey = '';
  let lastY = 0;

  container.querySelectorAll('.panel-drag-handle').forEach(handle => {
    handle.addEventListener('click', e => e.stopPropagation());
    handle.addEventListener('pointerdown', e => {
      if (e.button !== undefined && e.button !== 0 && e.pointerType === 'mouse') return;
      const sec = handle.closest('section[data-panel]');
      if (!sec) return;
      e.preventDefault();
      e.stopPropagation();
      activeSec = sec;
      activePtrId = e.pointerId;
      lastY = e.clientY;
      draggingPanelKey = sec.dataset.panel;
      startOrderKey = JSON.stringify(currentLayout.order);
      sec.classList.add('dragging');
    });
  });

  window.addEventListener('pointermove', e => {
    if (!activeSec || e.pointerId !== activePtrId) return;
    e.preventDefault();
    const py = e.clientY;
    const dy = py - lastY;
    lastY = py;
    if (dy === 0) return;
    const children = Array.from(container.children);
    const secIdx = children.indexOf(activeSec);
    if (dy < 0 && secIdx > 0) {
      const prev = children[secIdx - 1];
      const rect = prev.getBoundingClientRect();
      if (py < rect.top + rect.height * 0.65) {
        container.insertBefore(activeSec, prev);
      }
    } else if (dy > 0 && secIdx >= 0 && secIdx < children.length - 1) {
      const nxt = children[secIdx + 1];
      const rect = nxt.getBoundingClientRect();
      if (py > rect.top + rect.height * 0.35) {
        container.insertBefore(activeSec, nxt.nextSibling);
      }
    }
  });

  function endDrag(e) {
    if (!activeSec) return;
    if (e && e.pointerId !== undefined && e.pointerId !== activePtrId) return;
    activeSec.classList.remove('dragging');
    const newOrder = Array.from(container.querySelectorAll('section[data-panel]')).map(s => s.dataset.panel);
    activeSec = null;
    activePtrId = null;
    draggingPanelKey = null;
    if (JSON.stringify(newOrder) !== startOrderKey) {
      currentLayout.order = newOrder;
      saveLayout();
    }
  }
  window.addEventListener('pointerup', endDrag);
  window.addEventListener('pointercancel', endDrag);
  window.addEventListener('blur', () => endDrag());
})();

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

document.addEventListener('keydown', (e) => {
  if (!isConnected || e.repeat) return;
  const tag = (e.target && e.target.tagName || '').toLowerCase();
  if (tag === 'input' || tag === 'textarea' || tag === 'select' || (e.target && e.target.isContentEditable)) return;
  if (e.code === 'Space' && !e.ctrlKey && !e.metaKey && !e.altKey) {
    e.preventDefault();
    post('/api/go');
  } else if ((e.key === 'p' || e.key === 'P') && !e.ctrlKey && !e.metaKey && !e.altKey) {
    e.preventDefault();
    post('/api/pause_resume');
  } else if (e.key === 'Escape') {
    e.preventDefault();
    post('/api/stop');
  }
});

function fmtTime(ms) {
  const sec = Math.max(0, Math.floor((ms || 0) / 1000));
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

function cueTimeText(c, extraMs = 0) {
  const dur = Math.max(0, Number(c.duration_ms || 0));
  const active = c.state === 'running' || c.state === 'paused' || c.state === 'pre_wait' || c.state === 'post_wait';
  if (active) {
    const el = Math.max(0, Number(c.elapsed_ms || 0) + (c.state === 'running' ? extraMs : 0));
    const rem = dur > 0 ? `-${fmtTime(Math.max(0, dur - el))}` : '-∞';
    return `${fmtTime(el)} / ${rem}`;
  }
  return dur > 0 ? fmtTime(dur) : '';
}

let lastState = null;
let lastStateAt = 0;
const collapsedGroups = new Set();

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
  lastState = state;
  lastStateAt = performance.now();
  const mainEl = document.querySelector('main');
  const savedScrollTop = mainEl ? mainEl.scrollTop : 0;
  $('showName').textContent = state.show_name || 'QCue Web Remote';
  $('pauseBtn').textContent = state.paused ? 'Resume [P]' : 'Pause [P]';

  // Cue list
  const cueList = $('cueList');
  cueList.innerHTML = '';
  if (!state.cues || !state.cues.length) {
    cueList.innerHTML = '<div class="empty-msg">No cues in show.</div>';
  } else {
    for (const c of state.cues) {
      if (c.parent_id && collapsedGroups.has(c.parent_id)) continue;
      const row = document.createElement('div');
      row.className = 'cue-row';
      if (c.is_group) row.classList.add('group');
      if (c.parent_id) row.classList.add('child');
      if (c.state === 'running') row.classList.add('running');
      else if (c.state === 'paused') row.classList.add('paused');
      else if (c.is_standby) row.classList.add('standby');
      if (c.row_color && /^#[0-9a-f]{6}$/i.test(c.row_color) && c.state !== 'running' && c.state !== 'paused') {
        const pct = c.is_standby ? 48 : 34;
        const base = c.is_standby ? '#263b5e' : '#1d222a';
        row.style.background = `color-mix(in srgb, ${c.row_color} ${pct}%, ${base})`;
      }

      const num = document.createElement('div');
      num.className = 'cue-num';
      num.textContent = c.number ? `Q${c.number}` : '—';

      const nameWrap = document.createElement('div');
      nameWrap.className = 'cue-name-wrap';
      if (c.is_group) {
        const isCollapsed = collapsedGroups.has(c.id);
        const tog = document.createElement('button');
        tog.type = 'button';
        tog.className = 'group-toggle';
        tog.textContent = isCollapsed ? '▸' : '▾';
        tog.title = isCollapsed ? 'Expand group' : 'Collapse group';
        tog.addEventListener('click', (ev) => {
          ev.stopPropagation();
          if (collapsedGroups.has(c.id)) collapsedGroups.delete(c.id);
          else collapsedGroups.add(c.id);
          if (lastState) render(lastState);
        });
        nameWrap.appendChild(tog);
      }

      const name = document.createElement('div');
      name.className = 'cue-name';
      const countSuffix = (c.is_group && collapsedGroups.has(c.id) && c.child_count > 0) ? ` (${c.child_count})` : '';
      name.textContent = (c.name || c.type) + countSuffix;
      nameWrap.appendChild(name);

      const timeEl = document.createElement('div');
      timeEl.className = 'cue-time';
      timeEl.dataset.cueId = c.id;
      timeEl.textContent = cueTimeText(c, 0);

      const badge = document.createElement('div');
      badge.className = 'cue-badge';
      if (c.state === 'running') badge.textContent = 'Running';
      else if (c.state === 'paused') badge.textContent = 'Paused';
      else if (c.is_standby) badge.textContent = 'Next';
      else badge.textContent = c.type;

      const isActive = c.state === 'running' || c.state === 'paused' || c.state === 'pre_wait' || c.state === 'post_wait';
      let stopEl;
      if (isActive) {
        stopEl = document.createElement('button');
        stopEl.type = 'button';
        stopEl.className = 'cue-stop-x';
        stopEl.textContent = '×';
        stopEl.title = `Stop ${c.name || c.type}`;
        stopEl.addEventListener('click', (ev) => {
          ev.stopPropagation();
          post('/api/stop_cue', { cue_id: c.id });
        });
      } else {
        stopEl = document.createElement('span');
        stopEl.className = 'cue-stop-spacer';
      }

      row.append(num, nameWrap, timeEl, badge, stopEl);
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
  if (mainEl) mainEl.scrollTop = savedScrollTop;
  syncMappingState(state.mapping);
}

// ---------------------------------------------------------------- remote Mapping canvas
let mapState = { test_pattern: false, surfaces: [] };
let mapSurfaceId = null;
let mapZoom = 1.0, mapPanX = 0.0, mapPanY = 0.0;
let mapDragPt = null;        // { r, c, pointerId }
let mapSelectedPt = { r: 0, c: 0 };
let mapPanning = null;       // { x, y, panX, panY, pointerId }
let mapPinch = null;         // { dist, zoom }
const mapPointers = new Map();
let mapLastSendAt = 0;

function currentMapSurface() {
  const list = mapState.surfaces || [];
  if (!list.length) return null;
  return list.find(s => s.id === mapSurfaceId) || list[0];
}

function syncMappingState(mapping) {
  if (!mapping) return;
  mapState = mapping;
  const sel = $('mapSurfaceSelect');
  const surfaces = mapping.surfaces || [];
  if (!mapSurfaceId && surfaces.length) mapSurfaceId = surfaces[0].id;
  if (surfaces.length && !surfaces.some(s => s.id === mapSurfaceId)) mapSurfaceId = surfaces[0].id;
  const key = surfaces.map(s => `${s.id}:${s.name}:${s.grid_rows}x${s.grid_cols}`).join('|');
  if (sel.dataset.key !== key) {
    sel.dataset.key = key;
    sel.innerHTML = '';
    for (const s of surfaces) {
      const opt = document.createElement('option');
      opt.value = s.id;
      opt.textContent = `${s.name} (${s.grid_rows}x${s.grid_cols})`;
      sel.appendChild(opt);
    }
  }
  if (mapSurfaceId && sel.value !== mapSurfaceId) sel.value = mapSurfaceId;
  $('mapTestBtn').classList.toggle('active', !!mapping.test_pattern);
  syncMapDotInputs();
  if (!mapDragPt && !mapPanning) drawMap();
}

function syncMapDotInputs() {
  const surf = currentMapSurface();
  if (!surf || !Array.isArray(surf.control_points) || !surf.control_points.length) return;
  const r = Math.max(0, Math.min(mapSelectedPt.r, surf.control_points.length - 1));
  const c = Math.max(0, Math.min(mapSelectedPt.c, surf.control_points[r].length - 1));
  mapSelectedPt = { r, c };
  const pt = surf.control_points[r][c];
  $('mapDotLbl').textContent = `Dot (${r},${c}):`;
  if (document.activeElement !== $('mapDotX')) $('mapDotX').value = Number(pt.x).toFixed(4);
  if (document.activeElement !== $('mapDotY')) $('mapDotY').value = Number(pt.y).toFixed(4);
}

function mapBaseRect() {
  const canvas = $('mapCanvas');
  const w = canvas.clientWidth || 320;
  const h = canvas.clientHeight || 220;
  const aw = Math.max(1, w - 24);
  const ah = Math.max(1, h - 24);
  const ar = 16 / 9;
  let bw, bh;
  if (aw / ah > ar) { bh = ah; bw = bh * ar; }
  else { bw = aw; bh = bw / ar; }
  return { cx: w / 2, cy: h / 2, w: bw, h: bh, cw: w, ch: h };
}

function mapNormToPx(nx, ny) {
  const b = mapBaseRect();
  return [
    b.cx + (nx - 0.5 - mapPanX) * b.w * mapZoom,
    b.cy + (ny - 0.5 - mapPanY) * b.h * mapZoom,
  ];
}

function mapPxToNorm(px, py) {
  const b = mapBaseRect();
  return [
    0.5 + mapPanX + (px - b.cx) / Math.max(1, b.w * mapZoom),
    0.5 + mapPanY + (py - b.cy) / Math.max(1, b.h * mapZoom),
  ];
}

function resizeMapCanvas() {
  const canvas = $('mapCanvas');
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.clientWidth || 320;
  const h = canvas.clientHeight || 300;
  if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
  }
}

function setMapZoom(z) {
  mapZoom = Math.max(0.25, Math.min(4.0, z));
  $('mapZoomResetBtn').textContent = `${Math.round(mapZoom * 100)}%`;
  drawMap();
}

function drawMap() {
  const canvas = $('mapCanvas');
  if (!canvas || !canvas.clientWidth) return;
  resizeMapCanvas();
  const dpr = window.devicePixelRatio || 1;
  const ctx = canvas.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const w = canvas.clientWidth, h = canvas.clientHeight;
  ctx.fillStyle = '#040605';
  ctx.fillRect(0, 0, w, h);

  // Projector output frame (0..1)
  const [x0, y0] = mapNormToPx(0, 0);
  const [x1, y1] = mapNormToPx(1, 1);
  ctx.save();
  ctx.strokeStyle = '#2e4435';
  ctx.lineWidth = 1.5;
  ctx.setLineDash(mapZoom < 0.99 ? [6, 4] : []);
  ctx.strokeRect(x0, y0, x1 - x0, y1 - y0);
  ctx.restore();

  const surf = currentMapSurface();
  if (!surf || !Array.isArray(surf.control_points)) return;
  const grid = surf.control_points;

  // Mesh lines
  ctx.strokeStyle = '#1e5631';
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  for (let r = 0; r < grid.length; r++) {
    for (let c = 0; c < grid[r].length; c++) {
      const p = grid[r][c];
      const [px, py] = mapNormToPx(p.x, p.y);
      if (c + 1 < grid[r].length) {
        const pn = grid[r][c + 1];
        const [nx, ny] = mapNormToPx(pn.x, pn.y);
        ctx.moveTo(px, py); ctx.lineTo(nx, ny);
      }
      if (r + 1 < grid.length) {
        const pb = grid[r + 1][c];
        const [bx, by] = mapNormToPx(pb.x, pb.y);
        ctx.moveTo(px, py); ctx.lineTo(bx, by);
      }
    }
  }
  ctx.stroke();

  // Vertex dots with glow halo on selected / active dot
  for (let r = 0; r < grid.length; r++) {
    for (let c = 0; c < grid[r].length; c++) {
      const p = grid[r][c];
      const [px, py] = mapNormToPx(p.x, p.y);
      const dragged = mapDragPt && mapDragPt.r === r && mapDragPt.c === c;
      const selected = mapSelectedPt && mapSelectedPt.r === r && mapSelectedPt.c === c;
      if (selected || dragged) {
        const grad = ctx.createRadialGradient(px, py, 3, px, py, 18);
        grad.addColorStop(0, dragged ? 'rgba(255, 209, 102, 0.75)' : 'rgba(127, 255, 158, 0.75)');
        grad.addColorStop(1, 'rgba(80, 200, 120, 0)');
        ctx.beginPath();
        ctx.arc(px, py, 18, 0, Math.PI * 2);
        ctx.fillStyle = grad;
        ctx.fill();
      }
      ctx.beginPath();
      ctx.arc(px, py, (dragged || selected) ? 8 : 6.5, 0, Math.PI * 2);
      ctx.fillStyle = dragged ? '#ffd166' : (selected ? '#7fff9e' : '#50c878');
      ctx.fill();
      ctx.lineWidth = (dragged || selected) ? 2.2 : 1.5;
      ctx.strokeStyle = (dragged || selected) ? '#ffffff' : '#0b140d';
      ctx.stroke();
    }
  }
}

function sendMapPoint(surfId, r, c, x, y, force = false) {
  const now = performance.now();
  if (!force && now - mapLastSendAt < 35) return;
  mapLastSendAt = now;
  if (!isConnected) return;
  fetchWithTimeout('/api/mapping/point', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ surface_id: surfId, row: r, col: c, x, y }),
  }, 1500).catch(() => {});
}

(function initMappingControls() {
  const canvas = $('mapCanvas');
  $('mapSurfaceSelect').addEventListener('change', (e) => {
    mapSurfaceId = e.target.value;
    drawMap();
  });
  $('mapTestBtn').addEventListener('click', () => {
    post('/api/mapping/test_pattern', { enabled: !mapState.test_pattern });
  });
  $('mapZoomOutBtn').addEventListener('click', () => setMapZoom(mapZoom / 1.25));
  $('mapZoomInBtn').addEventListener('click', () => setMapZoom(mapZoom * 1.25));
  $('mapZoomResetBtn').addEventListener('click', () => {
    mapPanX = 0; mapPanY = 0; setMapZoom(1.0);
  });
  $('mapResetMeshBtn').addEventListener('click', () => {
    const s = currentMapSurface();
    if (s) post('/api/mapping/reset', { surface_id: s.id });
  });
  function onDotInput() {
    const surf = currentMapSurface();
    if (!surf) return;
    const x = parseFloat($('mapDotX').value);
    const y = parseFloat($('mapDotY').value);
    if (!Number.isFinite(x) || !Number.isFinite(y)) return;
    const { r, c } = mapSelectedPt;
    if (!surf.control_points[r] || !surf.control_points[r][c]) return;
    surf.control_points[r][c].x = x;
    surf.control_points[r][c].y = y;
    $('mapCoordReadout').textContent = `(${x.toFixed(2)}, ${y.toFixed(2)})`;
    sendMapPoint(surf.id, r, c, x, y, true);
    drawMap();
  }
  function nudgeDot(axis, delta) {
    const surf = currentMapSurface();
    if (!surf) return;
    const { r, c } = mapSelectedPt;
    if (!surf.control_points[r] || !surf.control_points[r][c]) return;
    const pt = surf.control_points[r][c];
    pt[axis] = Math.round(Math.max(-3, Math.min(4, Number(pt[axis]) + delta)) * 10000) / 10000;
    syncMapDotInputs();
    $('mapCoordReadout').textContent = `(${pt.x.toFixed(3)}, ${pt.y.toFixed(3)})`;
    sendMapPoint(surf.id, r, c, pt.x, pt.y, true);
    drawMap();
  }
  $('mapXDec').addEventListener('click', () => nudgeDot('x', -0.001));
  $('mapXInc').addEventListener('click', () => nudgeDot('x', 0.001));
  $('mapYDec').addEventListener('click', () => nudgeDot('y', -0.001));
  $('mapYInc').addEventListener('click', () => nudgeDot('y', 0.001));
  $('mapDotResetBtn').addEventListener('click', () => {
    const surf = currentMapSurface();
    if (!surf || !Array.isArray(surf.control_points)) return;
    const rows = surf.control_points.length;
    const { r, c } = mapSelectedPt;
    if (!surf.control_points[r] || !surf.control_points[r][c]) return;
    const cols = surf.control_points[r].length;
    const dx = Math.round((c / Math.max(1, cols - 1)) * 10000) / 10000;
    const dy = Math.round((r / Math.max(1, rows - 1)) * 10000) / 10000;
    surf.control_points[r][c].x = dx;
    surf.control_points[r][c].y = dy;
    syncMapDotInputs();
    $('mapCoordReadout').textContent = `(${dx.toFixed(3)}, ${dy.toFixed(3)})`;
    sendMapPoint(surf.id, r, c, dx, dy, true);
    drawMap();
  });
  $('mapDotX').addEventListener('input', onDotInput);
  $('mapDotY').addEventListener('input', onDotInput);

  canvas.addEventListener('wheel', (e) => {
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.15 : 1 / 1.15;
    setMapZoom(mapZoom * factor);
  }, { passive: false });

  canvas.addEventListener('dblclick', () => {
    mapPanX = 0; mapPanY = 0; setMapZoom(1.0);
  });

  canvas.addEventListener('contextmenu', (e) => e.preventDefault());

  canvas.addEventListener('pointerdown', (e) => {
    canvas.setPointerCapture(e.pointerId);
    const rect = canvas.getBoundingClientRect();
    const px = e.clientX - rect.left, py = e.clientY - rect.top;
    mapPointers.set(e.pointerId, { x: px, y: py });

    if (mapPointers.size === 2) {
      mapDragPt = null; mapPanning = null;
      const pts = [...mapPointers.values()];
      mapPinch = { dist: Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y) || 1, zoom: mapZoom };
      return;
    }

    const surf = currentMapSurface();
    if (e.button === 0 && surf && Array.isArray(surf.control_points)) {
      let best = null, bestD = 22;
      const grid = surf.control_points;
      for (let r = 0; r < grid.length; r++) {
        for (let c = 0; c < grid[r].length; c++) {
          const [vx, vy] = mapNormToPx(grid[r][c].x, grid[r][c].y);
          const d = Math.hypot(px - vx, py - vy);
          if (d < bestD) { bestD = d; best = { r, c }; }
        }
      }
      if (best) {
        mapSelectedPt = { r: best.r, c: best.c };
        mapDragPt = { r: best.r, c: best.c, pointerId: e.pointerId };
        canvas.style.cursor = 'grabbing';
        syncMapDotInputs();
        drawMap();
        return;
      }
    }
    mapPanning = { x: px, y: py, panX: mapPanX, panY: mapPanY, pointerId: e.pointerId };
    canvas.style.cursor = 'grabbing';
  });

  canvas.addEventListener('pointermove', (e) => {
    const rect = canvas.getBoundingClientRect();
    const px = e.clientX - rect.left, py = e.clientY - rect.top;
    if (mapPointers.has(e.pointerId)) mapPointers.set(e.pointerId, { x: px, y: py });

    if (mapPinch && mapPointers.size === 2) {
      const pts = [...mapPointers.values()];
      const d = Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y) || 1;
      setMapZoom(mapPinch.zoom * (d / mapPinch.dist));
      return;
    }

    if (mapDragPt && mapDragPt.pointerId === e.pointerId) {
      const surf = currentMapSurface();
      if (!surf) return;
      const [nx, ny] = mapPxToNorm(px, py);
      const pt = surf.control_points[mapDragPt.r][mapDragPt.c];
      pt.x = Math.round(nx * 10000) / 10000;
      pt.y = Math.round(ny * 10000) / 10000;
      $('mapCoordReadout').textContent = `(${pt.x.toFixed(2)}, ${pt.y.toFixed(2)})`;
      syncMapDotInputs();
      sendMapPoint(surf.id, mapDragPt.r, mapDragPt.c, pt.x, pt.y, false);
      drawMap();
      return;
    }

    if (mapPanning && mapPanning.pointerId === e.pointerId) {
      const b = mapBaseRect();
      mapPanX = mapPanning.panX - (px - mapPanning.x) / Math.max(1, b.w * mapZoom);
      mapPanY = mapPanning.panY - (py - mapPanning.y) / Math.max(1, b.h * mapZoom);
      drawMap();
    }
  });

  function endPtr(e) {
    mapPointers.delete(e.pointerId);
    if (mapPointers.size < 2) mapPinch = null;
    if (mapDragPt && mapDragPt.pointerId === e.pointerId) {
      const surf = currentMapSurface();
      if (surf) {
        const pt = surf.control_points[mapDragPt.r][mapDragPt.c];
        sendMapPoint(surf.id, mapDragPt.r, mapDragPt.c, pt.x, pt.y, true);
      }
      mapDragPt = null;
      canvas.style.cursor = 'grab';
      drawMap();
    }
    if (mapPanning && mapPanning.pointerId === e.pointerId) {
      mapPanning = null;
      canvas.style.cursor = 'grab';
    }
  }
  canvas.addEventListener('pointerup', endPtr);
  canvas.addEventListener('pointercancel', endPtr);
  window.addEventListener('resize', () => {
    if (!$('mapBody').classList.contains('hidden')) drawMap();
  });
})();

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
    if (data.layout) applyLayout(data.layout);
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
setInterval(() => {
  if (!isConnected || !lastState || !lastState.cues) return;
  const extra = performance.now() - lastStateAt;
  for (const c of lastState.cues) {
    if (c.state !== 'running') continue;
    const el = document.querySelector(`.cue-time[data-cue-id="${CSS.escape(c.id)}"]`);
    if (el) el.textContent = cueTimeText(c, extra);
  }
}, 250);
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
        self._on_test_pattern = None
        self._on_mapping_changed = None
        self._on_layout_changed = None
        self._layout: dict[str, Any] = {
            "order": ["cuelist", "cards", "mapping"],
            "expanded": {"cuelist": True, "cards": False, "mapping": False},
        }

    def _sanitize_layout(self, raw: Any) -> dict[str, Any]:
        valid = ("cuelist", "cards", "mapping")
        default_exp = {"cuelist": True, "cards": False, "mapping": False}
        if not isinstance(raw, dict):
            return {"order": list(valid), "expanded": dict(default_exp)}
        raw_order = raw.get("order") or []
        order = [str(k) for k in raw_order if str(k) in valid]
        dedup: list[str] = []
        for k in order:
            if k not in dedup:
                dedup.append(k)
        for k in valid:
            if k not in dedup:
                dedup.append(k)
        raw_exp = raw.get("expanded") if isinstance(raw.get("expanded"), dict) else {}
        expanded = {
            k: bool(raw_exp[k]) if isinstance(raw_exp.get(k), bool) else default_exp[k]
            for k in valid
        }
        return {"order": dedup, "expanded": expanded}

    def set_layout_callbacks(self, initial_layout: dict[str, Any] | None = None, on_layout_changed=None) -> None:
        if initial_layout is not None:
            self._layout = self._sanitize_layout(initial_layout)
        self._on_layout_changed = on_layout_changed

    def set_mapping_callbacks(self, on_test_pattern=None, on_mapping_changed=None) -> None:
        self._on_test_pattern = on_test_pattern
        self._on_mapping_changed = on_mapping_changed

    @property
    def is_running(self) -> bool:
        return self._httpd is not None

    @property
    def url(self) -> str:
        return f"http://{get_local_ip()}:{self.port}"

    def _build_state(self) -> dict[str, Any]:
        show = self._engine.show
        standby_id = self._engine.standby_cue_id
        now = self._engine._clock_ns()
        by_number: dict[str, Any] = {}
        cues_out: list[dict[str, Any]] = []
        any_paused = False
        any_running = False

        grouped_child_ids: set[str] = set()
        for cue in show.cues:
            if isinstance(cue, GroupCue):
                grouped_child_ids.update(cue.children)

        ordered: list[tuple[Any, str | None]] = []
        seen_ids: set[str] = set()
        for cue in show.cues:
            if cue.id in seen_ids or cue.id in grouped_child_ids:
                continue
            seen_ids.add(cue.id)
            ordered.append((cue, None))
            if isinstance(cue, GroupCue):
                for child_id in cue.children:
                    child = show.get_cue(child_id)
                    if child is not None and child.id not in seen_ids:
                        seen_ids.add(child.id)
                        ordered.append((child, cue.id))

        for cue, parent_id in ordered:
            rt = self._engine.get_runtime(cue.id)
            state = rt.state
            if state == CueState.PAUSED:
                any_paused = True
            elif state == CueState.RUNNING:
                any_running = True
            num = str(cue.number or "").strip()
            if num and num not in by_number:
                by_number[num] = (cue, state)
            is_active = state in (CueState.PRE_WAIT, CueState.RUNNING, CueState.PAUSED, CueState.POST_WAIT)
            cues_out.append(
                {
                    "id": cue.id,
                    "number": num,
                    "name": cue.name or "",
                    "type": str(getattr(cue, "type", "cue")),
                    "state": state.value.lower(),
                    "is_standby": cue.id == standby_id,
                    "row_color": str(getattr(cue, "row_color", None) or ""),
                    "elapsed_ms": int(rt.elapsed_ms(now)) if is_active else 0,
                    "duration_ms": int(effective_cue_duration_ms(cue)),
                    "is_group": isinstance(cue, GroupCue),
                    "parent_id": parent_id,
                    "child_count": len(cue.children) if isinstance(cue, GroupCue) else 0,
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

        video = getattr(self._engine, "_video", None)
        return {
            "show_name": show.show_name,
            "standby_cue_id": standby_id,
            "paused": any_paused and not any_running,
            "layout": self._layout,
            "cues": cues_out,
            "cards": {
                "rows": max(1, min(8, int(cfg.get("rows", 3)))),
                "cols": max(1, min(6, int(cfg.get("cols", 4)))),
                "slots": slots_out,
            },
            "mapping": {
                "test_pattern": bool(video.test_pattern) if video is not None else False,
                "surfaces": [
                    {
                        "id": s.id,
                        "name": s.name,
                        "grid_rows": int(s.grid_rows),
                        "grid_cols": int(s.grid_cols),
                        "control_points": s.control_points,
                    }
                    for s in show.surfaces
                ],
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
                elif path == "/api/stop_cue":
                    cue_id = str(body.get("cue_id", "")).strip()
                    if cue_id:
                        server._engine.fade_stop_cue(cue_id)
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
                elif path == "/api/mapping/test_pattern":
                    enabled = bool(body.get("enabled", False))
                    video = getattr(server._engine, "_video", None)
                    if video is not None:
                        video.set_test_pattern(enabled)
                    if server._on_test_pattern is not None:
                        server._on_test_pattern(enabled)
                    self._send_json({"ok": True, "enabled": enabled})
                elif path == "/api/mapping/point":
                    sid = str(body.get("surface_id", "")).strip()
                    try:
                        r = int(body["row"])
                        c = int(body["col"])
                        x = float(body["x"])
                        y = float(body["y"])
                    except (KeyError, TypeError, ValueError):
                        self._send_json({"error": "bad_point"}, 400)
                        return
                    surf = next((s for s in server._engine.show.surfaces if s.id == sid), None)
                    if surf is not None and 0 <= r < len(surf.control_points) and 0 <= c < len(surf.control_points[r]):
                        surf.control_points[r][c]["x"] = x
                        surf.control_points[r][c]["y"] = y
                        if server._on_mapping_changed is not None:
                            server._on_mapping_changed()
                    self._send_json({"ok": True})
                elif path == "/api/mapping/reset":
                    sid = str(body.get("surface_id", "")).strip()
                    surf = next((s for s in server._engine.show.surfaces if s.id == sid), None)
                    if surf is not None:
                        surf.grid_rows = 2
                        surf.grid_cols = 2
                        surf.control_points = default_control_points(2, 2)
                        if server._on_mapping_changed is not None:
                            server._on_mapping_changed()
                    self._send_json({"ok": True})
                elif path == "/api/layout":
                    server._layout = server._sanitize_layout(body)
                    if server._on_layout_changed is not None:
                        server._on_layout_changed(server._layout)
                    self._send_json({"ok": True, "layout": server._layout})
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
