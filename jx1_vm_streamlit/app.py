from __future__ import annotations

import html
import json
import os
import re
import time
from pathlib import Path
from typing import Callable

import streamlit as st

from jx1_vm_tool import (
    DEFAULT_MSSQL_DATABASE,
    DEFAULT_MSSQL_HOST,
    DEFAULT_MSSQL_PASSWORD,
    DEFAULT_MSSQL_PORT,
    DEFAULT_MSSQL_USER,
    DEFAULT_MYSQL_HOST,
    DEFAULT_MYSQL_PORT,
    DEFAULT_PAYSYS_ACCOUNT_PORT,
    DEFAULT_PAYSYS_EXE,
    DEFAULT_RELAYSERVER_EXE,
    DEFAULT_RELAYSERVER_PORT,
    JX1VMClient,
    VMConfig,
    tail_local_log,
)

APP_DIR = Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / "runtime_config.json"
CONFIG_KEYS = [
    "host",
    "user",
    "password",
    "game_path",
    "paysys_path",
    "relayserver_path",
    "mysql_host",
    "mssql_host",
    "mysql_port",
    "mssql_port",
    "mssql_database",
    "mssql_user",
    "mssql_password",
    "paysys_account_port",
    "relayserver_port",
    "minutes",
    "tail_lines",
]

st.set_page_config(page_title="JX1 VM Control", layout="wide")

