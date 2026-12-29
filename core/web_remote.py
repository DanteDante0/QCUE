"""Zero-dependency local-network Web Remote HTTP server for QCue."""

from __future__ import annotations

from collections import deque
from datetime import datetime
from http.cookies import SimpleCookie
import json
import secrets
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
    padding: 0;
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
  .joy-wrap {
    padding: 10px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .joy-top {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }
  .joy-select {
    background: #14171c;
    color: var(--text);
    border: 1px solid #3c4656;
    border-radius: 6px;
    padding: 6px 8px;
    font-size: 13px;
    font-weight: 600;
  }
  .joy-pill {
    padding: 4px 10px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.4px;
    background: #252b35;
    color: #9ba5b4;
    border: 1px solid #364050;
  }
  .joy-pill.armed { background: #1E5631; color: #D7F5DF; border-color: #50C878; }
  .joy-pill.override { background: #D97706; color: #111111; border-color: #FBBF24; }
  .joy-main {
    display: flex;
    flex-wrap: wrap;
    gap: 14px;
    align-items: flex-start;
  }
  .standby-box {
    display: flex;
    flex-direction: row;
    flex-wrap: nowrap;
    align-items: center;
    justify-content: center;
    gap: 0.35em;
    text-align: center;
    min-height: 92px;
    padding: 18px 16px;
    border-radius: 10px;
    background: #141921;
    border: 2px solid #2e3846;
    color: var(--text);
    transition: background-color 0.2s ease, color 0.2s ease, border-color 0.2s ease;
    white-space: nowrap;
    overflow: hidden;
  }
  .standby-cue-num {
    font-size: 1em;
    font-weight: 800;
    opacity: 0.85;
    line-height: 1.12;
    white-space: nowrap;
    flex: 0 0 auto;
  }
  .standby-cue-name {
    font-weight: 800;
    line-height: 1.12;
    white-space: nowrap;
    flex: 0 0 auto;
  }
  .standby-empty {
    font-size: 18px;
    font-weight: 600;
    color: var(--muted);
  }
  @media (orientation: landscape) and (max-height: 540px) {
    .standby-box {
      min-height: 52vh;
    }
  }
  .standby-size-bar {
    display: flex;
    align-items: center;
    justify-content: center;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 10px;
    font-size: 12px;
    color: var(--muted);
  }
  .standby-size-bar input[type="range"] {
    flex: 1 1 110px;
    min-width: 72px;
    max-width: 240px;
    accent-color: #50C878;
  }
  .standby-size-btn {
    padding: 5px 10px;
    border-radius: 6px;
    border: 1px solid #364050;
    background: #1e2530;
    color: var(--text);
    font-weight: 700;
    cursor: pointer;
    white-space: nowrap;
  }
  .standby-size-btn:active { background: #2c3544; }
  .standby-full-btn {
    margin-left: auto;
    border-color: #50C878;
    color: #D7F5DF;
    background: #183623;
  }
  section[data-panel="standby"].standby-fullscreen {
    position: fixed;
    inset: 0;
    z-index: 950;
    margin: 0;
    border-radius: 0;
    border: none;
    background: #0d1117;
    display: flex;
    flex-direction: column;
  }
  section[data-panel="standby"].standby-fullscreen .section-header {
    display: none;
  }
  section[data-panel="standby"].standby-fullscreen .section-body {
    display: flex !important;
    flex-direction: column;
    flex: 1 1 auto;
    min-height: 0;
    padding: 12px;
    padding-bottom: max(12px, env(safe-area-inset-bottom));
  }
  section[data-panel="standby"].standby-fullscreen .standby-box {
    flex: 1 1 auto;
    min-height: 0;
  }
  .joy-pad-row {
    display: flex;
    flex-wrap: nowrap;
    gap: 10px;
    align-items: stretch;
    flex: 1 1 100%;
    min-width: 0;
  }
  .joy-pad-col {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 8px;
    flex: 0 0 auto;
  }
  .joy-mode-row {
    width: 220px;
  }
  .joy-web-card {
    flex: 1 1 0;
    min-width: 0;
    background: #141921;
    border: 1px solid #2d3746;
    border-radius: 10px;
    padding: 6px;
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    grid-auto-rows: minmax(0, 1fr);
    gap: 6px;
    overflow: hidden;
  }
  .joy-web-btn {
    position: relative;
    min-height: 0;
    width: 100%;
    height: 100%;
    padding: 4px 5px;
    border-radius: 7px;
    border: 1.5px solid rgba(255, 255, 255, 0.2);
    background: #2E3A4A;
    color: #ffffff;
    font-size: 11px;
    font-weight: 700;
    line-height: 1.15;
    text-align: center;
    word-break: break-word;
    overflow: hidden;
    display: flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    touch-action: none;
    user-select: none;
    -webkit-user-select: none;
    transition: transform 0.06s ease, box-shadow 0.08s ease;
  }
  .joy-web-btn.active {
    border-color: #ffffff;
    box-shadow: 0 0 0 2px rgba(255, 255, 255, 0.45), inset 0 0 10px rgba(255, 255, 255, 0.24);
    transform: scale(0.97);
  }
  .joy-web-btn.toggled {
    border-color: #50C878;
    box-shadow: 0 0 0 2px rgba(80, 200, 120, 0.65), 0 0 10px rgba(80, 200, 120, 0.45), inset 0 0 12px rgba(80, 200, 120, 0.28);
  }
  .joy-web-btn .web-btn-num {
    position: absolute;
    top: 2px;
    left: 4px;
    font-size: 8px;
    font-weight: 600;
    opacity: 0.7;
    pointer-events: none;
  }
  .joy-web-btn .web-btn-mode {
    position: absolute;
    top: 3px;
    right: 4px;
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: rgba(255, 255, 255, 0.28);
    border: 1px solid rgba(0, 0, 0, 0.35);
    pointer-events: none;
  }
  .joy-web-btn.toggled .web-btn-mode {
    background: #50C878;
    box-shadow: 0 0 6px #50C878;
    border-color: #D7F5DF;
  }
  .joy-web-btn.hold-on .web-btn-mode {
    background: #FBBF24;
    box-shadow: 0 0 6px #FBBF24;
    border-color: #FEF3C7;
  }
  .joy-pad {
    position: relative;
    width: 220px;
    height: 220px;
    border-radius: 50%;
    background: radial-gradient(circle at center, #1b222c 0%, #11151b 100%);
    border: 2px solid #3b4656;
    touch-action: none;
    user-select: none;
    -webkit-user-select: none;
    box-shadow: inset 0 0 24px rgba(0, 0, 0, 0.55);
  }
  @media (max-width: 520px) {
    .joy-pad {
      width: clamp(164px, 47vw, 220px);
      height: clamp(164px, 47vw, 220px);
    }
    .joy-mode-row {
      width: clamp(164px, 47vw, 220px);
    }
  }
  .joy-pad.abs { border-radius: 12px; }
  .joy-pad.override-glow { border-color: #F59E0B; }
  .joy-pad.armed-glow { border-color: #50C878; }
  .joy-cross-h, .joy-cross-v {
    position: absolute;
    background: rgba(255, 255, 255, 0.08);
    pointer-events: none;
  }
  .joy-cross-h { left: 8px; right: 8px; top: 50%; height: 1px; }
  .joy-cross-v { top: 8px; bottom: 8px; left: 50%; width: 1px; }
  .joy-puck {
    position: absolute;
    width: 54px;
    height: 54px;
    margin-left: -27px;
    margin-top: -27px;
    left: 50%;
    top: 50%;
    border-radius: 50%;
    background: radial-gradient(circle at 35% 35%, #73a2ff, #365fb3);
    border: 2px solid #dce8ff;
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.5);
    pointer-events: none;
  }
  .joy-controls-col {
    flex: 1 1 260px;
    display: flex;
    flex-direction: column;
    gap: 8px;
    min-width: 0;
  }
  .joy-btn-row {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .joy-btn {
    flex: 1 1 90px;
    min-height: 44px;
    padding: 8px 10px;
    border-radius: 8px;
    border: 1px solid #3c4656;
    background: #252c37;
    color: var(--text);
    font-size: 13px;
    font-weight: 700;
    cursor: pointer;
    touch-action: manipulation;
    user-select: none;
    -webkit-user-select: none;
  }
  .joy-btn.active { background: #1E5631; border-color: #50C878; color: #e9fff0; }
  .joy-btn.override-on { background: #D97706; border-color: #FBBF24; color: #111111; }
  .joy-btn.strobe-btn {
    background: #5c1919;
    border-color: #b83232;
    touch-action: none;
  }
  .joy-btn.strobe-btn.active {
    background: #ff3b30;
    border-color: #ffffff;
    color: #ffffff;
  }
  .joy-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .joy-chip {
    padding: 7px 10px;
    border-radius: 6px;
    border: 1px solid #3c4656;
    background: #1b2029;
    color: var(--text);
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    touch-action: manipulation;
  }
  .joy-chip.active { border-width: 2px; border-color: #50C878; }
  .joy-dim-row {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 12px;
    color: var(--muted);
  }
  .joy-dim-row input[type="range"] {
    flex: 1;
    height: 32px;
    accent-color: #50C878;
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

  <div id="pinOverlay" class="offline-overlay hidden" role="dialog" aria-modal="true">
    <div class="offline-card">
      <h2>PIN Required</h2>
      <p>Enter your operator PIN to connect to the Web Remote.</p>
      <div style="display:flex;gap:8px;margin-top:12px;">
        <input id="pinInput" type="password" inputmode="numeric" placeholder="PIN" style="flex:1;padding:10px;border-radius:6px;border:1px solid #3d424a;background:#111614;color:#e6ece8;font-size:16px;text-align:center;" />
        <button class="btn btn-go" id="pinSubmitBtn" style="flex:0 0 auto;padding:10px 18px;">Unlock</button>
      </div>
      <div class="offline-meta" id="pinError" style="color:#f28b82;margin-top:8px;"></div>
    </div>
  </div>

  <header>
    <h1 id="showName">QCue Web Remote</h1>
    <div style="display:flex;align-items:center;gap:8px;">
      <span id="userBadge" class="hidden" style="font-size:12px;color:#93A599;"></span>
      <button id="logoutBtn" class="hidden" style="background:transparent;color:#93A599;border:1px solid #2c3a32;border-radius:4px;padding:2px 8px;font-size:11px;cursor:pointer;">Sign out</button>
      <div id="statusDot" class="status-dot" title="Connected"></div>
    </div>
  </header>

  <main id="panelsContainer">
    <!-- Transport (GO / Pause / Stop) -->
    <section class="section" data-panel="transport">
      <div class="section-header" id="transportToggle">
        <div class="section-title-group">
          <span class="panel-drag-handle" title="Drag to reorder panel" aria-label="Drag to reorder Transport">⠿</span>
          <span>Transport</span>
        </div>
        <span class="section-arrow" id="transportArrow">▾</span>
      </div>
      <div class="section-body" id="transportBody">
        <div class="transport">
          <button class="btn btn-go" id="goBtn">GO [Space]</button>
          <button class="btn btn-pause" id="pauseBtn">Pause [P]</button>
          <button class="btn btn-stop" id="stopBtn">Stop [Esc]</button>
        </div>
      </div>
    </section>

    <!-- Next / Selected Cue Prompter -->
    <section class="section" data-panel="standby">
      <div class="section-header" id="standbyToggle">
        <div class="section-title-group">
          <span class="panel-drag-handle" title="Drag to reorder panel" aria-label="Drag to reorder Next Cue">⠿</span>
          <span>Next Cue</span>
        </div>
        <span class="section-arrow" id="standbyArrow">▾</span>
      </div>
      <div class="section-body" id="standbyBody">
        <div id="standbyBox" class="standby-box">
          <div id="standbyCueNum" class="standby-cue-num" style="display:none;"></div>
          <div id="standbyCueName" class="standby-cue-name standby-empty">No Cue Selected</div>
        </div>
        <div class="standby-size-bar">
          <button type="button" id="standbyFullBtn" class="standby-size-btn standby-full-btn" title="Toggle full screen">⛶ Full Screen</button>
        </div>
      </div>
    </section>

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

    <!-- Followspot / Joystick (touch + HTML5 Gamepad for Pi/tablet/mobile) -->
    <section class="section" data-panel="joystick">
      <div class="section-header collapsed" id="joyToggle">
        <div class="section-title-group">
          <span class="panel-drag-handle" title="Drag to reorder panel" aria-label="Drag to reorder Followspot Joystick">⠿</span>
          <span>Followspot / Joystick</span>
        </div>
        <span class="section-arrow" id="joyArrow">▸</span>
      </div>
      <div class="section-body hidden" id="joyBody">
        <div class="joy-wrap">
          <div class="joy-top">
            <select id="joySlotSelect" class="joy-select"></select>
            <span id="joyStatusPill" class="joy-pill">DISARMED</span>
            <span id="joySourceBadge" class="joy-pill">Touch Pad</span>
            <button id="joyGpToggle" class="joy-btn" style="flex:0 0 auto;min-height:34px;padding:6px 10px;font-size:11px;" title="Enable forwarding a USB/Bluetooth controller attached to this browser (off by default to avoid overlapping desktop Spot controllers)">Gamepad: Off</button>
            <button id="joyOverrideBtn" class="joy-btn" style="flex:0 0 auto;min-height:34px;padding:6px 12px;">OVERRIDE</button>
          </div>
          <div id="joyEmptyMsg" class="empty-msg" style="display:none;">No Followspot slots configured. Add a slot in Lighting → Joystick.</div>
          <div id="joyMain" class="joy-main">
            <div class="joy-pad-row">
              <div class="joy-pad-col">
                <div id="joyPad" class="joy-pad">
                  <div class="joy-cross-h"></div>
                  <div class="joy-cross-v"></div>
                  <div id="joyPuck" class="joy-puck"></div>
                </div>
                <div class="joy-btn-row joy-mode-row">
                  <button id="joyModeBtn" class="joy-btn" style="min-height:34px;font-size:12px;">Mode: Relative</button>
                  <button id="joyHomeBtn" class="joy-btn" style="min-height:34px;font-size:12px;">Home</button>
                </div>
                <div class="joy-btn-row joy-mode-row">
                  <button id="joyInvHBtn" class="joy-btn" style="min-height:30px;font-size:11px;padding:4px 6px;">Invert H</button>
                  <button id="joyInvVBtn" class="joy-btn" style="min-height:30px;font-size:11px;padding:4px 6px;">Invert V</button>
                </div>
                <div id="joyPosLbl" style="font-size:11px;color:var(--muted);font-family:monospace;">Pan 32768 / Tilt 16384</div>
              </div>
              <div id="joyWebBtnsCard" class="joy-web-card" style="display:none;"></div>
            </div>
            <div class="joy-controls-col">
              <div class="joy-btn-row">
                <button id="joyStrobeBtn" class="joy-btn strobe-btn">HOLD STROBE</button>
                <button id="joyFineBtn" class="joy-btn">Fine 0.25x</button>
                <button id="joyFastBtn" class="joy-btn">Fast 2x</button>
                <button id="joyParkBtn" class="joy-btn">Park</button>
              </div>
              <div class="joy-dim-row">
                <span>Spot Dim:</span>
                <input id="joyDimSlider" type="range" min="0" max="255" value="255">
                <span id="joyDimVal" style="width:36px;text-align:right;color:var(--text);">Cue</span>
                <button id="joyDimRelBtn" class="joy-chip">Cue</button>
              </div>
              <div class="joy-btn-row">
                <button id="joyZoomOutBtn" class="joy-btn" style="min-height:38px;">Zoom -</button>
                <button id="joyZoomInBtn" class="joy-btn" style="min-height:38px;">Zoom +</button>
                <button id="joyColorPrevBtn" class="joy-btn" style="min-height:38px;">◀ Color</button>
                <button id="joyColorNextBtn" class="joy-btn" style="min-height:38px;">Color ▶</button>
              </div>
              <div id="joyColorChips" class="joy-chips"></div>
              <div class="joy-btn-row">
                <button id="joyGoboPrevBtn" class="joy-btn" style="min-height:38px;">◀ Gobo</button>
                <button id="joyGoboNextBtn" class="joy-btn" style="min-height:38px;">Gobo ▶</button>
              </div>
              <div id="joyGoboChips" class="joy-chips"></div>
            </div>
          </div>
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
  transport: { headerId: 'transportToggle', bodyId: 'transportBody', arrowId: 'transportArrow' },
  standby: {
    headerId: 'standbyToggle',
    bodyId: 'standbyBody',
    arrowId: 'standbyArrow',
    onExpand: () => fitStandbyText(),
  },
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
  joystick: { headerId: 'joyToggle', bodyId: 'joyBody', arrowId: 'joyArrow' },
};
const VALID_PANELS = ['transport', 'standby', 'cuelist', 'cards', 'mapping', 'joystick'];
let currentLayout = {
  order: ['transport', 'standby', 'cuelist', 'cards', 'mapping', 'joystick'],
  expanded: { transport: true, standby: true, cuelist: true, cards: false, mapping: false, joystick: false },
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
  // Always let /api/stop (panic) bypass actionInFlight
  const isStop = path === '/api/stop';
  if (!isConnected || (actionInFlight && !isStop)) return;
  if (!isStop) actionInFlight = true;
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
    if (!isStop) actionInFlight = false;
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
      if (!s || (!s.cue_number && !s.is_special_lx)) {
        btn.classList.add('empty');
        lbl.textContent = '—';
        btn.disabled = true;
      } else {
        const title = s.label || s.cue_name || (s.is_special_lx ? 'Missing Special' : 'Missing Cue');
        if (s.is_special_lx) {
          lbl.textContent = s.state === 'running' ? `SPECIAL\n${title}\n● ACTIVE` : `SPECIAL\n${title}`;
        } else {
          lbl.textContent = `Q${s.cue_number}\n${title}`;
        }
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
            btn.style.borderColor = s.is_special_lx ? '#fbbf24' : '#3fb950';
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
  renderStandbyCue(state);
  renderJoystick(state.joystick);
}

let lastStandbyTextKey = '';

function fitStandbyText() {
  const box = $('standbyBox');
  if (!box || box.clientWidth <= 0 || box.clientHeight <= 0) return;
  const maxW = Math.max(40, box.clientWidth - 28);
  const maxH = Math.max(36, box.clientHeight - 24);
  let lo = 12;
  let hi = 240;
  let best = lo;
  // Temporarily allow unconstrained wrapping check inside box
  const prevOverflow = box.style.overflow;
  box.style.overflow = 'hidden';
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    box.style.fontSize = `${mid}px`;
    if (box.scrollWidth <= box.clientWidth + 1 && box.scrollHeight <= box.clientHeight + 1 && maxW > 0 && maxH > 0) {
      best = mid;
      lo = mid + 1;
    } else {
      hi = mid - 1;
    }
  }
  box.style.fontSize = `${best}px`;
  box.style.overflow = prevOverflow;
}

function setStandbyFullscreen(on) {
  const sec = document.querySelector('section[data-panel="standby"]');
  const btn = $('standbyFullBtn');
  if (!sec || !btn) return;
  sec.classList.toggle('standby-fullscreen', !!on);
  btn.textContent = on ? '✕ Exit Full' : '⛶ Full Screen';
  try {
    if (on && document.documentElement.requestFullscreen && !document.fullscreenElement) {
      document.documentElement.requestFullscreen().catch(() => {});
    } else if (!on && document.fullscreenElement && document.exitFullscreen) {
      document.exitFullscreen().catch(() => {});
    }
  } catch (_e) {}
  requestAnimationFrame(() => fitStandbyText());
}

window.addEventListener('resize', () => fitStandbyText());
if ($('standbyFullBtn')) {
  $('standbyFullBtn').addEventListener('click', () => {
    const sec = document.querySelector('section[data-panel="standby"]');
    const isFull = !!(sec && sec.classList.contains('standby-fullscreen'));
    setStandbyFullscreen(!isFull);
  });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') {
      const sec = document.querySelector('section[data-panel="standby"]');
      if (sec && sec.classList.contains('standby-fullscreen')) setStandbyFullscreen(false);
    }
  });
  document.addEventListener('fullscreenchange', () => {
    if (!document.fullscreenElement) {
      const sec = document.querySelector('section[data-panel="standby"]');
      if (sec && sec.classList.contains('standby-fullscreen')) {
        sec.classList.remove('standby-fullscreen');
        $('standbyFullBtn').textContent = '⛶ Full Screen';
        requestAnimationFrame(() => fitStandbyText());
      }
    }
  });
}

function renderStandbyCue(state) {
  const box = $('standbyBox');
  const numEl = $('standbyCueNum');
  const nameEl = $('standbyCueName');
  if (!box || !numEl || !nameEl) return;
  const cues = Array.isArray(state && state.cues) ? state.cues : [];
  const sid = state && state.standby_cue_id;
  const cue = sid ? cues.find(c => c.id === sid) : null;
  if (!cue) {
    box.style.backgroundColor = '#141921';
    box.style.borderColor = '#2e3846';
    box.style.color = '';
    numEl.style.display = 'none';
    numEl.textContent = '';
    nameEl.className = 'standby-cue-name standby-empty';
    nameEl.textContent = 'No Cue Selected';
    lastStandbyTextKey = '__empty__';
    return;
  }
  const col = (cue.row_color || cue.color || '').trim();
  if (col && col.startsWith('#')) {
    box.style.backgroundColor = col;
    box.style.borderColor = col;
    box.style.color = isLightHex(col) ? '#111111' : '#FFFFFF';
  } else {
    box.style.backgroundColor = '#1c2430';
    box.style.borderColor = '#50C878';
    box.style.color = '#FFFFFF';
  }
  const cnum = String(cue.number || '').trim();
  if (cnum) {
    numEl.style.display = 'inline-block';
    numEl.textContent = `Q${cnum}`;
  } else {
    numEl.style.display = 'none';
    numEl.textContent = '';
  }
  const cname = cue.name || '(Untitled Cue)';
  nameEl.className = 'standby-cue-name';
  nameEl.textContent = cname;
  const textKey = `${cnum}|${cname}`;
  if (textKey !== lastStandbyTextKey) {
    lastStandbyTextKey = textKey;
    requestAnimationFrame(() => fitStandbyText());
  }
}

let selectedJoySlotId = '';
let joyMode = 'relative';
let joyTouchXY = null;
let joyAbsXY = null;
let joyStrobeHeld = false;
let joyFine = false;
let joyFast = false;
let joyInFlight = false;
let lastJoySentAt = 0;
let lastJoyState = null;

function activeJoySlot(joyState) {
  const slots = (joyState && joyState.slots) || [];
  if (!slots.length || !selectedJoySlotId) return null;
  const found = slots.find(s => s.id === selectedJoySlotId);
  if (!found) {
    selectedJoySlotId = '';
    return null;
  }
  return found;
}

let lastJoySlotsSig = '';

function renderJoystick(joyState) {
  lastJoyState = joyState || { slots: [] };
  const slots = (joyState && joyState.slots) || [];
  const sel = $('joySlotSelect');
  const slotsSig = slots.map(s => `${s.id}:${s.name || ''}:${s.enabled !== false}:${!!s.is_web_remote}:${s.device_id || ''}`).join('|');
  const selFocused = document.activeElement === sel;
  if (slotsSig !== lastJoySlotsSig && (!selFocused || sel.options.length === 0)) {
    lastJoySlotsSig = slotsSig;
    sel.innerHTML = '';
    const noneOpt = document.createElement('option');
    noneOpt.value = '';
    noneOpt.textContent = 'Unassigned (None)';
    sel.appendChild(noneOpt);
    for (const s of slots) {
      const opt = document.createElement('option');
      opt.value = s.id;
      const enabled = s.enabled !== false;
      const isWeb = !!s.is_web_remote;
      if (!enabled) {
        opt.textContent = `${s.name || s.id} (Disabled)`;
        opt.disabled = true;
        opt.style.color = '#6e7681';
      } else if (!isWeb) {
        const reason = s.device_id ? 'Local Controller' : 'Unassigned';
        opt.textContent = `${s.name || s.id} (${reason})`;
        opt.disabled = true;
        opt.style.color = '#6e7681';
      } else {
        opt.textContent = s.name || s.id;
      }
      sel.appendChild(opt);
    }
  }
  const slot = activeJoySlot(joyState);
  const desiredVal = slot ? slot.id : '';
  if (!selFocused && sel.value !== desiredVal) {
    sel.value = desiredVal;
  }

  const mainEl = $('joyMain');
  const pill = $('joyStatusPill');
  const pad = $('joyPad');
  const ovBtn = $('joyOverrideBtn');
  if (!slots.length) {
    $('joyEmptyMsg').style.display = 'block';
    mainEl.style.display = 'none';
    pill.textContent = 'NO SLOTS';
    pill.className = 'joy-pill';
    ovBtn.disabled = true;
    ovBtn.style.opacity = '0.45';
    ovBtn.classList.remove('override-on');
    pad.classList.remove('override-glow', 'armed-glow');
    renderWebCustomButtons(null);
    return;
  }

  $('joyEmptyMsg').style.display = 'none';
  mainEl.style.display = 'flex';
  if (!slot) {
    mainEl.style.opacity = '0.4';
    mainEl.style.pointerEvents = 'none';
    pill.textContent = 'UNASSIGNED';
    pill.className = 'joy-pill';
    ovBtn.disabled = true;
    ovBtn.style.opacity = '0.45';
    ovBtn.classList.remove('override-on');
    pad.classList.remove('override-glow', 'armed-glow');
    $('joyPosLbl').textContent = 'Select a Followspot slot';
    $('joyDimVal').textContent = '—';
    $('joyColorChips').innerHTML = '';
    $('joyGoboChips').innerHTML = '';
    renderWebCustomButtons(null);
    return;
  }

  const slotEnabled = slot.enabled !== false && !!slot.is_web_remote;
  mainEl.style.opacity = slotEnabled ? '1' : '0.4';
  mainEl.style.pointerEvents = slotEnabled ? 'auto' : 'none';

  ovBtn.disabled = !slotEnabled;
  ovBtn.style.opacity = slotEnabled ? '1' : '0.45';
  pad.classList.remove('override-glow', 'armed-glow');
  ovBtn.classList.toggle('override-on', slotEnabled && !!slot.manual_override);
  if (slot.enabled === false) {
    pill.textContent = 'DISABLED';
    pill.className = 'joy-pill';
  } else if (!slot.is_web_remote) {
    pill.textContent = slot.device_id ? 'LOCAL ONLY' : 'UNASSIGNED';
    pill.className = 'joy-pill';
  } else if (slot.manual_override) {
    pill.textContent = 'OVERRIDE LOCKED';
    pill.className = 'joy-pill override';
    pad.classList.add('override-glow');
  } else if (slot.active) {
    pill.textContent = 'CUE ARMED';
    pill.className = 'joy-pill armed';
    pad.classList.add('armed-glow');
  } else {
    pill.textContent = 'DISARMED';
    pill.className = 'joy-pill';
  }
  $('joyPosLbl').textContent = `Pan ${slot.pan_16bit || 0} / Tilt ${slot.tilt_16bit || 0}`;
  $('joyParkBtn').classList.toggle('active', !!slot.parked);
  $('joyInvHBtn').classList.toggle('active', !!slot.invert_pan);
  $('joyInvVBtn').classList.toggle('active', !!slot.invert_tilt);
  $('joyStrobeBtn').classList.toggle('active', !!slot.hot_strobe || joyStrobeHeld);
  if (slot.dimmer !== null && slot.dimmer !== undefined) {
    $('joyDimSlider').value = String(slot.dimmer);
    $('joyDimVal').textContent = `${Math.round((slot.dimmer / 255) * 100)}%`;
  } else {
    $('joyDimVal').textContent = 'Cue';
  }

  const cWrap = $('joyColorChips');
  cWrap.innerHTML = '';
  (slot.color_steps || []).forEach((cs, idx) => {
    const b = document.createElement('button');
    b.className = 'joy-chip' + (idx === slot.color_idx ? ' active' : '');
    b.textContent = cs.label || `C${idx + 1}`;
    if (cs.mode !== 'channel' && Array.isArray(cs.rgbwauv) && cs.rgbwauv.length >= 3) {
      const hex = '#' + cs.rgbwauv.slice(0, 3).map(v => Math.max(0, Math.min(255, v | 0)).toString(16).padStart(2, '0')).join('');
      b.style.backgroundColor = hex;
      b.style.color = isLightHex(hex) ? '#111111' : '#ffffff';
    }
    b.addEventListener('click', () => postJoyAction(slot.id, 'color_set', idx));
    cWrap.appendChild(b);
  });

  const gWrap = $('joyGoboChips');
  gWrap.innerHTML = '';
  (slot.gobo_steps || []).forEach((gs, idx) => {
    const b = document.createElement('button');
    b.className = 'joy-chip' + (idx === slot.gobo_idx ? ' active' : '');
    b.textContent = gs.label || `G${idx + 1}`;
    b.addEventListener('click', () => postJoyAction(slot.id, 'gobo_set', idx));
    gWrap.appendChild(b);
  });

  renderWebCustomButtons(slot);
}

const activeWebButtons = new Set();
const webBtnDownTs = new Map();
const webBtnReleaseTimers = new Map();
let lastWebButtonsKey = '';

function renderWebCustomButtons(slot) {
  const card = $('joyWebBtnsCard');
  if (!card) return;
  const btns = Array.isArray(slot && slot.web_buttons) ? slot.web_buttons : [];
  if (!btns.length) {
    card.style.display = 'none';
    card.innerHTML = '';
    lastWebButtonsKey = '';
    return;
  }
  card.style.display = 'grid';
  const count = btns.length;
  const cols = count > 12 ? 3 : 2;
  const fontSize = count > 16 ? '9px' : (count > 10 ? '10px' : '11px');
  card.style.gridTemplateColumns = `repeat(${cols}, minmax(0, 1fr))`;

  const key = slot.id + '|' + btns.map(b => `${b.code}:${b.label}:${b.color}:${b.press_mode}`).join(';');
  if (key === lastWebButtonsKey) {
    card.querySelectorAll('.joy-web-btn').forEach(el => {
      const code = el.dataset.code;
      const b = btns.find(x => x.code === code);
      const isDown = activeWebButtons.has(code);
      const isTog = !!(b && b.press_mode === 'toggle' && b.active);
      const isHold = !!(b && b.press_mode === 'hold' && (isDown || b.active));
      el.classList.toggle('active', isDown);
      el.classList.toggle('toggled', isTog);
      el.classList.toggle('hold-on', isHold);
    });
    return;
  }
  lastWebButtonsKey = key;
  card.innerHTML = '';
  btns.forEach(b => {
    const el = document.createElement('button');
    el.type = 'button';
    const isDown = activeWebButtons.has(b.code);
    const isTog = b.press_mode === 'toggle' && !!b.active;
    const isHold = b.press_mode === 'hold' && (isDown || !!b.active);
    el.className = 'joy-web-btn' + (isDown ? ' active' : '') + (isTog ? ' toggled' : '') + (isHold ? ' hold-on' : '');
    el.dataset.code = b.code;
    const hex = (typeof b.color === 'string' && b.color.startsWith('#')) ? b.color : '#2E3A4A';
    el.style.backgroundColor = hex;
    el.style.color = isLightHex(hex) ? '#111111' : '#ffffff';
    el.style.fontSize = fontSize;
    if (b.label && b.label !== b.num) {
      const badge = document.createElement('span');
      badge.className = 'web-btn-num';
      badge.textContent = b.num;
      el.appendChild(badge);
    }
    if (b.press_mode === 'toggle' || b.press_mode === 'hold') {
      const dot = document.createElement('span');
      dot.className = 'web-btn-mode';
      dot.title = b.press_mode === 'toggle' ? 'Toggle' : 'Hold';
      el.appendChild(dot);
    }
    const txt = document.createElement('span');
    txt.textContent = b.label || b.num;
    el.appendChild(txt);

    if (b.press_mode === 'toggle') {
      el.addEventListener('click', e => {
        e.preventDefault();
        el.classList.toggle('toggled');
        postJoyAction(slot.id, 'web_button_toggle', b.code);
      });
    } else if (b.press_mode === 'trigger') {
      el.addEventListener('pointerdown', e => {
        e.preventDefault();
        el.classList.add('active');
        setTimeout(() => el.classList.remove('active'), 120);
        postJoyAction(slot.id, 'web_button_trigger', b.code);
      });
    } else {
      const pressDown = e => {
        e.preventDefault();
        try { el.setPointerCapture(e.pointerId); } catch (_e) {}
        if (webBtnReleaseTimers.has(b.code)) {
          clearTimeout(webBtnReleaseTimers.get(b.code));
          webBtnReleaseTimers.delete(b.code);
        }
        activeWebButtons.add(b.code);
        el.classList.add('active', 'hold-on');
        sendJoyFrame({
          touch_xy: joyTouchXY,
          abs_xy: joyAbsXY,
          pressed: Array.from(activeWebButtons),
          hold_strobe: joyStrobeHeld,
          fine: joyFine,
          fast: joyFast,
          source_label: 'Web Buttons',
        }, true);
      };
      const pressUp = e => {
        if (e) e.preventDefault();
        activeWebButtons.delete(b.code);
        el.classList.remove('active', 'hold-on');
        sendJoyFrame({
          touch_xy: joyTouchXY,
          abs_xy: joyAbsXY,
          pressed: Array.from(activeWebButtons),
          hold_strobe: joyStrobeHeld,
          fine: joyFine,
          fast: joyFast,
          source_label: 'Web Buttons',
        }, true);
      };
      el.addEventListener('pointerdown', pressDown);
      el.addEventListener('pointerup', pressUp);
      el.addEventListener('pointercancel', pressUp);
    }
    card.appendChild(el);
  });
}

async function postJoyAction(slotId, action, param = '') {
  if (!isConnected || !slotId) return;
  try {
    const res = await fetchWithTimeout('/api/joystick_action', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ slot_id: slotId, action, param }),
    }, 1500);
    if (res.ok) {
      const data = await res.json();
      if (data.joystick) renderJoystick(data.joystick);
    }
  } catch (_e) {}
}

async function sendJoyFrame(payload, force = false) {
  if (!isConnected || !selectedJoySlotId) return;
  const now = performance.now();
  if (!force && (joyInFlight || now - lastJoySentAt < 26)) return;
  joyInFlight = true;
  lastJoySentAt = now;
  try {
    await fetchWithTimeout('/api/joystick', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ slot_id: selectedJoySlotId, ...payload }),
    }, 800);
  } catch (_e) {
  } finally {
    joyInFlight = false;
  }
}

$('joySlotSelect').addEventListener('change', e => {
  selectedJoySlotId = e.target.value;
  if (lastJoyState) renderJoystick(lastJoyState);
});
$('joyOverrideBtn').addEventListener('click', () => postJoyAction(selectedJoySlotId, 'joystick_override'));
$('joyHomeBtn').addEventListener('click', () => postJoyAction(selectedJoySlotId, 'home'));
$('joyInvHBtn').addEventListener('click', () => postJoyAction(selectedJoySlotId, 'toggle_invert_pan'));
$('joyInvVBtn').addEventListener('click', () => postJoyAction(selectedJoySlotId, 'toggle_invert_tilt'));
$('joyParkBtn').addEventListener('click', () => postJoyAction(selectedJoySlotId, 'park_toggle'));
$('joyZoomOutBtn').addEventListener('click', () => postJoyAction(selectedJoySlotId, 'zoom_step', -1));
$('joyZoomInBtn').addEventListener('click', () => postJoyAction(selectedJoySlotId, 'zoom_step', 1));
$('joyColorPrevBtn').addEventListener('click', () => postJoyAction(selectedJoySlotId, 'color_prev'));
$('joyColorNextBtn').addEventListener('click', () => postJoyAction(selectedJoySlotId, 'color_next'));
$('joyGoboPrevBtn').addEventListener('click', () => postJoyAction(selectedJoySlotId, 'gobo_prev'));
$('joyGoboNextBtn').addEventListener('click', () => postJoyAction(selectedJoySlotId, 'gobo_next'));
$('joyDimSlider').addEventListener('input', e => postJoyAction(selectedJoySlotId, 'dimmer_set', parseInt(e.target.value, 10)));
$('joyDimRelBtn').addEventListener('click', () => postJoyAction(selectedJoySlotId, 'dimmer_set', ''));

$('joyFineBtn').addEventListener('click', () => {
  joyFine = !joyFine;
  if (joyFine) joyFast = false;
  $('joyFineBtn').classList.toggle('active', joyFine);
  $('joyFastBtn').classList.toggle('active', joyFast);
});
$('joyFastBtn').addEventListener('click', () => {
  joyFast = !joyFast;
  if (joyFast) joyFine = false;
  $('joyFastBtn').classList.toggle('active', joyFast);
  $('joyFineBtn').classList.toggle('active', joyFine);
});
$('joyModeBtn').addEventListener('click', () => {
  joyMode = joyMode === 'relative' ? 'absolute' : 'relative';
  $('joyModeBtn').textContent = joyMode === 'relative' ? 'Mode: Relative' : 'Mode: Absolute';
  $('joyPad').classList.toggle('abs', joyMode === 'absolute');
  joyTouchXY = null;
  joyAbsXY = null;
  $('joyPuck').style.left = '50%';
  $('joyPuck').style.top = '50%';
});

(function initTouchStickAndStrobe() {
  const pad = $('joyPad');
  const puck = $('joyPuck');
  let stickPtrId = null;
  let strobePtrId = null;

  function updatePad(clientX, clientY) {
    const r = pad.getBoundingClientRect();
    const cx = r.left + r.width / 2;
    const cy = r.top + r.height / 2;
    const rad = Math.max(20, r.width / 2 - 14);
    let dx = (clientX - cx) / rad;
    let dy = (clientY - cy) / rad;
    if (joyMode === 'relative') {
      const mag = Math.hypot(dx, dy);
      if (mag > 1) { dx /= mag; dy /= mag; }
      joyTouchXY = [dx, dy];
      joyAbsXY = null;
      puck.style.left = `${50 + dx * 40}%`;
      puck.style.top = `${50 + dy * 40}%`;
    } else {
      const nx = Math.max(0, Math.min(1, (clientX - r.left) / r.width));
      const ny = Math.max(0, Math.min(1, (clientY - r.top) / r.height));
      joyAbsXY = [nx, ny];
      joyTouchXY = null;
      puck.style.left = `${nx * 100}%`;
      puck.style.top = `${ny * 100}%`;
    }
  }

  function releaseStick() {
    stickPtrId = null;
    joyTouchXY = null;
    joyAbsXY = null;
    if (joyMode === 'relative') {
      puck.style.left = '50%';
      puck.style.top = '50%';
    }
    sendJoyFrame({ touch_xy: [0, 0], abs_xy: null, hold_strobe: joyStrobeHeld, fine: joyFine, fast: joyFast }, true);
  }

  pad.addEventListener('pointerdown', e => {
    if (stickPtrId !== null) return;
    e.preventDefault();
    stickPtrId = e.pointerId;
    try { pad.setPointerCapture(e.pointerId); } catch (_e) {}
    updatePad(e.clientX, e.clientY);
  });
  pad.addEventListener('pointermove', e => {
    if (e.pointerId !== stickPtrId) return;
    e.preventDefault();
    updatePad(e.clientX, e.clientY);
  });
  pad.addEventListener('pointerup', e => { if (e.pointerId === stickPtrId) releaseStick(); });
  pad.addEventListener('pointercancel', e => { if (e.pointerId === stickPtrId) releaseStick(); });

  const sBtn = $('joyStrobeBtn');
  sBtn.addEventListener('pointerdown', e => {
    e.preventDefault();
    strobePtrId = e.pointerId;
    joyStrobeHeld = true;
    sBtn.classList.add('active');
    try { sBtn.setPointerCapture(e.pointerId); } catch (_e) {}
    sendJoyFrame({ touch_xy: joyTouchXY, abs_xy: joyAbsXY, hold_strobe: true, fine: joyFine, fast: joyFast }, true);
  });
  function releaseStrobe(e) {
    if (e && e.pointerId !== undefined && e.pointerId !== strobePtrId) return;
    strobePtrId = null;
    joyStrobeHeld = false;
    sBtn.classList.remove('active');
    sendJoyFrame({ touch_xy: joyTouchXY, abs_xy: joyAbsXY, hold_strobe: false, fine: joyFine, fast: joyFast }, true);
  }
  sBtn.addEventListener('pointerup', releaseStrobe);
  sBtn.addEventListener('pointercancel', releaseStrobe);

  window.addEventListener('blur', () => { releaseStick(); releaseStrobe(); });
  document.addEventListener('visibilitychange', () => { if (document.hidden) { releaseStick(); releaseStrobe(); } });
})();

(function pollGamepadAndTouchLoop() {
  let browserGpEnabled = false;
  try { browserGpEnabled = localStorage.getItem('qcue_web_gamepad') === '1'; } catch (_e) {}
  const gpToggleBtn = $('joyGpToggle');
  function syncGpToggleUi() {
    if (!gpToggleBtn) return;
    gpToggleBtn.textContent = browserGpEnabled ? 'Gamepad: On' : 'Gamepad: Off';
    gpToggleBtn.classList.toggle('active', browserGpEnabled);
  }
  syncGpToggleUi();
  if (gpToggleBtn) {
    gpToggleBtn.addEventListener('click', () => {
      browserGpEnabled = !browserGpEnabled;
      try { localStorage.setItem('qcue_web_gamepad', browserGpEnabled ? '1' : '0'); } catch (_e) {}
      syncGpToggleUi();
    });
  }

  function readBrowserGamepad() {
    if (!browserGpEnabled || !navigator.getGamepads) return null;
    const gps = navigator.getGamepads();
    for (const gp of gps) {
      if (!gp || !gp.connected) continue;
      const axes = {};
      gp.axes.forEach((v, i) => { axes[i] = v; });
      const pressed = [];
      gp.buttons.forEach((b, i) => {
        if (b && b.pressed) {
          if (i === 12) pressed.push('hat:0:0,1');
          else if (i === 13) pressed.push('hat:0:0,-1');
          else if (i === 14) pressed.push('hat:0:-1,0');
          else if (i === 15) pressed.push('hat:0:1,0');
          else pressed.push(`btn:${i}`);
        }
      });
      return { name: gp.id || 'Browser Gamepad', axes, pressed };
    }
    return null;
  }

  let prevGpHadInput = false;
  function step() {
    const gp = readBrowserGamepad();
    const badge = $('joySourceBadge');
    if (gp) {
      badge.textContent = `🎮 ${gp.name.slice(0, 22)}`;
      badge.className = 'joy-pill armed';
    } else {
      badge.textContent = 'Touch Pad';
      badge.className = 'joy-pill';
    }
    const touching = !!(joyTouchXY || joyAbsXY || joyStrobeHeld || activeWebButtons.size);
    if (selectedJoySlotId && (touching || gp || prevGpHadInput)) {
      const mergedPressed = [];
      if (gp && gp.pressed) mergedPressed.push(...gp.pressed);
      if (activeWebButtons.size) mergedPressed.push(...activeWebButtons);
      sendJoyFrame({
        axes: gp ? gp.axes : null,
        pressed: mergedPressed.length ? mergedPressed : (gp ? [] : null),
        touch_xy: joyTouchXY,
        abs_xy: joyAbsXY,
        hold_strobe: joyStrobeHeld,
        fine: joyFine,
        fast: joyFast,
        source_label: gp ? gp.name : 'Touch Remote',
      });
      prevGpHadInput = !!gp;
    }
    requestAnimationFrame(step);
  }
  requestAnimationFrame(step);
})();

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

function showPinOverlay(show, errMsg = '') {
  const ov = $('pinOverlay');
  if (!ov) return;
  ov.classList.toggle('hidden', !show);
  const errEl = $('pinError');
  if (errEl) errEl.textContent = errMsg;
  if (show) {
    const inp = $('pinInput');
    if (inp) inp.focus();
  }
}

async function submitPin() {
  const inp = $('pinInput');
  const pin = inp ? inp.value.trim() : '';
  if (!pin) return;
  try {
    const res = await fetchWithTimeout('/api/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pin }),
    }, 3000);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showPinOverlay(true, data.error || 'Invalid PIN');
      return;
    }
    if (inp) inp.value = '';
    showPinOverlay(false);
    await refresh();
  } catch (_e) {
    showPinOverlay(true, 'Network error');
  }
}

