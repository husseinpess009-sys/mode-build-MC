#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ============================================================================
#  Copyright (c) 2026 RMAAD. All rights reserved.
#  جميع الحقوق محفوظة © 2026 RMAAD
#
#  Publishing, re-uploading, redistributing or selling this file, in whole
#  or in part, is NOT allowed without prior permission from the owner.
#  يمنع نشر هذا الملف أو إعادة رفعه أو توزيعه أو بيعه، كلياً أو جزئياً،
#  بدون إذن مسبق من المالك.
#
#  Owner / المالك : RMAAD
#  Email / الإيميل: husseinpess009@gmail.com
# ============================================================================
"""
build_mod.py - builds ANY Fabric/Gradle mod project inside Termux with one command.

Usage (from any folder):
    python build_mod.py                    # opens a menu: put your mod zip in Download, pick it from the list
    python build_mod.py my-mod.zip         # or skip the menu: a zip (name in Download, or full path)
    python build_mod.py ~/some/folder      # or a project folder

Each zip is unzipped into ~/mod-builds/<zip name>/ so different mods never mix.
The screen only shows a progress line; all raw output goes to ~/mod_build.log.

If anything fails it prints a short ERROR REPORT and saves it to
    ~/storage/downloads/build_error.txt
Send that file (or paste the report) to Claude.
"""
import glob
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile

HOME = os.path.expanduser("~")
DOWNLOADS = os.path.join(HOME, "storage", "downloads")
BUILDS = os.path.join(HOME, "mod-builds")
WRAP_DIR = os.path.join(HOME, "wrap")
LOG = os.path.join(HOME, "mod_build.log")
REPORT = os.path.join(DOWNLOADS, "build_error.txt")
BUILD_FILES = ("build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts")

COPYRIGHT = (
    "Copyright (c) 2026 RMAAD. All rights reserved.\n"
    "No publishing without the owner's permission.\n"
    "Contact: husseinpess009@gmail.com"
)

log_lines = []


class StepFailed(Exception):
    def __init__(self, step, title, details):
        super().__init__(title)
        self.step = step
        self.title = title
        self.details = details


# ---------------------------------------------------------------- progress display

class Progress:
    """One live line: | [3/7] Unzipping project  00:12  detail"""
    FRAMES = "|/-\\"

    def __init__(self):
        self.total = 1
        self.index = 0
        self.label = ""
        self.detail = ""
        self.started = 0.0
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def reset(self, total):
        self.total = total
        self.index = 0

    def begin(self, label):
        self.index += 1
        self.label = label
        self.detail = ""
        self.started = time.time()
        self._stop.clear()
        self._thread = threading.Thread(target=self._spin, daemon=True)
        self._thread.start()

    def set_detail(self, text):
        with self._lock:
            self.detail = text

    def _prefix(self):
        return f"[{self.index}/{self.total}] {self.label}"

    def _spin(self):
        i = 0
        while not self._stop.is_set():
            elapsed = int(time.time() - self.started)
            clock = f"{elapsed // 60:02d}:{elapsed % 60:02d}"
            with self._lock:
                detail = self.detail
            line = f"{self.FRAMES[i % 4]} {self._prefix()}  {clock}"
            width = shutil.get_terminal_size((60, 20)).columns - 1
            room = width - len(line) - 3
            if detail and room > 8:
                line += "  " + detail[:room]
            sys.stdout.write("\r\033[K" + line[:width])
            sys.stdout.flush()
            i += 1
            time.sleep(0.15)

    def _end(self, mark):
        self._stop.set()
        if self._thread:
            self._thread.join()
        took = int(time.time() - self.started)
        sys.stdout.write(f"\r\033[K{mark} {self._prefix()}  ({took}s)\n")
        sys.stdout.flush()

    def ok(self):
        self._end("[OK]")

    def fail(self):
        self._end("[X] ")


progress = Progress()


def step(label):
    def wrap(fn):
        def inner(*a, **kw):
            progress.begin(label)
            try:
                result = fn(*a, **kw)
            except BaseException:
                progress.fail()
                raise
            progress.ok()
            return result
        return inner
    return wrap


# ---------------------------------------------------------------- running commands

DETAIL_PATTERNS = [
    re.compile(r"^> Task (\S+)"),
    re.compile(r"^(Downloading .*)"),
    re.compile(r"^(Unpacking .*)"),
    re.compile(r"^(Setting up .*)"),
    re.compile(r"^(Get:\d+ .*)"),
]


def run(cmd, label, cwd=None, env=None):
    """Runs a command silently (output goes to the log). Returns output lines."""
    log_lines.append(f"\n>>> [{label}] {' '.join(cmd)}")
    out = []
    try:
        p = subprocess.Popen(
            cmd, cwd=cwd, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, errors="replace",
        )
    except FileNotFoundError:
        raise StepFailed(label, f"Command not found: {cmd[0]}", [])
    for line in p.stdout:
        line = line.rstrip("\n")
        out.append(line)
        log_lines.append(line)
        for pat in DETAIL_PATTERNS:
            m = pat.match(line.strip())
            if m:
                progress.set_detail(m.group(1))
                break
    code = p.wait()
    if code != 0:
        title, details = extract_error(out)
        raise StepFailed(label, title, details)
    return out