st.markdown(
    """
<style>
:root {
    --jx-bg: #0b1220;
    --jx-bg-soft: #0f1a2d;
    --jx-panel: #121e33;
    --jx-panel-2: #17243a;
    --jx-border: #2a3a55;
    --jx-text: #e5edf8;
    --jx-muted: #8ea0b8;
    --jx-accent: #38bdf8;
    --jx-accent-2: #22c55e;
    --jx-danger: #fb7185;
    --jx-warn: #fbbf24;
    --jx-code: #10141f;
}
html, body, [data-testid="stAppViewContainer"] {
    background:
        radial-gradient(circle at top left, rgba(56, 189, 248, 0.10), transparent 30rem),
        linear-gradient(135deg, #08111f 0%, #0b1220 46%, #101827 100%);
    color: var(--jx-text);
}
.block-container {
    padding: 1.4rem 2.2rem 3rem;
    max-width: 1680px;
}
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0a1322 0%, #0d1728 100%);
    border-right: 1px solid rgba(148, 163, 184, 0.20);
}
[data-testid="stSidebar"] .block-container { padding-top: 1.1rem; }
[data-testid="stSidebar"] label, [data-testid="stSidebar"] p { color: var(--jx-muted) !important; }
[data-testid="stSidebar"] input {
    background: #0b1424 !important;
    border: 1px solid #25364f !important;
    color: var(--jx-text) !important;
}
.sidebar-brand {
    padding: 0.6rem 0 1rem;
    border-bottom: 1px solid rgba(148, 163, 184, 0.20);
    margin-bottom: 1rem;
}
.sidebar-brand .title { font-size: 1.05rem; font-weight: 800; letter-spacing: .08em; text-transform: uppercase; }
.sidebar-brand .sub { color: var(--jx-muted); font-size: .82rem; margin-top: .2rem; }
.hero {
    border: 1px solid rgba(56, 189, 248, 0.24);
    background: linear-gradient(135deg, rgba(18, 30, 51, 0.96), rgba(10, 19, 34, 0.92));
    border-radius: 22px;
    padding: 1.35rem 1.5rem;
    box-shadow: 0 18px 60px rgba(0,0,0,.28);
    margin-bottom: 1rem;
}
.hero-top { display: flex; justify-content: space-between; gap: 1rem; align-items: flex-start; }
.hero-title { font-size: 2rem; font-weight: 900; letter-spacing: .01em; line-height: 1.1; }
.hero-sub { color: var(--jx-muted); margin-top: .45rem; font-size: .96rem; }
.status-pill {
    display: inline-flex; align-items: center; justify-content: center;
    border-radius: 999px; padding: .42rem .78rem; font-weight: 800; font-size: .82rem;
    border: 1px solid rgba(148, 163, 184, .24); white-space: nowrap;
}
.status-idle { color: #cbd5e1; background: rgba(148, 163, 184, .12); }
.status-ok { color: #bbf7d0; background: rgba(34,197,94,.15); border-color: rgba(34,197,94,.35); }
.status-bad { color: #fecdd3; background: rgba(251,113,133,.14); border-color: rgba(251,113,133,.38); }
.hero-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: .85rem; margin-top: 1.1rem; }
.hero-card {
    background: rgba(15, 26, 45, .78); border: 1px solid rgba(148, 163, 184, .18);
    border-radius: 16px; padding: .8rem .9rem;
}
.hero-card .label { color: var(--jx-muted); font-size: .76rem; text-transform: uppercase; letter-spacing: .08em; }
.hero-card .value { color: var(--jx-text); margin-top: .22rem; font-weight: 800; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.section-heading {
    font-size: 1.03rem; font-weight: 900; letter-spacing: .08em; text-transform: uppercase;
    color: #dbeafe; margin: 1.15rem 0 .65rem;
}
.action-note {
    border: 1px solid rgba(56, 189, 248, .22);
    background: rgba(14, 116, 144, .16);
    color: #bae6fd;
    border-radius: 14px;
    padding: .72rem .9rem;
    margin: .8rem 0 1.15rem;
}
.last-action-card {
    min-height: 2.7rem; display: flex; align-items: center;
    border: 1px solid rgba(148, 163, 184, .20);
    background: rgba(18, 30, 51, .78);
    border-radius: 12px; padding: .55rem .8rem;
}
.jx-ok { color: var(--jx-accent-2); font-weight: 800; }
.jx-bad { color: var(--jx-danger); font-weight: 800; }
.jx-subtle { color: var(--jx-muted); }
.panel-label { color: #dbeafe; font-size: 1.35rem; font-weight: 900; margin-bottom: .55rem; }
.history-item {
    border: 1px solid rgba(148, 163, 184, .16);
    background: rgba(18, 30, 51, .64);
    border-radius: 14px;
    padding: .7rem .75rem;
    margin-bottom: .55rem;
}
.history-item .meta { color: var(--jx-muted); font-size: .78rem; }
.history-item .name { color: var(--jx-text); font-weight: 800; margin-top: .1rem; }
.history-ok { border-left: 3px solid var(--jx-accent-2); }
.history-bad { border-left: 3px solid var(--jx-danger); }
.stButton > button {
    border-radius: 12px !important;
    border: 1px solid rgba(148, 163, 184, .28) !important;
    background: linear-gradient(180deg, #17243a 0%, #111c30 100%) !important;
    color: #f8fafc !important;
    font-weight: 800 !important;
    min-height: 2.55rem;
    box-shadow: inset 0 1px 0 rgba(255,255,255,.04);
}
.stButton > button:hover {
    border-color: rgba(56, 189, 248, .55) !important;
    background: linear-gradient(180deg, #1d314e 0%, #15243c 100%) !important;
    color: #ffffff !important;
}
div[data-testid="stExpander"] {
    border: 1px solid rgba(148, 163, 184, .20) !important;
    background: rgba(13, 23, 40, .72) !important;
    border-radius: 14px !important;
    overflow: hidden;
}
div[data-testid="stExpander"] summary { font-weight: 850; color: #e2e8f0; }
[data-testid="stMetric"] {
    border: 1px solid rgba(148, 163, 184, .16);
    border-radius: 14px;
    padding: .65rem .8rem;
    background: rgba(15, 26, 45, .62);
}
pre, code, .stCodeBlock {
    border-radius: 14px !important;
}
pre {
    background: var(--jx-code) !important;
    border: 1px solid rgba(148, 163, 184, .16) !important;
}
hr { border-color: rgba(148, 163, 184, .18) !important; margin: 1.4rem 0 !important; }
@media (max-width: 1100px) {
    .hero-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .hero-top { flex-direction: column; }
}
@media (max-width: 700px) {
    .block-container { padding-left: 1rem; padding-right: 1rem; }
    .hero-grid { grid-template-columns: 1fr; }
    .hero-title { font-size: 1.55rem; }
}
.output-frame {
    background: var(--jx-code);
    border: 1px solid rgba(148, 163, 184, .18);
    border-radius: 16px;
    padding: .9rem 1rem;
    color: #e5edf8;
    font-family: Consolas, "SFMono-Regular", Menlo, Monaco, monospace;
    font-size: .88rem;
    line-height: 1.45;
    white-space: pre-wrap;
    word-break: break-word;
}
.output-frame.scroll {
    max-height: 620px;
    overflow: auto;
}
.config-path {
    color: var(--jx-muted);
    font-size: .78rem;
    overflow-wrap: anywhere;
}
</style>
""",
    unsafe_allow_html=True,
)


