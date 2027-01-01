"""Print an HTML page to PDF with an installed Chromium-family browser.

The browser runs headless on a fresh temporary profile, resolves no host name
and keeps its sandbox. The PDF is written beside its target under a temporary
name, checked and renamed: a failure leaves the earlier file as it was.
"""

from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

BROWSER_ENV = "CREO_SEO_BROWSER"
TIMEOUT = 60
NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
         "microsoft-edge", "microsoft-edge-stable", "brave-browser", "chrome", "msedge")
_MAC = ("Google Chrome.app/Contents/MacOS/Google Chrome",
        "Chromium.app/Contents/MacOS/Chromium",
        "Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "Brave Browser.app/Contents/MacOS/Brave Browser")
_WINDOWS = ("Google/Chrome/Application/chrome.exe", "Chromium/Application/chrome.exe",
            "Microsoft/Edge/Application/msedge.exe",
            "BraveSoftware/Brave-Browser/Application/brave.exe")
_FLAGS = ("--headless", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
          "--disable-extensions", "--disable-sync", "--disable-background-networking",
          "--disable-component-update", "--host-resolver-rules=MAP * ~NOTFOUND",
          "--no-pdf-header-footer")


def _locations() -> list[Path]:
    """The usual install places that are not on PATH."""
    if sys.platform == "darwin":
        roots = [Path("/Applications"), Path.home() / "Applications"]
        return [root / name for name in _MAC for root in roots]
    if os.name == "nt":
        roots = [os.environ.get(k) for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
        return [Path(root) / name for name in _WINDOWS for root in roots if root]
    return []


def _runnable(path: str | Path) -> bool:
    return os.path.isfile(path) and os.access(path, os.X_OK)


def candidates() -> list[str]:
    """Browsers to try, in order. CREO_SEO_BROWSER, when set, is the only one."""
    named = os.environ.get(BROWSER_ENV)
    if named:
        found = shutil.which(named)
        return [found] if found else []
    found = [shutil.which(name) for name in NAMES]
    found += [str(p) for p in _locations() if _runnable(p)]
    return list(dict.fromkeys(p for p in found if p))


def _kill(process: subprocess.Popen) -> None:
    """The browser and whatever it started."""
    try:
        if hasattr(os, "killpg"):
            os.killpg(process.pid, signal.SIGKILL)
        else:  # pragma: no cover - Windows
            process.kill()
    except (ProcessLookupError, PermissionError):
        pass


def _run(browser: str, page: Path, out: Path) -> str | None:
    """Why this browser did not print, or None."""
    profile = tempfile.mkdtemp(prefix="creo-seo-print-")
    command = [browser, *_FLAGS, f"--user-data-dir={profile}", f"--print-to-pdf={out}",
               page.as_uri()]
    try:
        try:
            process = subprocess.Popen(command, stdin=subprocess.DEVNULL, start_new_session=True,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as exc:
            return f"cannot start ({exc.strerror})"
        try:
            code = process.wait(timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            return f"no answer in {TIMEOUT} seconds"
        finally:
            _kill(process)
            process.wait()
        if code != 0:
            return f"ended with exit code {code}"
        if not is_pdf(out):
            return "wrote no PDF"
        return None
    finally:
        shutil.rmtree(profile, ignore_errors=True)


def is_pdf(path: Path) -> bool:
    try:
        with open(path, "rb") as handle:
            return handle.read(4) == b"%PDF"
    except OSError:
        return False


def to_pdf(html_text: str, out: Path) -> tuple[bool, list[str]]:
    """(printed, why each browser tried did not)."""
    problems: list[str] = []
    found = candidates()
    if not found:
        return False, ["no Chromium-family browser was found"]
    out.parent.mkdir(parents=True, exist_ok=True)
    for browser in found:
        # a folder of its own per attempt, so a late writer cannot reach the next one
        with tempfile.TemporaryDirectory(prefix=".report-", dir=out.parent,
                                         ignore_cleanup_errors=True) as folder:
            page = Path(folder).resolve() / "report.html"
            page.write_text(html_text, encoding="utf-8")
            made = page.with_name("report.pdf")
            why = _run(browser, page, made)
            if why is None:
                os.replace(made, out)
                return True, problems
            problems.append(f"{browser}: {why}")
    return False, problems


def page_count(path: Path) -> int | None:
    """The number of pages, or None when the file does not tell."""
    found = len(re.findall(rb"/Type\s*/Page(?![A-Za-z])", path.read_bytes()))
    return found or None