def extract_error(lines):
    """Pulls the useful part out of a failed command's output: (title, detail_lines)."""
    details = []
    title = None

    javac = [i for i, l in enumerate(lines) if re.search(r"\.(java|kt):\d+:? .*error|\.java:\d+: error:", l)]
    for i in javac[:8]:
        details.extend(lines[i:i + 5])
    if javac:
        title = lines[javac[0]].strip()

    for i, l in enumerate(lines):
        if l.startswith("* What went wrong"):
            block = []
            for nxt in lines[i + 1:i + 12]:
                if not nxt.strip():
                    break
                block.append(nxt)
            if block:
                if title is None:
                    title = block[0].strip()
                details.extend(block)
            break

    for l in lines:
        if re.search(r"Could not (resolve|find|GET|download)|Caused by:|OutOfMemory|"
                     r"Unsupported class file|requires Java|No space left|Mixin apply failed|"
                     r"Unable to access jarfile|Permission denied", l):
            if l not in details:
                details.append(l)
            if title is None:
                title = l.strip()

    if title is None:
        tail = [l for l in lines if l.strip()][-1:]
        title = tail[0].strip() if tail else "Unknown error (no output)"
    if not details:
        details = [l for l in lines if l.strip()][-25:]
    return title, details[:60]


def write_report(err):
    text = [
        "===== BUILD ERROR REPORT =====",
        f"Step : {err.step}",
        f"Title: {err.title}",
        "",
        "Details:",
        *err.details,
        "",
        "(Full log: ~/mod_build.log)",
    ]
    body = "\n".join(text)
    print("\n" + body, flush=True)
    for path in (REPORT, os.path.join(HOME, "build_error.txt")):
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(body + "\n")
        except OSError:
            pass
    print(f"\nReport saved to: {REPORT}", flush=True)
    print("Send this report (or paste it) to Claude.", flush=True)


def save_log():
    try:
        with open(LOG, "w", encoding="utf-8") as f:
            f.write("\n".join(log_lines) + "\n")
    except OSError:
        pass


# ---------------------------------------------------------------- helpers

def has_build_file(folder):
    return any(os.path.isfile(os.path.join(folder, n)) for n in BUILD_FILES)


def find_project_root(base):
    """Shallowest folder under base (inclusive) that has a Gradle build file."""
    if has_build_file(base):
        return base
    best = None
    for root, dirs, _ in os.walk(base):
        dirs[:] = [d for d in dirs if d not in ("build", ".gradle", ".git", "node_modules")]
        if has_build_file(root):
            if best is None or root.count(os.sep) < best.count(os.sep):
                best = root
    return best


def zip_is_project(path):
    try:
        with zipfile.ZipFile(path) as z:
            return any(os.path.basename(n) in BUILD_FILES for n in z.namelist())
    except (zipfile.BadZipFile, OSError):
        return False


# ---------------------------------------------------------------- steps

@step("Checking tools (java, gradle)")
def step_packages():
    need = []
    if shutil.which("java") is None:
        need.append("openjdk-21")
    if shutil.which("gradle") is None:
        need.append("gradle")
    if need:
        progress.set_detail("installing " + " ".join(need))
        run(["pkg", "install", "-y", *need], "install packages")