def load_runtime_config() -> dict:
    if not CONFIG_PATH.exists():
        return {}
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    return {key: data[key] for key in CONFIG_KEYS if key in data}


def save_runtime_config() -> None:
    data = {key: st.session_state.get(key) for key in CONFIG_KEYS}
    CONFIG_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def init_state() -> None:
    defaults = {
        "host": "192.168.1.100",
        "user": "root",
        "password": os.environ.get("JX1_VM_PASSWORD", ""),
        "game_path": "/home/jxser",
        "paysys_path": DEFAULT_PAYSYS_EXE,
        "relayserver_path": DEFAULT_RELAYSERVER_EXE,
        "mysql_host": DEFAULT_MYSQL_HOST,
        "mssql_host": DEFAULT_MSSQL_HOST,
        "mysql_port": DEFAULT_MYSQL_PORT,
        "mssql_port": DEFAULT_MSSQL_PORT,
        "mssql_database": DEFAULT_MSSQL_DATABASE,
        "mssql_user": DEFAULT_MSSQL_USER,
        "mssql_password": DEFAULT_MSSQL_PASSWORD,
        "paysys_account_port": DEFAULT_PAYSYS_ACCOUNT_PORT,
        "relayserver_port": DEFAULT_RELAYSERVER_PORT,
        "minutes": 180,
        "tail_lines": 120,
        "output": "",
        "last_action": "None",
        "last_ok": None,
        "history": [],
        "pending_live_action": "",
    }
    defaults.update(load_runtime_config())
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)
    if st.session_state.get("mssql_password") == "1234560123":
        st.session_state.mssql_password = DEFAULT_MSSQL_PASSWORD


def build_client() -> JX1VMClient:
    return JX1VMClient(
        VMConfig(
            host=st.session_state.host.strip(),
            user=st.session_state.user.strip(),
            password=st.session_state.password,
            game_path=st.session_state.game_path.strip(),
            paysys_path=st.session_state.paysys_path.strip(),
            relayserver_path=st.session_state.relayserver_path.strip(),
            mysql_host=st.session_state.mysql_host.strip(),
            mssql_host=st.session_state.mssql_host.strip(),
            mysql_port=int(st.session_state.mysql_port),
            mssql_port=int(st.session_state.mssql_port),
            mssql_database=st.session_state.mssql_database.strip(),
            mssql_user=st.session_state.mssql_user.strip(),
            mssql_password=st.session_state.mssql_password,
            paysys_account_port=int(st.session_state.paysys_account_port),
            relayserver_port=int(st.session_state.relayserver_port),
        )
    )


def append_history(action: str, ok: bool, output: str) -> None:
    item = {
        "time": time.strftime("%H:%M:%S"),
        "action": action,
        "ok": ok,
        "summary": "\n".join((output or "").splitlines()[:8]),
    }
    st.session_state.history = ([item] + st.session_state.history)[:20]


def run_action(label: str, func: Callable[[JX1VMClient], object]) -> None:
    if not st.session_state.password:
        st.error("Password is empty. Enter VM password in the sidebar.")
        return
    with st.spinner(f"Running: {label}"):
        result = func(build_client())
    text = result.combined_output or "(no output)"
    st.session_state.output = text
    st.session_state.last_action = label
    st.session_state.last_ok = result.ok
    append_history(label, result.ok, text)
    if result.ok:
        st.success(f"{label} completed")
    else:
        st.error(f"{label} failed with exit code {result.returncode}")


def render_output_box(container, text: str) -> None:
    value = text or "No output yet."
    line_count = len(value.splitlines())
    css_class = "output-frame scroll" if line_count > 100 else "output-frame"
    container.markdown(
        f"<div class='{css_class}'>{html.escape(value)}</div>",
        unsafe_allow_html=True,
    )

