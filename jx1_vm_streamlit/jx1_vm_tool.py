from __future__ import annotations

import argparse
import base64
import contextlib
import csv
import dataclasses
import datetime as _dt
import hashlib
import json
import os
import shlex
import re
import socket
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Callable, Iterable, Optional

APP_DIR = Path(__file__).resolve().parent
LOG_DIR = APP_DIR / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_PAYSYS_EXE = r"F:\Jx1_2026_LOC\serversetup\paysyswin\Sword3PaySys.exe"
DEFAULT_RELAYSERVER_EXE = r"F:\Jx1_2026_LOC\serversetup\paysyswin\S3RelayServer.exe"
DEFAULT_MYSQL_HOST = "192.168.1.100"
DEFAULT_MSSQL_HOST = "192.168.1.100"
DEFAULT_MYSQL_PORT = 3306
DEFAULT_MSSQL_PORT = 1433
DEFAULT_MSSQL_DATABASE = "account_tong"
DEFAULT_MSSQL_USER = "sa"
DEFAULT_MSSQL_PASSWORD = "SAJx123456"
DEFAULT_PAYSYS_ACCOUNT_PORT = 5002
DEFAULT_RELAYSERVER_PORT = 7777


@dataclasses.dataclass
class VMConfig:
    host: str = "192.168.1.100"
    user: str = "root"
    password: str = ""
    game_path: str = "/home/jxser"
    paysys_path: str = DEFAULT_PAYSYS_EXE
    relayserver_path: str = DEFAULT_RELAYSERVER_EXE
    mysql_host: str = DEFAULT_MYSQL_HOST
    mssql_host: str = DEFAULT_MSSQL_HOST
    mysql_port: int = DEFAULT_MYSQL_PORT
    mssql_port: int = DEFAULT_MSSQL_PORT
    mssql_database: str = DEFAULT_MSSQL_DATABASE
    mssql_user: str = DEFAULT_MSSQL_USER
    mssql_password: str = DEFAULT_MSSQL_PASSWORD
    paysys_account_port: int = DEFAULT_PAYSYS_ACCOUNT_PORT
    relayserver_port: int = DEFAULT_RELAYSERVER_PORT


@dataclasses.dataclass
class CommandResult:
    action: str
    command: str
    returncode: int
    stdout: str
    stderr: str
    started_at: str
    duration_sec: float

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    @property
    def combined_output(self) -> str:
        parts = []
        if self.stdout:
            parts.append(self.stdout.rstrip())
        if self.stderr:
            parts.append("[stderr]\n" + self.stderr.rstrip())
        return "\n".join(parts).rstrip()


def _log_path() -> Path:
    return LOG_DIR / ("jx1_vm_ui_%s.log" % _dt.datetime.now().strftime("%Y%m%d"))


def write_action_log(result: CommandResult) -> None:
    record = {
        "time": _dt.datetime.now().isoformat(timespec="seconds"),
        "action": result.action,
        "returncode": result.returncode,
        "duration_sec": round(result.duration_sec, 3),
        "command": result.command,
        "stdout_tail": result.stdout[-8000:],
        "stderr_tail": result.stderr[-8000:],
    }
    with _log_path().open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def tail_local_log(lines: int = 120) -> str:
    path = _log_path()
    if not path.exists():
        return ""
    data = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(data[-lines:])


