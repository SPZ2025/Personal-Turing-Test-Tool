"""Windows launcher and offline startup checks. The server CLI lives in workbench.py."""
import argparse
import ctypes
import errno
import http.client
from importlib.util import find_spec
import json
import os
from pathlib import Path, PureWindowsPath
import re
import secrets
import socket
import subprocess
import sys
import webbrowser


PACKAGES = {"numpy": "numpy", "torch": "torch", "tokenizers": "tokenizers",
            "transformers": "transformers", "sentence_transformers": "sentence-transformers",
            "markdown_it": "markdown-it-py"}
PROJECT_MODEL = Path(__file__).resolve().parent / "models" / "multilingual-e5-small"


def copy_report(report):
    """Only the generated readiness summary goes to stdin. Never pass a path or command."""
    if os.name == "nt":
        try:
            subprocess.run(
                ["powershell.exe", "-NoProfile", "-STA", "-NonInteractive", "-Command",
                 "$ErrorActionPreference='Stop'; [Console]::InputEncoding=[Text.Encoding]::UTF8; "
                 "Set-Clipboard -Value ([Console]::In.ReadToEnd())"],
                input=report.encode("utf-8"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=8, check=True)
            return True
        except (OSError, subprocess.SubprocessError):
            pass
    print("请从终端手动复制诊断摘要。\nCopy the summary from the terminal.", flush=True)
    return False


def alert(message, report=None):
    print(report or message, flush=True)
    if os.name == "nt":
        if report:
            question = ("\n\n复制本机诊断摘要？不含个人路径、原文或密钥。"
                        "\nCopy the diagnostic summary without paths, text or keys?")
            if ctypes.windll.user32.MessageBoxW(None, message + question, "Personal Turing Test", 0x34) == 6:
                if not copy_report(report):
                    alert("未能复制。请在终端中选取诊断摘要。\nCopy failed. Select the summary in the terminal.")
        else:
            ctypes.windll.user32.MessageBoxW(None, message, "Personal Turing Test", 0x30)


def load_settings(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def running_url(settings):
    """Check that the previous port still belongs to this exact launcher session."""
    match = re.fullmatch(r"http://127\.0\.0\.1:(\d{1,5})/", str(settings.get("url", "")))
    token = settings.get("session")
    if not match or not isinstance(token, str) or not token or not 1 <= int(match[1]) <= 65535:
        return None
    connection = http.client.HTTPConnection("127.0.0.1", int(match[1]), timeout=1.5)
    try:
        connection.request("GET", "/api/v1/health")
        res = connection.getresponse()
        if res.status == 200 and res.getheader("X-APT-Desktop-Session") == token:
            return match[0]
    except (OSError, http.client.HTTPException):
        pass
    finally:
        connection.close()
    return None


def missing_model_files(path):
    """Check only local file presence and shard indexes, without loading E5."""
    def present(name):
        try:
            file = path / name
            return file.is_file() and file.stat().st_size > 0
        except (OSError, ValueError):
            return False

    def local_shard(name):
        if not isinstance(name, str) or not name:
            return False
        # Do not follow absolute, network or parent paths supplied by an index.
        part = PureWindowsPath(name)
        return not part.anchor and ".." not in part.parts and present(name)

    missing = [name for name in ("tokenizer.json", "config.json") if not present(name)]
    for name in ("model.safetensors", "pytorch_model.bin"):
        if present(name):
            return missing
        index = path / (name + ".index.json")
        if present(index.name):
            try:
                shards = set(json.loads(index.read_text(encoding="utf-8"))["weight_map"].values())
                if shards and all(local_shard(s) for s in shards):
                    return missing
            except (OSError, ValueError, KeyError, AttributeError, TypeError):
                continue
    return missing + ["model.safetensors / pytorch_model.bin"]


def valid_model(path):
    return path.is_dir() and not missing_model_files(path)


def model_folders(previous):
    for candidate in (os.environ.get("APT_E5_MODEL_PATH"), PROJECT_MODEL, previous):
        if isinstance(candidate, (str, Path)) and candidate:
            yield Path(candidate)


def configured_model(previous=None):
    for candidate in model_folders(previous):
        if valid_model(candidate):
            return candidate.resolve()
    return None


def environment_issue():
    if sys.version_info < (3, 10):
        return "请选择 Python 3.10 或更高版本。\nChoose Python 3.10 or newer."
    missing = []
    for name, package in PACKAGES.items():
        try:
            if find_spec(name) is not None:
                continue
        except (ImportError, ValueError, OSError):
            pass
        missing.append(package)
    if missing:
        return ("缺少依赖，请按 README 安装后重新选择 Python。\n"
                "Install the missing packages following the README, then select Python again.\n"
                + ", ".join(missing))
    try:
        from tokenizers import Tokenizer
        if callable(getattr(Tokenizer, "encode", None)):
            return None
    except (ImportError, OSError, ValueError):
        pass
    return ("分词器无法使用，请按 requirements-core.txt 重新安装 tokenizers。\n"
            "Reinstall the tokenizers version listed in requirements-core.txt.")


def model_issue(path):
    missing = missing_model_files(path)
    if missing:
        return ("文件缺失、为空或分片不完整。请按 README 下载完整的 multilingual-e5-small，"
                "选择包含以下文件的目录。\n"
                "Files are missing, empty or incomplete. Follow the README to download the model "
                "and select the folder containing these files or all weight shards.\n"
                + ", ".join(missing))
    return None


def port_status(settings, port):
    if port is None and running_url(settings):
        return True, "已有工作台可直接打开 / Existing workbench session available"
    try:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", port or 0))
    except OSError as exc:
        if exc.errno == errno.EADDRINUSE or getattr(exc, "winerror", None) == 10048:
            return False, ("端口已占用。用 workbench.py --port 0 自动选择空闲端口。\n"
                           "Port in use. Run workbench.py --port 0 to select a free port.")
        return False, ("无法使用本地端口。请检查 127.0.0.1 的监听权限。\n"
                       "Cannot bind a local port. Check permission to listen on 127.0.0.1.")
    return True, "本地端口可用 / Local port available" + (f" ({port})" if port else "")


def diagnostics(settings, model=None, port=None):
    """Build the shareable report from fixed labels, never raw settings, paths or exceptions."""
    if model is None:
        previous = settings.get("model")
        model = configured_model(previous) or next(
            (path for path in model_folders(previous) if path.is_dir()), PROJECT_MODEL)
    env_error = environment_issue()
    model_error = model_issue(model)
    available, port_message = port_status(settings, port)
    rows = [
        (not env_error, "Python {}.{} 与依赖 / Python and packages".format(*sys.version_info), env_error),
        (not model_error, "E5 模型文件 / Model files", model_error),
        (available, "端口与会话 / Port and session", port_message),
    ]
    lines = ["Personal Turing Test · 启动检查 / Startup checks"]
    for ok, title, detail in rows:
        lines.append(("[OK] " if ok else "[!] ") + title + ("\n" + detail if detail else ""))
    return all(row[0] for row in rows), "\n\n".join(lines)


def failure(message, settings, model=None):
    _, report = diagnostics(settings, model)
    alert(message, report if message in report else message + "\n\n" + report)


def choose_model(settings):
    previous = settings.get("model")
    model = configured_model(previous)
    if model is not None:
        return model
    # Windows Forms works even in Python environments without Tcl/Tk.
    dialog = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); "
        "$d=New-Object Windows.Forms.FolderBrowserDialog; $d.ShowNewFolderButton=$false; "
        "$d.Description='选择本地 multilingual-e5-small 模型目录 / Select local E5 model folder'; "
        "if($d.ShowDialog() -eq 'OK'){[Console]::Write($d.SelectedPath)}; $d.Dispose()"
    )
    while True:
        raw = subprocess.check_output(["powershell.exe", "-NoProfile", "-STA", "-Command", dialog])
        if not raw:
            return None
        path = Path(raw.decode("utf-8"))
        issue = model_issue(path)
        if not issue:
            return path
        failure(issue, settings, path)