def run_action_live(label: str, func: Callable[[JX1VMClient, Callable[[str], None]], object], output_box) -> None:
    if not st.session_state.password:
        st.error("Password is empty. Enter VM password in the sidebar.")
        return
    lines: list[str] = []

    def emit(line: str) -> None:
        lines.append(line)
        render_output_box(output_box, "\n".join(lines))

    with st.spinner(f"Running: {label}"):
        result = func(build_client(), emit)
    text = result.combined_output or "(no output)"
    st.session_state.output = text
    st.session_state.last_action = label
    st.session_state.last_ok = result.ok
    append_history(label, result.ok, text)
    render_output_box(output_box, text)
    if result.ok:
        st.success(f"{label} completed")
    else:
        st.error(f"{label} failed with exit code {result.returncode}")


def parse_count(output: str, key: str):
    match = re.search(rf"^{re.escape(key)}=(\d+)", output or "", re.MULTILINE)
    return int(match.group(1)) if match else None


def health_badge(output: str) -> None:
    sim = parse_count(output, "simcity_tab_errors")
    trap = parse_count(output, "trap_nil_errors")
    lua = parse_count(output, "lua_errors")
    if sim is None and trap is None and lua is None:
        return
    cols = st.columns(3)
    cols[0].metric("SimCity tab errors", sim if sim is not None else "?")
    cols[1].metric("Trap nil errors", trap if trap is not None else "?")
    cols[2].metric("Lua errors", lua if lua is not None else "?")


init_state()

status_class = "status-idle"
status_text = "Idle"
if st.session_state.last_ok is True:
    status_class = "status-ok"
    status_text = "Last action OK"
elif st.session_state.last_ok is False:
    status_class = "status-bad"
    status_text = "Last action failed"

st.markdown(
    f"""
<div class="hero">
  <div class="hero-top">
    <div>
      <div class="hero-title">JX1 VM Control</div>
      <div class="hero-sub">Operational console for DB checks, service orchestration, logs, account tools, and SSH maintenance.</div>
    </div>
    <div class="status-pill {status_class}">{status_text}: {st.session_state.last_action}</div>
  </div>
  <div class="hero-grid">
    <div class="hero-card"><div class="label">Host</div><div class="value">{st.session_state.host}</div></div>
    <div class="hero-card"><div class="label">User</div><div class="value">{st.session_state.user}</div></div>
    <div class="hero-card"><div class="label">Game Path</div><div class="value">{st.session_state.game_path}</div></div>
    <div class="hero-card"><div class="label">MSSQL DB</div><div class="value">{st.session_state.mssql_database}</div></div>
  </div>
</div>
""",
    unsafe_allow_html=True,
)

with st.sidebar:
    st.markdown(
        '<div class="sidebar-brand"><div class="title">JX1 Console</div><div class="sub">Runtime configuration</div></div>',
        unsafe_allow_html=True,
    )
    with st.expander("Connection", expanded=True):
        st.text_input("Host", key="host")
        st.text_input("User", key="user")
        st.text_input("Password", type="password", key="password")
        st.text_input("GamePath", key="game_path")
    with st.expander("Windows host EXE", expanded=False):
        st.text_input("PaySys exe", key="paysys_path")
        st.text_input("RelayServer exe", key="relayserver_path")
        st.caption("AutoStart starts these local Windows processes before CentOS services.")
    with st.expander("DB preflight", expanded=False):
        st.text_input("MySQL host", key="mysql_host")
        st.number_input("MySQL port", min_value=1, max_value=65535, step=1, key="mysql_port")
        st.text_input("MSSQL account host", key="mssql_host")
        st.number_input("MSSQL account port", min_value=1, max_value=65535, step=1, key="mssql_port")
        st.text_input("Tên Database", key="mssql_database")
        st.text_input("Tài khoản SQL", key="mssql_user")
        st.text_input("Mật khẩu SQL", type="password", key="mssql_password")
        st.number_input("PaySys account port", min_value=1, max_value=65535, step=1, key="paysys_account_port")
        st.number_input("RelayServer port", min_value=1, max_value=65535, step=1, key="relayserver_port")
        st.caption("PaySys needs MSSQL account/card DB before it can open account port 5002.")
    with st.expander("Log settings", expanded=False):
        st.number_input("Check window minutes", min_value=1, max_value=1440, step=10, key="minutes")
        st.number_input("Tail lines", min_value=20, max_value=2000, step=20, key="tail_lines")
    if st.button("Save Runtime Config", use_container_width=True):
        save_runtime_config()
        st.success("Runtime config saved.")
    st.markdown(f"<div class='config-path'>Config: {CONFIG_PATH}</div>", unsafe_allow_html=True)
    st.markdown("---")
    st.caption("Local logs")
    st.code(str(APP_DIR / "logs"), language="text")

