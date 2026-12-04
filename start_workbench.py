"""Interactive Windows launcher. CLI and model configuration remain in workbench.py."""
import ctypes
import http.client
from importlib.util import find_spec
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import webbrowser


def alert(message):
    print(message, flush=True)
    if os.name == "nt":
        ctypes.windll.user32.MessageBoxW(None, message, "APT-Bench", 0x30)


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
    if not match or not isinstance(token, str) or not token or int(match[1]) > 65535:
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


def valid_model(path):
    """Check the files needed by the local E5 loader without loading the model."""
    if not path.is_dir() or not all((path / n).is_file() for n in ("tokenizer.json", "config.json")):
        return False
    for name in ("model.safetensors", "pytorch_model.bin"):
        if (path / name).is_file():
            return True
        index = path / (name + ".index.json")
        if index.is_file():
            try:
                shards = set(json.loads(index.read_text(encoding="utf-8"))["weight_map"].values())
                if shards and all(isinstance(s, str) and s and (path / s).is_file() for s in shards):
                    return True
            except (OSError, ValueError, KeyError, AttributeError, TypeError):
                continue
    return False


def configured_model(previous=None):
    project_model = Path(__file__).resolve().parent / "models" / "multilingual-e5-small"
    for candidate in (os.environ.get("APT_E5_MODEL_PATH"), project_model, previous):
        if isinstance(candidate, (str, Path)) and candidate and valid_model(Path(candidate)):
            return Path(candidate).resolve()
    return None


def choose_model(previous):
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
        if valid_model(path):
            return path
        alert("请选择同时包含 tokenizer.json、config.json 和模型权重的 multilingual-e5-small 文件夹。\n"
              "Select the model folder containing tokenizer.json, config.json and the model weights.")


def launch():
    prefs = Path(os.environ["LOCALAPPDATA"]) / "APT-Bench" / "launcher" / "settings.json"
    settings = load_settings(prefs)
    url = running_url(settings)
    if url:
        webbrowser.open(url)
        return 0
    if sys.version_info < (3, 10):
        alert("请选择 Python 3.10 或更高版本的环境。\nChoose a Python 3.10+ environment.")
        return 78
    modules = {"numpy":"numpy", "torch":"torch", "tokenizers":"tokenizers", "transformers":"transformers",
               "sentence_transformers":"sentence-transformers", "markdown_it":"markdown-it-py"}
    missing = [package for name, package in modules.items() if find_spec(name) is None]
    if missing:
        alert("这个环境缺少以下依赖，请重新选择已准备好的 Python 环境。\n"
              "Choose a Python environment with the following dependencies:\n" + ", ".join(missing))
        return 78
    try:
        from workbench import ThreadingHTTPServer, Workbench, make_handler, workspace_lock
        from workbench_service import save
    except ImportError as exc:
        alert("无法加载所选 Python 环境，请重新选择。\nChoose another environment.\n" + str(exc))
        return 78
    model = choose_model(settings.get("model"))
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
                    print("APT-Bench  " + url, flush=True)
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
            alert("已有工作台正在使用此资料库。请回到先前的网页，或在原窗口结束服务后再打开。\n"
                  "Another workbench has this library open. Use its existing window or stop it before starting here.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(launch())
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        alert("工作台启动失败，请查看原因。\nThe workbench could not start.\n" + str(exc))
        sys.exit(1)