def _now() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def _local_tasklist_rows() -> list[list[str]]:
    if os.name != "nt":
        return []
    proc = subprocess.run(
        ["tasklist", "/FO", "CSV", "/NH"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if proc.returncode != 0:
        return []
    return list(csv.reader(proc.stdout.splitlines()))


def _local_process_matches(needles: list[str]) -> list[str]:
    needles_l = [n.lower() for n in needles]
    matches: list[str] = []
    for row in _local_tasklist_rows():
        if len(row) < 2:
            continue
        name = row[0].strip().strip('"')
        pid = row[1].strip().strip('"')
        lname = name.lower()
        if any(n in lname for n in needles_l):
            matches.append(f"{pid} {name}")
    return matches


def _local_startupinfo_minimized():
    if os.name != "nt":
        return None
    si = subprocess.STARTUPINFO()
    si.dwFlags = subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 6
    return si

def _tcp_check(host: str, port: int, timeout: float = 2.0) -> tuple[bool, str]:
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True, "OK"
    except Exception as exc:
        return False, str(exc)


def _sqlcmd_check(host: str, port: int, database: str, user: str, password: str, timeout: int = 8) -> tuple[Optional[bool], str]:
    sqlcmd = shutil.which("sqlcmd")
    if not sqlcmd:
        return None, "sqlcmd not found; skipped login check"
    server = f"{host},{int(port)}"
    query = "SET NOCOUNT ON; SELECT DB_NAME();"
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    try:
        proc = subprocess.run(
            [sqlcmd, "-S", server, "-U", user, "-P", password, "-d", database, "-Q", query, "-l", str(timeout), "-W"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout + 3,
            creationflags=creationflags,
        )
    except Exception as exc:
        return False, repr(exc)
    output = "\n".join(part for part in [proc.stdout.strip(), proc.stderr.strip()] if part)
    if proc.returncode == 0:
        return True, output or "login OK"
    return False, output or f"sqlcmd exit code {proc.returncode}"

def _tsql_string(value: str) -> str:
    return "N'" + value.replace("'", "''") + "'"

class JX1VMClient:
    def __init__(self, config: VMConfig):
        self.config = config

    def _check_tools(self) -> None:
        missing = [name for name in ("ssh", "scp") if shutil.which(name) is None]
        if missing:
            raise RuntimeError("Missing required OpenSSH tools: " + ", ".join(missing))

    def _ssh_options(self) -> list[str]:
        known_hosts = "NUL" if os.name == "nt" else "/dev/null"
        return [
            "-o", "StrictHostKeyChecking=no",
            "-o", f"UserKnownHostsFile={known_hosts}",
            "-o", "PreferredAuthentications=password",
            "-o", "PubkeyAuthentication=no",
            "-o", "NumberOfPasswordPrompts=1",
            "-o", "LogLevel=ERROR",
        ]

    @contextlib.contextmanager
    def _askpass_env(self):
        self._check_tools()
        env = os.environ.copy()
        temp_dir = Path(tempfile.mkdtemp(prefix="jx1_askpass_"))
        try:
            askpass = temp_dir / ("askpass.cmd" if os.name == "nt" else "askpass.sh")
            if os.name == "nt":
                askpass.write_text(
                    "@echo off\r\n"
                    "powershell -NoProfile -ExecutionPolicy Bypass -Command \"[Console]::Out.Write($env:JX1_ASKPASS_PASSWORD)\"\r\n",
                    encoding="ascii",
                )
            else:
                askpass.write_text("#!/bin/sh\nprintf '%s' \"$JX1_ASKPASS_PASSWORD\"\n", encoding="ascii")
                askpass.chmod(0o700)
            env["SSH_ASKPASS"] = str(askpass)
            env["SSH_ASKPASS_REQUIRE"] = "force"
            env["DISPLAY"] = env.get("DISPLAY", "dummy") or "dummy"
            env["JX1_ASKPASS_PASSWORD"] = self.config.password or ""
            yield env
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def _run(self, action: str, cmd: list[str], timeout: int = 120) -> CommandResult:
        started = _now()
        t0 = time.time()
        command_display = " ".join(shlex.quote(part) for part in cmd)
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        with self._askpass_env() as env:
            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout,
                    env=env,
                    creationflags=creationflags,
                )
                result = CommandResult(action, command_display, proc.returncode, proc.stdout or "", proc.stderr or "", started, time.time() - t0)
            except subprocess.TimeoutExpired as exc:
                stdout = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
                stderr = ((exc.stderr or "") if isinstance(exc.stderr, str) else "") + "\nTIMEOUT"
                result = CommandResult(action, command_display, 124, stdout, stderr, started, time.time() - t0)
            except Exception as exc:
                result = CommandResult(action, command_display, 1, "", repr(exc), started, time.time() - t0)
        write_action_log(result)
        return result

    def ssh(self, remote_command: str, action: str = "ssh", timeout: int = 120) -> CommandResult:
        target = f"{self.config.user}@{self.config.host}"
        cmd = ["ssh", "-T", *self._ssh_options(), target, remote_command]
        return self._run(action, cmd, timeout=timeout)

    def _remote_mssql_container_check(self) -> tuple[Optional[bool], str]:
        query = "SET NOCOUNT ON; SELECT DB_NAME(); SELECT COUNT(*) AS table_count FROM sys.tables;"
        remote_command = (
            "if docker ps --format '{{.Names}}' | grep -qx jx1_mssql; then "
            "docker exec jx1_mssql /opt/mssql-tools18/bin/sqlcmd "
            f"-S localhost -U {shlex.quote(self.config.mssql_user)} "
            f"-P {shlex.quote(self.config.mssql_password)} -C "
            f"-d {shlex.quote(self.config.mssql_database)} "
            f"-Q {shlex.quote(query)} -W; "
            "else echo 'jx1_mssql container not running' >&2; exit 2; fi"
        )
        result = self.ssh(remote_command, action="remote_mssql_check", timeout=60)
        output = "\n".join(part for part in [result.stdout.strip(), result.stderr.strip()] if part)
        if result.returncode == 0:
            return True, output or "remote MSSQL login OK"
        return False, output or f"remote sqlcmd exit code {result.returncode}"

    def _remote_mssql_execute(self, sql: str, action: str = "remote_mssql_execute", timeout: int = 60) -> CommandResult:
        payload = base64.b64encode(sql.encode("utf-8")).decode("ascii")
        remote_command = (
            "if ! docker ps --format '{{.Names}}' | grep -qx jx1_mssql; then "
            "echo 'jx1_mssql container not running' >&2; exit 2; fi; "
            "tmp=$(mktemp /tmp/jx1_sql_XXXXXX.sql) || exit 2; "
            f"printf %s {shlex.quote(payload)} | base64 -d > \"$tmp\" || "
            "{ rc=$?; rm -f \"$tmp\"; exit $rc; }; "
            "docker exec -i jx1_mssql /opt/mssql-tools18/bin/sqlcmd "
            f"-S localhost -U {shlex.quote(self.config.mssql_user)} "
            f"-P {shlex.quote(self.config.mssql_password)} -C "
            f"-d {shlex.quote(self.config.mssql_database)} -b -W < \"$tmp\"; "
            "rc=$?; rm -f \"$tmp\"; exit $rc"
        )
        return self.ssh(remote_command, action=action, timeout=timeout)

    def create_account(self, username: str, pass1: str, pass2: str) -> CommandResult:
        started = _now()
        t0 = time.time()
        username = (username or "").strip()
        pass1 = pass1 or ""
        pass2 = pass2 or ""
        if not username or not pass1 or not pass2:
            result = CommandResult("create_account", "validate", 1, "", "Username, password cap 1, password cap 2 are required", started, time.time() - t0)
            write_action_log(result)
            return result
        if len(username) > 12:
            result = CommandResult("create_account", "validate", 1, "", "Username must be 12 characters or less", started, time.time() - t0)
            write_action_log(result)
            return result
        if not re.match(r"^[A-Za-z0-9_]+$", username):
            result = CommandResult("create_account", "validate", 1, "", "Username may contain only letters, numbers, and underscore", started, time.time() - t0)
            write_action_log(result)
            return result

        sec_password_md5 = hashlib.md5(pass2.encode("utf-8")).hexdigest().upper()
        password_md5 = hashlib.md5(pass1.encode("utf-8")).hexdigest().upper()
        sql = f"""
SET NOCOUNT ON;
SET XACT_ABORT ON;
DECLARE @acc varchar(32) = {_tsql_string(username)};
DECLARE @sec varchar(32) = '{sec_password_md5}';
DECLARE @pwd varchar(32) = '{password_md5}';
IF EXISTS (SELECT 1 FROM Account_Info WHERE cAccName = @acc)
BEGIN
    RAISERROR('Account already exists', 16, 1);
    RETURN;
END;
BEGIN TRAN;
INSERT INTO Account_Info (
    cAccName, cSecPassWord, cPassWord, nExtPoint, nExtPoint1, nExtPoint2,
    nExtPoint3, nExtPoint4, nExtPoint5, nExtPoint6, nExtPoint7,
    iOTPSessionLifeTime, iServiceFlag, bIsBanned, bParentalControl, bIsUseOTP
)
VALUES (
    @acc, @sec, @pwd, 1, 0, 0,
    0, 0, 0, 0, 0,
    0, 0, 0, 0, 0
);
IF NOT EXISTS (SELECT 1 FROM Account_Habitus WHERE cAccName = @acc)
BEGIN
    INSERT INTO Account_Habitus(cAccName, dEndDate, iLeftSecond, iUseSecond)
    VALUES(@acc, DATEADD(YEAR, 1, GETDATE()), 0, 0);
END;
COMMIT;
SELECT 'CREATED' AS status, @acc AS account_name;
"""
        return self._remote_mssql_execute(sql, action="create_account", timeout=60)
    def upload(self, local_path: str, remote_path: str, timeout: int = 600) -> CommandResult:
        target = f"{self.config.user}@{self.config.host}:{remote_path}"
        cmd = ["scp", *self._ssh_options(), "-r", local_path, target]
        return self._run("upload", cmd, timeout=timeout)

    def download(self, remote_path: str, local_path: str, timeout: int = 600) -> CommandResult:
        source = f"{self.config.user}@{self.config.host}:{remote_path}"
        cmd = ["scp", *self._ssh_options(), "-r", source, local_path]
        return self._run("download", cmd, timeout=timeout)

    def status(self) -> CommandResult:
        return self.ssh(remote_status_command(self.config.game_path), action="status", timeout=60)

    def check_logs(self, minutes: int = 180) -> CommandResult:
        return self.ssh(remote_check_logs_command(self.config.game_path, minutes), action="check_logs", timeout=120)

    def tail_logs(self, lines: int = 120) -> CommandResult:
        return self.ssh(remote_tail_logs_command(self.config.game_path, lines), action="tail_logs", timeout=120)

    def stop_server1(self) -> CommandResult:
        return self.ssh(remote_stop_exact_command(["jx_linux_y"]), action="stop_server1", timeout=90)

    def start_server1(self) -> CommandResult:
        return self.start_stack(action="start_server1_stack")

    def restart_server1(self) -> CommandResult:
        return self.start_stack(action="restart_server1_stack")

    def _emit_result(self, lines: list[str], log_callback: Optional[Callable[[str], None]], line: str = "") -> None:
        lines.append(line)
        if log_callback:
            log_callback(line)

    def _start_local_exe(
        self,
        label: str,
        exe_path: str,
        needles: list[str],
        lines: list[str],
        log_callback: Optional[Callable[[str], None]],
        restart_existing: bool = False,
        ready_host: str = "127.0.0.1",
        ready_port: Optional[int] = None,
        ready_wait_seconds: int = 20,
    ) -> bool:
        emit = lambda msg="": self._emit_result(lines, log_callback, msg)
        existing = _local_process_matches(needles)
        if existing and not restart_existing:
            emit(f"{label} already running:")
            emit("\n".join(existing))
            if ready_port is not None:
                return self._wait_tcp_port(label, ready_host, ready_port, ready_wait_seconds, lines, log_callback)
            return True
        if existing and restart_existing:
            emit(f"Stopping existing {label} before start:")
            self._kill_local_processes(needles, lines, log_callback)
        path = Path(exe_path.strip().strip('"')) if exe_path else Path("")
        if not exe_path or not path.exists():
            emit(f"ERROR: {label} exe not found: {exe_path}")
            return False
        emit(f"Starting {label}: {path}")
        try:
            subprocess.Popen(
                [str(path)],
                cwd=str(path.parent),
                startupinfo=_local_startupinfo_minimized(),
                creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0,
            )
        except Exception as exc:
            emit(f"ERROR: failed to start {label}: {exc!r}")
            return False
        for i in range(1, 16):
            time.sleep(1)
            matches = _local_process_matches(needles)
            if matches:
                emit(f"{label} process started:")
                emit("\n".join(matches))
                if ready_port is not None:
                    return self._wait_tcp_port(label, ready_host, ready_port, ready_wait_seconds, lines, log_callback)
                emit(f"{label} ready")
                return True
            if i == 1 or i % 5 == 0:
                emit(f"waiting {label} ... {i}/15s")
        emit(f"ERROR: {label} did not become ready after 15s")
        return False

    def _wait_tcp_port(
        self,
        label: str,
        host: str,
        port: int,
        wait_seconds: int,
        lines: list[str],
        log_callback: Optional[Callable[[str], None]],
    ) -> bool:
        emit = lambda msg="": self._emit_result(lines, log_callback, msg)
        emit(f"Waiting {label} TCP {host}:{port} ...")
        last_error = ""
        for i in range(1, wait_seconds + 1):
            ok, message = _tcp_check(host, port, timeout=1.0)
            if ok:
                emit(f"{label} TCP {host}:{port} ready")
                return True
            last_error = message
            time.sleep(1)
            if i == 1 or i % 5 == 0:
                emit(f"waiting {label} TCP {host}:{port} ... {i}/{wait_seconds}s")
        emit(f"ERROR: {label} TCP {host}:{port} is not ready: {last_error}")
        return False

    def _preflight_db_ports(self, lines: list[str], log_callback: Optional[Callable[[str], None]]) -> bool:
        emit = lambda msg="": self._emit_result(lines, log_callback, msg)
        ok = True
        checks = [
            ("MySQL game DB", self.config.mysql_host, self.config.mysql_port),
            ("MSSQL account/card DB", self.config.mssql_host, self.config.mssql_port),
        ]
        mssql_tcp_ready = False
        for label, host, port in checks:
            emit(f"Checking {label} TCP {host}:{port} ...")
            ready, message = _tcp_check(host, port, timeout=3.0)
            if ready:
                emit(f"OK: {label} TCP {host}:{port}")
                if label.startswith("MSSQL"):
                    mssql_tcp_ready = True
            else:
                ok = False
                emit(f"ERROR: {label} TCP {host}:{port} not reachable: {message}")
        emit(f"MSSQL database: {self.config.mssql_database}")
        emit(f"MSSQL user: {self.config.mssql_user}")
        emit("MSSQL password: ********")
        if mssql_tcp_ready:
            emit("Checking MSSQL login with local sqlcmd if available ...")
            login_ok, message = _sqlcmd_check(
                self.config.mssql_host,
                self.config.mssql_port,
                self.config.mssql_database,
                self.config.mssql_user,
                self.config.mssql_password,
            )
            if login_ok is True:
                emit("OK: MSSQL login/database check")
                if message:
                    for line in message.splitlines()[:8]:
                        emit(line)
            else:
                if login_ok is None:
                    emit(f"SKIP local sqlcmd: {message}")
                else:
                    emit("WARN: local sqlcmd failed; trying MSSQL container check on VM.")
                    for line in message.splitlines()[:8]:
                        emit(line)
                if self.config.mssql_host == self.config.host:
                    remote_ok, remote_message = self._remote_mssql_container_check()
                    if remote_ok is True:
                        emit("OK: MSSQL login/database check via VM container")
                        if remote_message:
                            for line in remote_message.splitlines()[:10]:
                                emit(line)
                    else:
                        ok = False
                        emit(f"ERROR: VM MSSQL container check failed: {remote_message}")
                elif login_ok is False:
                    ok = False
                    emit(f"ERROR: MSSQL login/database check failed: {message}")
        if not ok:
            emit("DB preflight failed. PaySys will not be started because it would show 'Connect DB Error'.")
        return ok

    def preflight(self, log_callback: Optional[Callable[[str], None]] = None) -> CommandResult:
        started = _now()
        t0 = time.time()
        lines: list[str] = []
        emit = lambda msg="": self._emit_result(lines, log_callback, msg)
        emit("DB/account preflight")
        ok = self._preflight_db_ports(lines, log_callback)
        result = CommandResult("preflight", "DB/account preflight", 0 if ok else 1, "\n".join(lines), "" if ok else "DB/account preflight failed", started, time.time() - t0)
        write_action_log(result)
        return result

    def _kill_local_processes(self, needles: list[str], lines: list[str], log_callback: Optional[Callable[[str], None]]) -> None:
        emit = lambda msg="": self._emit_result(lines, log_callback, msg)
        matches = _local_process_matches(needles)
        if not matches:
            emit("No matching local Windows process.")
            return
        for item in matches:
            pid = item.split(" ", 1)[0]
            subprocess.run(
                ["taskkill", "/F", "/PID", pid],
                capture_output=True,
                text=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            emit(f"Killed local PID {pid}")
        time.sleep(2)

    def _run_remote_step(
        self,
        label: str,
        check_command: str,
        start_command: str,
        wait_seconds: int,
        lines: list[str],
        log_callback: Optional[Callable[[str], None]],
    ) -> bool:
        emit = lambda msg="": self._emit_result(lines, log_callback, msg)
        check = self.ssh(check_command, action=f"start_check_{label}", timeout=20)
        if check.ok and check.stdout.strip():
            emit(f"{label} already running:")
            emit(check.stdout.strip())
            return True
        start = self.ssh(start_command, action=f"start_{label}", timeout=120)
        if start.combined_output:
            for line in start.combined_output.splitlines():
                emit(line)
        if not start.ok:
            emit(f"ERROR: {label} start command failed with exit code {start.returncode}")
            if start.stderr:
                emit(start.stderr.rstrip())
            return False
        for i in range(1, wait_seconds + 1):
            time.sleep(1)
            check = self.ssh(check_command, action=f"wait_{label}", timeout=20)
            if check.ok and check.stdout.strip():
                emit(f"{label} ready:")
                emit(check.stdout.strip())
                return True
            if i == 1 or i % 5 == 0:
                emit(f"waiting {label} ... {i}/{wait_seconds}s")
        emit(f"ERROR: {label} did not become ready after {wait_seconds}s")
        tail = self.ssh(remote_tail_start_log_command(self.config.game_path, label), action=f"tail_{label}", timeout=20)
        if tail.combined_output:
            emit(f"Last start log for {label}:")
            for line in tail.combined_output.splitlines():
                emit(line)
        return False

    def start_stack(self, action: str = "start_stack", log_callback: Optional[Callable[[str], None]] = None) -> CommandResult:
        started = _now()
        t0 = time.time()
        lines: list[str] = []
        emit = lambda msg="": self._emit_result(lines, log_callback, msg)
        ok = True
        emit("AutoStart formula: DB preflight -> PaySys -> RelayServer -> cleanup -> goddess_y -> bishop_y -> s3relay_y -> jx_linux_y")
        emit("")
        emit("== DB/account preflight ==")
        ok = self._preflight_db_ports(lines, log_callback)
        if ok:
            emit("")
            emit("== PaySys (Windows host) ==")
            ok = self._start_local_exe(
                "PaySys",
                self.config.paysys_path,
                ["PaySys", "Sword3PaySys"],
                lines,
                log_callback,
                ready_port=self.config.paysys_account_port,
                ready_wait_seconds=45,
            )
        if ok:
            emit("")
            emit("== RelayServer (Windows host) ==")
            ok = self._start_local_exe(
                "RelayServer",
                self.config.relayserver_path,
                ["S3RelayServer"],
                lines,
                log_callback,
                ready_port=self.config.relayserver_port,
                ready_wait_seconds=30,
            )
        if ok:
            emit("")
            emit("== CentOS cleanup ==")
            cleanup = self.ssh(remote_cleanup_command(self.config.game_path), action="centos_cleanup", timeout=180)
            if cleanup.combined_output:
                for line in cleanup.combined_output.splitlines():
                    emit(line)
            ok = cleanup.ok
        for label, rel_dir, exe, wait_seconds in linux_start_steps():
            if not ok:
                break
            emit("")
            emit(f"== {label} (CentOS) ==")
            ok = self._run_remote_step(
                label,
                f"pgrep -x {shlex.quote(label)}",
                remote_direct_binary_start_command(self.config.game_path, label, rel_dir, exe),
                wait_seconds,
                lines,
                log_callback,
            )
        result = CommandResult(action, "AutoStart formula", 0 if ok else 1, "\n".join(lines), "" if ok else "AutoStart failed", started, time.time() - t0)
        write_action_log(result)
        return result

    def stop_stack(self, log_callback: Optional[Callable[[str], None]] = None) -> CommandResult:
        started = _now()
        t0 = time.time()
        lines: list[str] = []
        emit = lambda msg="": self._emit_result(lines, log_callback, msg)
        emit("AutoOff formula: stop s3relay_y -> jx_linux_y -> bishop_y -> goddess_y -> local RelayServer/PaySys")
        for label in ["s3relay_y", "jx_linux_y", "bishop_y", "goddess_y"]:
            emit("")
            emit(f"== Stop {label} ==")
            res = self.ssh(remote_stop_exact_command([label]), action=f"stop_{label}", timeout=90)
            for line in (res.combined_output or "(no output)").splitlines():
                emit(line)
        emit("")
        emit("== Stop RelayServer (Windows host) ==")
        self._kill_local_processes(["S3RelayServer"], lines, log_callback)
        emit("")
        emit("== Stop PaySys (Windows host) ==")
        self._kill_local_processes(["PaySys", "Sword3PaySys"], lines, log_callback)
        emit("Poweroff CentOS is intentionally not executed by Streamlit.")
        result = CommandResult("stop_stack", "AutoOff formula", 0, "\n".join(lines), "", started, time.time() - t0)
        write_action_log(result)
        return result

    def reload_stack(self, log_callback: Optional[Callable[[str], None]] = None) -> CommandResult:
        started = _now()
        t0 = time.time()
        lines: list[str] = []
        emit = lambda msg="": self._emit_result(lines, log_callback, msg)
        ok = True
        emit("Reload formula: stop s3relay_y + jx_linux_y, then start s3relay_y -> jx_linux_y")
        for label in ["s3relay_y", "jx_linux_y"]:
            emit("")
            emit(f"== Stop {label} ==")
            res = self.ssh(remote_stop_exact_command([label]), action=f"reload_stop_{label}", timeout=90)
            for line in (res.combined_output or "(no output)").splitlines():
                emit(line)
        for label, rel_dir, exe, wait_seconds in [("s3relay_y", "gateway/s3relay", "s3relay_y", 60), ("jx_linux_y", "server1", "jx_linux_y", 90)]:
            if not ok:
                break
            emit("")
            emit(f"== Start {label} ==")
            ok = self._run_remote_step(
                label,
                f"pgrep -x {shlex.quote(label)}",
                remote_direct_binary_start_command(self.config.game_path, label, rel_dir, exe),
                wait_seconds,
                lines,
                log_callback,
            )
        result = CommandResult("reload_stack", "Reload formula", 0 if ok else 1, "\n".join(lines), "" if ok else "Reload failed", started, time.time() - t0)
        write_action_log(result)
        return result

    def quanly_reload(self) -> CommandResult:
        return self.ssh("echo 'jx.sh not found on CentOS image. Use Reload Stack instead.'; exit 1", action="quanly_reload", timeout=30)


def linux_start_steps() -> list[tuple[str, str, str, int]]:
    return [
        ("goddess_y", "gateway", "goddess_y", 45),
        ("bishop_y", "gateway", "bishop_y", 60),
        ("s3relay_y", "gateway/s3relay", "s3relay_y", 60),
        ("jx_linux_y", "server1", "jx_linux_y", 90),
    ]


def remote_cleanup_command(game_path: str) -> str:
    gp = shlex.quote(game_path)
    return f"""
set +e
GAMEPATH={gp}
echo 'Cleaning CentOS core files and runtime logs...'
find "$GAMEPATH" -type f -name 'core*' -delete 2>/dev/null || true
rm -rf "$GAMEPATH/server1/Logs"/* \
       "$GAMEPATH/server1/itemexchange_setting/rolevalue_log"/* \
       "$GAMEPATH/server1/rolevalueladder_setting/rolevalue_log"/* \
       "$GAMEPATH/gateway/Logs"/* \
       "$GAMEPATH/gateway/roleback"/* \
       "$GAMEPATH/gateway/Backup"/* \
       "$GAMEPATH/gateway/s3relay/Logs"/* \
       "$GAMEPATH/gateway/s3relay/relay_log"/* \
       "$GAMEPATH/gateway/s3relay/RelayRunData"/* \
       "$GAMEPATH/gateway/s3relay/roleback"/* \
       "$GAMEPATH/gateway/rolevalue_setting/rolevalue_log"/* 2>/dev/null || true
echo 'Cleanup done.'
""".strip()


def remote_direct_binary_start_command(game_path: str, label: str, relative_dir: str, executable: str) -> str:
    gp = shlex.quote(game_path)
    rel = shlex.quote(relative_dir)
    exe = shlex.quote(executable)
    label_q = shlex.quote(label)
    return f"""
set +e
GAMEPATH={gp}
if pgrep -x {label_q} >/dev/null; then
  echo '{label} already running'
  pgrep -x {label_q}
  exit 0
fi
workdir="$GAMEPATH"/{rel}
if [ ! -d "$workdir" ]; then
  echo 'ERROR: workdir not found: '"$workdir" >&2
  exit 1
fi
if [ ! -x "$workdir"/{exe} ]; then
  echo 'ERROR: executable not found or not executable: '"$workdir"'/{executable}' >&2
  exit 1
fi
mkdir -p "$GAMEPATH/start_logs"
log="$GAMEPATH/start_logs/{label}_$(date +%Y%m%d_%H%M%S).out"
echo 'Starting {label} from '"$workdir"
echo 'Log: '"$log"
cd "$workdir" || exit 1
nohup setsid ./{exe} >> "$log" 2>&1 < /dev/null &
sleep 2
if pgrep -x {label_q} >/dev/null; then
  echo '{label} started'
  pgrep -x {label_q}
else
  echo '{label} not ready yet; recent log:'
  tail -n 80 "$log" 2>/dev/null || true
fi
""".strip()


def remote_tail_start_log_command(game_path: str, label: str) -> str:
    gp = shlex.quote(game_path)
    safe_label = shlex.quote(label)
    return f"""
set +e
GAMEPATH={gp}
latest=$(ls -t "$GAMEPATH/start_logs"/{safe_label}_*.out 2>/dev/null | head -n 1)
if [ -n "$latest" ]; then
  echo "$latest"
  tail -n 120 "$latest"
else
  echo 'No start log found for {label}'
fi
""".strip()


def remote_stop_exact_command(process_names: list[str]) -> str:
    names = " ".join(shlex.quote(name) for name in process_names)
    return f"""
set +e
for name in {names}; do
  pids=$(pgrep -x "$name" || true)
  if [ -z "$pids" ]; then
    echo "$name is not running"
    continue
  fi
  echo "Stopping $name: $pids"
  kill -TERM $pids 2>/dev/null || true
  for i in $(seq 1 20); do
    if ! pgrep -x "$name" >/dev/null; then break; fi
    sleep 1
  done
  if pgrep -x "$name" >/dev/null; then
    echo "$name still running; sending KILL"
    kill -KILL $(pgrep -x "$name") 2>/dev/null || true
  fi
  if pgrep -x "$name" >/dev/null; then
    echo "ERROR: failed to stop $name" >&2
  else
    echo "$name stopped"
  fi
done
""".strip()


def remote_status_command(game_path: str) -> str:
    gp = shlex.quote(game_path)
    return f"""
set +e
GAMEPATH={gp}
echo '== TIME =='
date '+%F %T %Z'
echo '== CENTOS PROCESSES =='
for name in goddess_y bishop_y s3relay_y jx_linux_y; do
  printf '%s=' "$name"
  pgrep -x "$name" | tr '\n' ' '
  echo
done
echo '== PROCESS LINES =='
ps -eo pid,ppid,stat,comm,args | grep -E 'goddess_y|bishop_y|s3relay_y|jx_linux_y' | grep -v grep || true
echo '== WINDOWS PAY/RELAY NOTE =='
echo 'Use local process check in Streamlit output for PaySys/RelayServer.'
echo '== RUNTIME CHECK =='
echo "simcity_names=$(test -s "$GAMEPATH/server1/settings/global/vinh/simcity/names.txt" && echo OK || echo MISSING)"
echo "simcity_chat=$(test -s "$GAMEPATH/server1/settings/global/vinh/simcity/chat.txt" && echo OK || echo MISSING)"
echo "simcity_thanhthi=$(test -s "$GAMEPATH/server1/settings/global/vinh/simcity/maps/thanhthi.txt" && echo OK || echo MISSING)"
common_lua="$GAMEPATH/server1/script/global/vinh/simcity/libs/common.lua"
if [ -f "$common_lua" ]; then
  echo "simcity_common_fallback=$(grep -c 'function SimCityOpenFileAnyPath' "$common_lua" 2>/dev/null || true)"
else
  echo 'simcity_common_fallback=MISSING'
fi
echo "trap_helper=$(test -s "$GAMEPATH/server1/script/global/trap_antibounce.lua" && echo OK || echo MISSING)"
echo "trap_native_direct_in_trap_dirs=$(find "$GAMEPATH/server1/script" -path '*/trap/*' -type f -name '*.lua' -print0 2>/dev/null | xargs -0 -r grep -InE '(^|[^A-Za-z0-9_])(SetPos|SetFightState|NewWorld)[[:space:]]*\\(' 2>/dev/null | wc -l)"
echo "trap_wrapped_refs_in_trap_dirs=$(find "$GAMEPATH/server1/script" -path '*/trap/*' -type f -name '*.lua' -print0 2>/dev/null | xargs -0 -r grep -InE 'Trap_(SetPos|SetFightState|NewWorld)[[:space:]]*\\(' 2>/dev/null | wc -l)"
echo '== DISK =='
df -h "$GAMEPATH" | tail -n 1
""".strip()


def remote_check_logs_command(game_path: str, minutes: int) -> str:
    gp = shlex.quote(game_path)
    minutes = max(1, int(minutes))
    return f"""
set +e
GAMEPATH={gp}
LOGDIR="$GAMEPATH/server1/Logs"
echo '== LATEST LOG FILES =='
find "$LOGDIR" -type f -printf '%TY-%Tm-%Td %TH:%TM %s %p\n' 2>/dev/null | sort -r | head -n 25
echo '== BAD PATTERN COUNTS =='
echo -n 'simcity_tab_errors='; find "$LOGDIR" -type f -mmin -{minutes} -size +0 -print0 2>/dev/null | xargs -0 -r grep -h 'Load SimCity tab error' 2>/dev/null | wc -l
echo -n 'trap_nil_errors='; find "$LOGDIR" -type f -mmin -{minutes} -size +0 -print0 2>/dev/null | xargs -0 -r grep -hE 'Trap_Set(Pos|FightState)|Trap_NewWorld' 2>/dev/null | wc -l
echo -n 'lua_errors='; find "$LOGDIR" -type f -mmin -{minutes} -size +0 -print0 2>/dev/null | xargs -0 -r grep -hi 'error:' 2>/dev/null | wc -l
echo '== RECENT ERRORS =='
find "$LOGDIR" -type f -mmin -{minutes} -size +0 -print0 2>/dev/null | xargs -0 -r grep -HnEi 'error:|Load SimCity tab error|attempt to call|<name> expected|expected;|Trap_Set|Trap_NewWorld' 2>/dev/null | tail -n 160
""".strip()


def remote_tail_logs_command(game_path: str, lines: int) -> str:
    gp = shlex.quote(game_path)
    lines = max(20, int(lines))
    return f"""
set +e
GAMEPATH={gp}
LOGDIR="$GAMEPATH/server1/Logs"
echo '== luaerror =='
tail -n {lines} "$LOGDIR/script/luaerror_$(date +%Y_%m_%d).txt" 2>/dev/null || true
echo '== KSG_ScriptLog =='
tail -n {lines} "$LOGDIR/KSG_ScriptLog_$(date +%Y%m%d).txt" 2>/dev/null || true
echo '== KSG_ScriptOutputLog filtered tail =='
tail -n 3000 "$LOGDIR/KSG_ScriptOutputLog_$(date +%Y%m%d).txt" 2>/dev/null | grep -Ei 'error:|Load SimCity tab error|attempt to call|Trap_Set|Trap_NewWorld' | tail -n {lines} || true
echo '== latest start logs =='
for f in $(ls -t "$GAMEPATH/start_logs"/*.out 2>/dev/null | head -n 4); do echo "--- $f"; tail -n 80 "$f"; done
""".strip()


def make_client_from_args(args: argparse.Namespace) -> JX1VMClient:
    password = args.password or os.environ.get("JX1_VM_PASSWORD", "")
    return JX1VMClient(
        VMConfig(
            host=args.host,
            user=args.user,
            password=password,
            game_path=args.game_path,
            paysys_path=args.paysys_path,
            relayserver_path=args.relayserver_path,
            mysql_host=args.mysql_host,
            mssql_host=args.mssql_host,
            mysql_port=args.mysql_port,
            mssql_port=args.mssql_port,
            mssql_database=args.mssql_database,
            mssql_user=args.mssql_user,
            mssql_password=args.mssql_password,
            paysys_account_port=args.paysys_account_port,
            relayserver_port=args.relayserver_port,
        )
    )


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="JX1 VM SSH helper")
    parser.add_argument("action", choices=["status", "check", "tail", "preflight", "restart", "stop", "start", "stop-stack", "reload-stack", "ql-reload", "ssh", "upload", "download", "create-account"])
    parser.add_argument("--host", default="192.168.1.100")
    parser.add_argument("--user", default="root")
    parser.add_argument("--password", default=os.environ.get("JX1_VM_PASSWORD", ""))
    parser.add_argument("--game-path", default="/home/jxser")
    parser.add_argument("--paysys-path", default=DEFAULT_PAYSYS_EXE)
    parser.add_argument("--relayserver-path", default=DEFAULT_RELAYSERVER_EXE)
    parser.add_argument("--mysql-host", default=DEFAULT_MYSQL_HOST)
    parser.add_argument("--mssql-host", default=DEFAULT_MSSQL_HOST)
    parser.add_argument("--mysql-port", type=int, default=DEFAULT_MYSQL_PORT)
    parser.add_argument("--mssql-port", type=int, default=DEFAULT_MSSQL_PORT)
    parser.add_argument("--mssql-database", default=DEFAULT_MSSQL_DATABASE)
    parser.add_argument("--mssql-user", default=DEFAULT_MSSQL_USER)
    parser.add_argument("--mssql-password", default=DEFAULT_MSSQL_PASSWORD)
    parser.add_argument("--paysys-account-port", type=int, default=DEFAULT_PAYSYS_ACCOUNT_PORT)
    parser.add_argument("--relayserver-port", type=int, default=DEFAULT_RELAYSERVER_PORT)
    parser.add_argument("--minutes", type=int, default=180)
    parser.add_argument("--lines", type=int, default=120)
    parser.add_argument("--command", default="")
    parser.add_argument("--local", default="")
    parser.add_argument("--remote", default="")
    parser.add_argument("--account", default="")
    parser.add_argument("--pass1", default="")
    parser.add_argument("--pass2", default="")
    args = parser.parse_args(argv)

    client = make_client_from_args(args)
    if args.action == "status":
        result = client.status()
    elif args.action == "check":
        result = client.check_logs(args.minutes)
    elif args.action == "tail":
        result = client.tail_logs(args.lines)
    elif args.action == "preflight":
        result = client.preflight()
    elif args.action in ("restart", "start"):
        result = client.start_stack()
    elif args.action == "stop":
        result = client.stop_server1()
    elif args.action == "stop-stack":
        result = client.stop_stack()
    elif args.action == "reload-stack":
        result = client.reload_stack()
    elif args.action == "ql-reload":
        result = client.quanly_reload()
    elif args.action == "ssh":
        result = client.ssh(args.command, action="custom_ssh")
    elif args.action == "upload":
        result = client.upload(args.local, args.remote)
    elif args.action == "download":
        result = client.download(args.remote, args.local)
    elif args.action == "create-account":
        result = client.create_account(args.account, args.pass1, args.pass2)
    else:
        raise AssertionError(args.action)

    print(result.combined_output)
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())