st.markdown('<div class="section-heading">Account Tool</div>', unsafe_allow_html=True)
with st.container():
    st.caption(
        "Tạo tài khoản trực tiếp qua VM/MSSQL, thay thế GJXTool cũ bị lỗi SQL Native Client."
    )
    acc_cols = st.columns([1, 1, 1, 0.9])
    with acc_cols[0]:
        st.text_input("Tên tài khoản", key="account_name", max_chars=12)
    with acc_cols[1]:
        st.text_input("Mật khẩu cấp 1", type="password", key="account_pass1")
    with acc_cols[2]:
        st.text_input("Mật khẩu cấp 2", type="password", key="account_pass2")
    with acc_cols[3]:
        st.write("")
        st.write("")
        if st.button("Tạo tài khoản", use_container_width=True):
            run_action(
                "Create Account",
                lambda c: c.create_account(
                    st.session_state.account_name,
                    st.session_state.account_pass1,
                    st.session_state.account_pass2,
                ),
            )
    st.markdown(
        '<div class="action-note">DB: account_tong | SQL user: sa | SQL password: SAJx123456 | VM: 192.168.1.100 | Container: jx1_mssql</div>',
        unsafe_allow_html=True,
    )

st.markdown('<div class="section-heading">Operations</div>', unsafe_allow_html=True)
op_tabs = st.tabs(["Health / Logs", "Service Control"])

with op_tabs[0]:
    check_cols = st.columns(4)
    with check_cols[0]:
        if st.button("Status", use_container_width=True):
            run_action("Status", lambda c: c.status())
    with check_cols[1]:
        if st.button("Check Logs", use_container_width=True):
            run_action("Check Logs", lambda c: c.check_logs(int(st.session_state.minutes)))
    with check_cols[2]:
        if st.button("Tail Logs", use_container_width=True):
            run_action("Tail Logs", lambda c: c.tail_logs(int(st.session_state.tail_lines)))
    with check_cols[3]:
        if st.button("DB Check", use_container_width=True):
            st.session_state.pending_live_action = "preflight"

with op_tabs[1]:
    svc_cols = st.columns(4)
    with svc_cols[0]:
        if st.button("AutoStart", use_container_width=True):
            st.session_state.pending_live_action = "autostart"
    with svc_cols[1]:
        if st.button("Reload", use_container_width=True):
            st.session_state.pending_live_action = "reload"
    with svc_cols[2]:
        if st.button("AutoOff", use_container_width=True):
            st.session_state.pending_live_action = "autooff"
    with svc_cols[3]:
        if st.button("Stop GameServer", use_container_width=True):
            run_action("Stop jx_linux_y only", lambda c: c.stop_server1())

ok = st.session_state.last_ok
if ok is True:
    st.markdown(f"<div class='last-action-card'><span class='jx-ok'>Last action OK</span><span class='jx-subtle'>&nbsp;{st.session_state.last_action}</span></div>", unsafe_allow_html=True)
elif ok is False:
    st.markdown(f"<div class='last-action-card'><span class='jx-bad'>Last action failed</span><span class='jx-subtle'>&nbsp;{st.session_state.last_action}</span></div>", unsafe_allow_html=True)
else:
    st.markdown("<div class='last-action-card'><span class='jx-subtle'>No action has run yet.</span></div>", unsafe_allow_html=True)

st.markdown(
    '<div class="action-note">AutoStart sequence: DB preflight -> PaySys -> RelayServer -> cleanup -> goddess_y -> bishop_y -> s3relay_y -> jx_linux_y. AutoOff stops services and local EXE, but does not poweroff CentOS.</div>',
    unsafe_allow_html=True,
)

st.markdown('<div class="section-heading">Runtime</div>', unsafe_allow_html=True)
runtime_tabs = st.tabs(["Output", "History", "Local action/error log"])