@step("Checking storage access")
def step_storage():
    if os.path.isdir(DOWNLOADS):
        return
    progress.set_detail("press Allow on the permission popup")
    subprocess.run(["termux-setup-storage"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        if os.path.isdir(DOWNLOADS):
            return
        time.sleep(1)
    raise StepFailed("storage", "No access to ~/storage/downloads (run termux-setup-storage and allow)", [])


def resolve_arg(arg):
    """Turns what the user typed/passed into ('dir'|'zip', path), or None."""
    arg = os.path.expanduser(arg.strip().strip('"').strip("'"))
    if not arg:
        return None
    if not os.path.exists(arg) and os.path.exists(os.path.join(DOWNLOADS, arg)):
        arg = os.path.join(DOWNLOADS, arg)
    if os.path.isdir(arg):
        root = find_project_root(arg)
        return ("dir", root) if root else None
    if os.path.isfile(arg) and zip_is_project(arg):
        return ("zip", arg)
    return None


def list_projects():
    """Project zips in Download (newest first) + project folders directly under ~."""
    items = []
    for z in sorted(glob.glob(os.path.join(DOWNLOADS, "*.zip")), key=os.path.getmtime, reverse=True):
        if zip_is_project(z):
            when = time.strftime("%d %b %H:%M", time.localtime(os.path.getmtime(z)))
            items.append((("zip", z), f"{os.path.basename(z)}   ({when})"))
    for d in sorted(glob.glob(os.path.join(HOME, "*"))):
        if os.path.isdir(d) and has_build_file(d) and os.path.basename(d) not in ("wrap",):
            items.append((("dir", d), f"{os.path.basename(d)}/   (folder in Termux)"))
    return items


def choose_from_menu():
    """Interactive menu. Returns a source, or None to quit."""
    while True:
        items = list_projects()
        print("\n======== RMAAD Mod Builder ========")
        print("Put your mod .zip in the Download folder,")
        print("then pick it from the list.\n")
        if items:
            for i, (_, label) in enumerate(items, 1):
                print(f"  {i}) {label}")
        else:
            print("  (no mod zip found in Download yet)")
        print("\n  Enter = refresh the list     q = quit")
        print("  (or type a zip name / folder path)")
        try:
            ans = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return None
        if ans.lower() in ("q", "quit", "exit"):
            return None
        if not ans:
            continue
        if ans.isdigit() and 1 <= int(ans) <= len(items):
            return items[int(ans) - 1][0]
        src = resolve_arg(ans)
        if src:
            return src
        print("\nNot found or not a mod project (needs build.gradle). Try again.")


@step("Preparing the project")
def step_prepare(source):
    kind, path = source
    if kind == "dir":
        return path
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", os.path.splitext(os.path.basename(path))[0])
    dest = os.path.join(BUILDS, name)
    os.makedirs(dest, exist_ok=True)
    try:
        with zipfile.ZipFile(path) as z:
            z.extractall(dest)  # overwrite in place so the Gradle cache of this mod is reused
    except zipfile.BadZipFile:
        raise StepFailed("unzip", "Zip file is corrupted, download it again", [])
    root = find_project_root(dest)
    if not root:
        raise StepFailed("unzip", "build.gradle not found in the zip (is it a mod project?)", [])
    progress.set_detail(root.replace(HOME, "~"))
    return root


@step("Preparing gradlew")
def step_wrapper(project):
    gradlew = os.path.join(project, "gradlew")
    if not (os.path.isfile(gradlew) and os.path.isfile(os.path.join(project, "gradle", "wrapper", "gradle-wrapper.jar"))):
        # Generate from an empty folder so the installed Gradle doesn't choke on the project's plugins.
        shutil.rmtree(WRAP_DIR, ignore_errors=True)
        os.makedirs(WRAP_DIR)
        open(os.path.join(WRAP_DIR, "settings.gradle"), "w").close()
        run(["gradle", "wrapper"], "create gradlew", cwd=WRAP_DIR)
        for name in ("gradlew", "gradlew.bat"):
            shutil.copy2(os.path.join(WRAP_DIR, name), project)
        dst = os.path.join(project, "gradle")
        os.makedirs(dst, exist_ok=True)
        shutil.copytree(os.path.join(WRAP_DIR, "gradle"), dst, dirs_exist_ok=True)
    os.chmod(gradlew, 0o755)


@step("Building the mod (takes a while)")
def step_build(project):
    env = dict(os.environ)
    env.setdefault("GRADLE_OPTS", "-Xmx1500m")
    run(["./gradlew", "build", "--no-daemon", "--console=plain"], "build", cwd=project, env=env)


@step("Copying the jar to Download")
def step_copy_jar(project):
    jars = [j for j in glob.glob(os.path.join(project, "build", "libs", "*.jar"))
            if not j.endswith(("-sources.jar", "-dev.jar", "-javadoc.jar", "-shadow.jar"))]
    if not jars:
        raise StepFailed("copy jar", "Build finished but no jar in build/libs", [])
    jars.sort(key=os.path.getmtime, reverse=True)
    dst = os.path.join(DOWNLOADS, os.path.basename(jars[0]))
    shutil.copy2(jars[0], dst)
    progress.set_detail(os.path.basename(dst))
    return dst


def build_one(source):
    """Runs the 4 build steps for one project. Returns the jar path. Raises StepFailed."""
    progress.reset(4)
    project = step_prepare(source)
    step_wrapper(project)
    step_build(project)
    return step_copy_jar(project)


def clear_old_report():
    for path in (REPORT, os.path.join(HOME, "build_error.txt")):
        if os.path.exists(path):
            os.remove(path)


def main():
    print(COPYRIGHT + "\n")
    try:
        progress.reset(2)
        step_packages()
        step_storage()
    except StepFailed as err:
        write_report(err)
        save_log()
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nStopped.")
        sys.exit(130)

    # Called with an argument: build it and exit. Otherwise: show the menu (and loop).
    first = None
    if len(sys.argv) > 1:
        first = resolve_arg(sys.argv[1])
        if first is None:
            print(f"Not found or not a mod project: {sys.argv[1]}")
            sys.exit(1)
    interactive = first is None

    source = first if first else choose_from_menu()
    exit_code = 0
    while source:
        try:
            jar = build_one(source)
            clear_old_report()
            print(f"\nDONE. Jar: {jar}")
        except StepFailed as err:
            write_report(err)
            exit_code = 1
        except KeyboardInterrupt:
            print("\nStopped.")
            exit_code = 130
        save_log()
        if not interactive:
            break
        source = choose_from_menu()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