async function logoutUser() {
  try {
    await fetchWithTimeout('/api/logout', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: '{}',
    }, 2000);
  } catch (_e) {}
  await refresh();
}

const pinSubmitEl = $('pinSubmitBtn');
if (pinSubmitEl) pinSubmitEl.addEventListener('click', submitPin);
const pinInputEl = $('pinInput');
if (pinInputEl) pinInputEl.addEventListener('keydown', (e) => { if (e.key === 'Enter') submitPin(); });
const logoutEl = $('logoutBtn');
if (logoutEl) logoutEl.addEventListener('click', logoutUser);

async function refresh() {
  if (refreshInFlight) return;
  refreshInFlight = true;
  try {
    const res = await fetchWithTimeout('/api/state', { cache: 'no-store' }, 2000);
    if (res.status === 401) {
      consecutiveFailures = 0;
      setConnected(true);
      showPinOverlay(true);
      return;
    }
    if (!res.ok) throw new Error(res.statusText || `HTTP ${res.status}`);
    const data = await res.json();
    consecutiveFailures = 0;
    lastOkAt = Date.now();
    setConnected(true);
    showPinOverlay(false);
    const ub = $('userBadge');
    const lb = $('logoutBtn');
    if (data.auth && data.auth.pin_required) {
      if (ub) { ub.textContent = data.auth.user || ''; ub.classList.remove('hidden'); }
      if (lb) lb.classList.remove('hidden');
    } else {
      if (ub) ub.classList.add('hidden');
      if (lb) lb.classList.add('hidden');
    }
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

    def __init__(
        self,
        engine: CueEngine,
        host: str = "0.0.0.0",
        port: int = 7777,
        joystick_engine: Any = None,
    ) -> None:
        self._engine = engine
        self._joystick = joystick_engine
        self.host = host
        self.port = port
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._on_test_pattern = None
        self._on_mapping_changed = None
        self._on_layout_changed = None
        self._on_access_log = None
        self._auth_lock = threading.RLock()
        self._sessions: dict[str, dict[str, str]] = {}
        self._access_log: deque[dict[str, str]] = deque(maxlen=250)
        self._layout: dict[str, Any] = {
            "order": ["transport", "standby", "cuelist", "cards", "mapping", "joystick"],
            "expanded": {"transport": True, "standby": True, "cuelist": True, "cards": False, "mapping": False, "joystick": False},
        }

    def set_access_log_callback(self, cb: Any) -> None:
        self._on_access_log = cb

    def get_access_log(self) -> list[dict[str, str]]:
        with self._auth_lock:
            return list(reversed(self._access_log))

    def clear_access_log(self) -> None:
        with self._auth_lock:
            self._access_log.clear()
        if self._on_access_log is not None:
            self._on_access_log()

    def revoke_user_sessions(self, user_id: str) -> None:
        with self._auth_lock:
            for tok in [t for t, info in self._sessions.items() if info.get("user_id") == user_id]:
                self._sessions.pop(tok, None)

    def _log_event(self, user: str, ip: str, action: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        with self._auth_lock:
            self._access_log.append({"time": ts, "user": user, "ip": ip, "action": action})
        if self._on_access_log is not None:
            try:
                self._on_access_log()
            except Exception:
                pass

    def _pin_required(self) -> bool:
        st = self._engine.show.settings
        enabled = bool(getattr(st, "web_remote_pin_enabled", False))
        users = getattr(st, "web_remote_users", None) or []
        return enabled and any(isinstance(u, dict) and str(u.get("pin", "")).strip() for u in users)

    def _find_user_by_pin(self, pin: str) -> dict[str, str] | None:
        clean = str(pin or "").strip()
        if not clean:
            return None
        users = getattr(self._engine.show.settings, "web_remote_users", None) or []
        for u in users:
            if isinstance(u, dict) and str(u.get("pin", "")).strip() and secrets.compare_digest(str(u["pin"]).strip(), clean):
                return {"id": str(u.get("id", "")), "name": str(u.get("name", "Operator") or "Operator")}
        return None

    def _sanitize_layout(self, raw: Any) -> dict[str, Any]:
        valid = ("transport", "standby", "cuelist", "cards", "mapping", "joystick")
        default_exp = {"transport": True, "standby": True, "cuelist": True, "cards": False, "mapping": False, "joystick": False}
        if not isinstance(raw, dict):
            return {"order": list(valid), "expanded": dict(default_exp)}
        raw_order = raw.get("order") or []
        order = [str(k) for k in raw_order if str(k) in valid]
        dedup: list[str] = []
        for k in order:
            if k not in dedup:
                dedup.append(k)
        if "transport" not in dedup:
            dedup.insert(0, "transport")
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
        for slot in (cfg.get("slots") or []):
            try:
                num = str(slot.get("cue_number", "")).strip()
                sp_id = str(slot.get("special_lx_id", "") or "").strip()
                if sp_id:
                    sp = show.get_special_lx(sp_id)
                    sp_active = bool(sp and self._engine.is_special_lx_active(sp.id))
                    slots_out.append(
                        {
                            "row": int(slot["row"]),
                            "col": int(slot["col"]),
                            "cue_number": num or "SP",
                            "label": str(slot.get("label", "")).strip(),
                            "color": str(slot.get("color", "")).strip()
                            or (str(getattr(sp, "color", "") or "").strip() if sp else ""),
                            "cue_id": sp.id if sp else None,
                            "cue_name": sp.name if sp else "",
                            "state": ("running" if sp_active else "loaded") if sp else "missing",
                            "is_special_lx": True,
                        }
                    )
                    continue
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
                        "is_special_lx": False,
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
            "joystick": self._joystick.build_web_state() if self._joystick is not None else {"cue_armed": False, "manual_override": False, "any_active": False, "slots": []},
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
                try:
                    length = int(self.headers.get("Content-Length", "0") or 0)
                except (TypeError, ValueError):
                    return {}
                if length <= 0 or length > 1_048_576:
                    return {}
                raw = self.rfile.read(length)
                try:
                    parsed = json.loads(raw.decode("utf-8"))
                    return parsed if isinstance(parsed, dict) else {}
                except (UnicodeDecodeError, json.JSONDecodeError):
                    return {}

            def _client_ip(self) -> str:
                return str(self.client_address[0]) if self.client_address else ""

            def _session_token(self) -> str:
                hdr_tok = str(self.headers.get("X-QCue-Token", "") or "").strip()
                if hdr_tok:
                    return hdr_tok
                raw_cookie = self.headers.get("Cookie", "")
                if raw_cookie:
                    jar = SimpleCookie()
                    try:
                        jar.load(raw_cookie)
                        morsel = jar.get("qcue_session")
                        if morsel is not None:
                            return str(morsel.value).strip()
                    except Exception:
                        pass
                return ""

            def _current_session(self) -> dict[str, str] | None:
                tok = self._session_token()
                if not tok:
                    return None
                with server._auth_lock:
                    return server._sessions.get(tok)

            def _require_auth(self) -> tuple[bool, str]:
                if not server._pin_required():
                    return True, "Guest"
                sess = self._current_session()
                if sess is not None:
                    return True, str(sess.get("name", "Operator"))
                self._send_json({"error": "auth_required"}, 401)
                return False, ""

            def _check_csrf(self) -> bool:
                ct = str(self.headers.get("Content-Type", "") or "").lower().strip()
                if not ct.startswith("application/json"):
                    self._send_json({"error": "content_type_required"}, 415)
                    return False
                origin = str(self.headers.get("Origin", "") or "").strip()
                if origin:
                    o_host = urlparse(origin).netloc.lower()
                    req_host = str(self.headers.get("Host", "") or "").lower().strip()
                    if o_host and req_host and o_host != req_host:
                        self._send_json({"error": "cross_origin_blocked"}, 403)
                        return False
                return True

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
                elif path == "/api/auth_status":
                    req = server._pin_required()
                    sess = self._current_session()
                    self._send_json({
                        "pin_required": req,
                        "authenticated": (not req) or (sess is not None),
                        "user": str(sess.get("name", "")) if sess else "",
                    })
                elif path == "/api/state":
                    ok, user_name = self._require_auth()
                    if not ok:
                        return
                    st = server._build_state()
                    st["auth"] = {
                        "pin_required": server._pin_required(),
                        "user": user_name if server._pin_required() else "",
                    }
                    self._send_json(st)
                else:
                    self._send_json({"error": "not_found"}, 404)

            def do_POST(self) -> None:  # noqa: N802
                path = urlparse(self.path).path
                if not self._check_csrf():
                    return
                body = self._read_json()
                ip = self._client_ip()
                if path == "/api/login":
                    pin = str(body.get("pin", "") or "")
                    user = server._find_user_by_pin(pin)
                    if user is None:
                        server._log_event("?", ip, "LOGIN FAILED")
                        self._send_json({"error": "Invalid PIN"}, 401)
                        return
                    tok = secrets.token_urlsafe(24)
                    with server._auth_lock:
                        server._sessions[tok] = {"user_id": user["id"], "name": user["name"], "ip": ip}
                    server._log_event(user["name"], ip, "LOGIN")
                    data = json.dumps({"ok": True, "user": user["name"], "token": tok}).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Set-Cookie", f"qcue_session={tok}; HttpOnly; SameSite=Strict; Path=/")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                if path == "/api/logout":
                    tok = self._session_token()
                    with server._auth_lock:
                        sess = server._sessions.pop(tok, None)
                    if sess:
                        server._log_event(str(sess.get("name", "Operator")), ip, "LOGOUT")
                    data = json.dumps({"ok": True}).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Set-Cookie", "qcue_session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return

                ok, user_name = self._require_auth()
                if not ok:
                    return
                if path == "/api/go":
                    server._engine.go()
                    server._log_event(user_name, ip, "GO")
                    self._send_json({"ok": True})
                elif path == "/api/stop":
                    server._engine.panic()
                    server._log_event(user_name, ip, "STOP / PANIC")
                    self._send_json({"ok": True})
                elif path == "/api/stop_cue":
                    cue_id = str(body.get("cue_id", "")).strip()
                    if cue_id:
                        server._engine.fade_stop_cue(cue_id)
                        server._log_event(user_name, ip, f"STOP CUE {cue_id[:8]}")
                    self._send_json({"ok": True})
                elif path == "/api/pause_resume":
                    server._toggle_pause_resume()
                    server._log_event(user_name, ip, "PAUSE/RESUME")
                    self._send_json({"ok": True})
                elif path == "/api/trigger":
                    cue_id = str(body.get("cue_id", "")).strip()
                    if cue_id:
                        server._engine.trigger_out_of_band(cue_id, source="web")
                        server._log_event(user_name, ip, f"TRIGGER {cue_id[:8]}")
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
                        if not (math.isfinite(x) and math.isfinite(y)):
                            raise ValueError("non-finite")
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
                elif path == "/api/joystick":
                    if server._joystick is not None:
                        sid = str(body.get("slot_id", "")).strip()
                        if sid:
                            t_xy = body.get("touch_xy")
                            a_xy = body.get("abs_xy")
                            server._joystick.ingest_web_input(
                                sid,
                                axes=body.get("axes"),
                                pressed=body.get("pressed"),
                                touch_xy=(tuple(t_xy) if isinstance(t_xy, (list, tuple)) and len(t_xy) == 2 else None),
                                abs_xy=(tuple(a_xy) if isinstance(a_xy, (list, tuple)) and len(a_xy) == 2 else None),
                                hold_strobe=bool(body.get("hold_strobe", False)),
                                fine=bool(body.get("fine", False)),
                                fast=bool(body.get("fast", False)),
                                source_label=str(body.get("source_label") or "Web Remote"),
                            )
                    self._send_json({"ok": True})
                elif path == "/api/joystick_action":
                    if server._joystick is not None:
                        sid = str(body.get("slot_id", "")).strip()
                        action = str(body.get("action", "")).strip()
                        param = body.get("param", "")
                        if sid and action:
                            server._joystick.trigger_slot_action(sid, action, param)
                    self._send_json(
                        {
                            "ok": True,
                            "joystick": server._joystick.build_web_state() if server._joystick is not None else {},
                        }
                    )
                else:
                    self._send_json({"error": "not_found"}, 404)

        self._httpd = ThreadingHTTPServer((self.host, self.port), Handler)
        self._httpd.daemon_threads = True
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