with runtime_tabs[0]:
    health_badge(st.session_state.output)
    output_box = st.empty()

    live_actions = {
        "preflight": ("DB Check", lambda c, emit: c.preflight(log_callback=emit)),
        "autostart": ("AutoStart-Server", lambda c, emit: c.start_stack(log_callback=emit)),
        "autooff": ("AutoOff-Server", lambda c, emit: c.stop_stack(log_callback=emit)),
        "reload": ("Reload-Server", lambda c, emit: c.reload_stack(log_callback=emit)),
    }
    pending = st.session_state.pending_live_action
    if pending in live_actions:
        st.session_state.pending_live_action = ""
        label, func = live_actions[pending]
        run_action_live(label, func, output_box)
    else:
        render_output_box(output_box, st.session_state.output or "No output yet.")

    st.download_button(
        "Download current output",
        data=st.session_state.output or "",
        file_name="jx1_vm_output.txt",
        mime="text/plain",
        use_container_width=True,
    )

with runtime_tabs[1]:
    if not st.session_state.history:
        st.markdown("<div class='history-item'><div class='meta'>No history yet.</div></div>", unsafe_allow_html=True)
    for item in st.session_state.history[:12]:
        marker = "OK" if item["ok"] else "FAIL"
        cls = "history-ok" if item["ok"] else "history-bad"
        st.markdown(
            f"<div class='history-item {cls}'><div class='meta'>{item['time']} - {marker}</div><div class='name'>{item['action']}</div></div>",
            unsafe_allow_html=True,
        )
        if item["summary"]:
            st.caption(item["summary"][:600])

with runtime_tabs[2]:
    render_output_box(st.empty(), tail_local_log(240) or "No local log yet.")

st.markdown('<div class="section-heading">Admin Tools</div>', unsafe_allow_html=True)
tool_tabs = st.tabs(["Formula detail", "Custom SSH command", "File transfer"])

with tool_tabs[0]:
    st.code(
        "AutoStart-Server:\n"
        "  1. Check MySQL 3306 and MSSQL account/card 1433; optional sqlcmd login to account_tong\n"
        "  2. Start local Sword3PaySys.exe and wait account port 5002\n"
        "  3. Start local S3RelayServer.exe and wait relay port 7777\n"
        "  4. Clean CentOS core/runtime logs under /home/jxser\n"
        "  5. Start /home/jxser/gateway/goddess_y\n"
        "  6. Start /home/jxser/gateway/bishop_y\n"
        "  7. Start /home/jxser/gateway/s3relay/s3relay_y\n"
        "  8. Start /home/jxser/server1/jx_linux_y\n\n"
        "AutoOff-Server:\n"
        "  1. Stop s3relay_y, jx_linux_y, bishop_y, goddess_y\n"
        "  2. Kill local S3RelayServer.exe and Sword3PaySys.exe\n"
        "  3. Skip CentOS poweroff in Streamlit for safety\n\n"
        "Reload-Server:\n"
        "  1. Stop s3relay_y and jx_linux_y\n"
        "  2. Start s3relay_y\n"
        "  3. Start jx_linux_y\n",
        language="text",
    )

with tool_tabs[1]:
    command = st.text_area(
        "Remote command",
        value="date; pgrep -af 'jx_linux_y|bishop_y|goddess_y|s3relay_y'",
        height=110,
    )
    if st.button("Run SSH command", use_container_width=True):
        run_action("Custom SSH", lambda c: c.ssh(command, action="custom_ssh", timeout=240))

with tool_tabs[2]:
    col_a, col_b = st.columns(2)
    with col_a:
        local_path = st.text_input("Local path", value=r"F:\Jx1_2026_LOC\server1")
    with col_b:
        remote_path = st.text_input("Remote path", value="/home/jxser/server1")
    col_u, col_d = st.columns(2)
    with col_u:
        if st.button("Upload local -> VM", use_container_width=True):
            run_action("Upload", lambda c: c.upload(local_path, remote_path))
    with col_d:
        if st.button("Download VM -> local", use_container_width=True):
            run_action("Download", lambda c: c.download(remote_path, local_path))
    st.warning("Use upload/download carefully. Recursive transfers can overwrite files.")