def launch(prefs, settings):
    url = running_url(settings)
    if url:
        webbrowser.open(url)
        return 0
    issue = environment_issue()
    if issue:
        failure(issue, settings)
        return 78
    try:
        from workbench import ThreadingHTTPServer, Workbench, make_handler, workspace_lock
        from workbench_service import save
    except (ImportError, OSError):
        failure("无法加载依赖。请按 README 重新安装依赖后选择 Python。\n"
                "Dependencies could not load. Reinstall them as described in the README, then select Python.", settings)
        return 78
    model = choose_model(settings)
    if model is None:
        return 0
    data = Path.home() / ".apt-bench" / "workbench"
    token = secrets.token_hex(16)
    try:
        with workspace_lock(data):
            app = Workbench(data, model)
            try:
                class DesktopHandler(make_handler(app)):
                    def end_headers(self):
                        self.send_header("X-APT-Desktop-Session", token)
                        super().end_headers()

                    def log_request(self, code="-", size="-"):
                        if isinstance(code, int) and code >= 400:
                            super().log_request(code, size)

                with ThreadingHTTPServer(("127.0.0.1", 0), DesktopHandler) as server:
                    url = "http://127.0.0.1:{}/".format(server.server_port)
                    save(prefs, dict(python=sys.executable, model=str(model), url=url, session=token))
                    print("Personal Turing Test  " + url, flush=True)
                    print("使用期间请保留本窗口。结束使用时按 Ctrl+C。\n"
                          "Keep this window open while using the workbench. Press Ctrl+C to stop.", flush=True)
                    webbrowser.open(url)
                    server.serve_forever()
            finally:
                app.close()
    except RuntimeError as exc:
        if "already owns this data directory" not in str(exc):
            raise
        existing = running_url(load_settings(prefs))
        if existing:
            webbrowser.open(existing)
        else:
            failure("已有工作台正在使用此资料库。请回到先前的网页，或在原窗口结束服务后再打开。\n"
                    "Another workbench has this library open. Use its existing window or stop it before starting here.",
                    settings, model)
            return 1
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="启动工作台 / Start the Windows workbench", allow_abbrev=False)
    parser.add_argument("--check", action="store_true", help="仅检查启动条件 / Check readiness without starting")
    parser.add_argument("--model-path", type=Path, help="检查指定模型目录 / Check an E5 model directory")
    parser.add_argument("--port", type=int, help="检查指定端口，0 为自动选择 / Check a port, 0 for automatic")
    parser.add_argument("--copy", action="store_true", help="复制检查结果 / Copy the report on Windows")
    args = parser.parse_args(argv)
    if args.port is not None and not 0 <= args.port <= 65535:
        parser.error("端口范围 / Valid port range 0–65535")
    if not args.check and (args.copy or args.port is not None or args.model_path is not None):
        parser.error("请与 --check 一起使用 / These options require --check")
    prefs = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "APT-Bench" / "launcher" / "settings.json"
    settings = load_settings(prefs)
    if args.check:
        ok, report = diagnostics(settings, args.model_path, args.port)
        print(report, flush=True)
        if args.copy:
            copy_report(report)
        return 0 if ok else 1
    try:
        return launch(prefs, settings)
    except KeyboardInterrupt:
        return 0
    except PermissionError:
        failure("无法访问本地资源。请检查模型、用户目录与本地端口的权限。\n"
                "Access denied. Check permissions for the model, home folder and local port.", settings)
    except Exception:
        failure("工作台启动失败。请参照 README 核对安装，重试后仍失败可附上诊断摘要反馈。\n"
                "Check the README setup steps and retry. Include the diagnostic summary if the problem persists.",
                settings)
    return 1


if __name__ == "__main__":
    sys.exit(main())
