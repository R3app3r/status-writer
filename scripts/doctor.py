"""Check that the status system can run here, and print the fix for anything that can't.

Usage:  python scripts/doctor.py [--root STATUS_ROOT] [--offline]
Root: --root, else the STATUS_ROOT environment variable, else the folder above scripts/.
Checks: Python version and (on Windows) app-package sandbox, PyYAML, status root and its folders,
tasks.json, git, and (when STATUS_GDRIVE_DEST is set) rclone, its remote and whether it answers.
--offline skips the network request. Exit codes: 0 ok or warnings only, 1 something will fail.
"""
import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile

RESULTS = []  # (level, check, detail, fix)


def report(level, check, detail, fix=""):
    RESULTS.append((level, check, detail, fix))


def packaged():
    """True when Windows runs this Python inside an app package (the 'python' app alias of the
    Python install manager). Programs started from it then see a private copy of AppData."""
    if os.name != "nt":
        return False
    import ctypes
    length = ctypes.c_uint32(0)
    try:
        rc = ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(length), None)
    except (AttributeError, OSError):
        return False
    return rc != 15700  # APPMODEL_ERROR_NO_PACKAGE


def run(cmd, timeout):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None


def check_python():
    v = sys.version_info
    if v < (3, 10):
        report("FAIL", "python", f"{v.major}.{v.minor} is too old", "install Python 3.10 or newer")
    else:
        report("OK", "python", f"{v.major}.{v.minor}.{v.micro} at {sys.executable}")
    if packaged():
        report("FAIL", "python sandbox", "this Python runs inside an app package, so rclone cannot see "
               r"%APPDATA%\rclone and the Drive push fails",
               "Windows 10: Settings > Apps > Apps & features > App execution aliases, turn off the "
               "Python install manager entries for python.exe and python3.exe; or run the scripts with py")


def check_yaml():
    if importlib.util.find_spec("yaml") is None:
        report("FAIL", "pyyaml", "not installed", f'"{sys.executable}" -m pip install pyyaml')
        return False
    report("OK", "pyyaml", "installed")
    return True


def check_root(agg):
    before = os.environ.get("STATUS_ROOT")
    root, projects_dir, summary_file = agg.paths()
    if before and os.path.normcase(os.path.abspath(before)) != os.path.normcase(str(root)):
        report("WARN", "STATUS_ROOT", f"environment says {before}, which does not exist; using {root}",
               "remove the stale STATUS_ROOT variable (or restart the app that set it)")
    if not projects_dir.is_dir():
        report("FAIL", "projects", f"{projects_dir} not found", "create it, pass --root, or fix STATUS_PROJECTS_DIR in .env")
        return root
    names = [p.name for p in projects_dir.iterdir() if p.is_dir() and not p.name.startswith(("_", "."))]
    report("OK", "projects", f"{len(names)} in {projects_dir}")
    try:
        with tempfile.NamedTemporaryFile(dir=summary_file.parent, prefix=".doctor-"):
            pass
        report("OK", "writable", str(summary_file.parent))
    except OSError as e:
        report("FAIL", "writable", f"cannot write in {summary_file.parent}: {e}", "check folder permissions")
    if not (root / "schema.md").is_file():
        report("WARN", "schema.md", f"missing in {root}", "status writers read the format from it")
    return root


def check_registry(agg, root):
    import calendar_sync
    path = root / agg.TASK_REGISTRY
    try:
        reg = calendar_sync.load(path)
        report("OK", "tasks.json", f"{len(reg['tasks'])} serials, next {reg['next']}" if path.is_file() else "not created yet")
    except (OSError, ValueError, AttributeError) as e:
        report("FAIL", "tasks.json", f"unreadable ({e}); the calendar list is skipped",
               f"restore it from git: git -C \"{root}\" checkout -- {agg.TASK_REGISTRY}")


def check_git(root):
    if not shutil.which("git"):
        report("WARN", "git", "not found: no commits and no drift check", "install Git (https://git-scm.com)")
    elif not (root / ".git").is_dir():
        report("WARN", "git", f"{root} is not a git repo: summaries are not committed", f'git -C "{root}" init')
    else:
        report("OK", "git", "repo found, commits enabled")


def check_drive(offline):
    dest = os.environ.get("STATUS_GDRIVE_DEST")
    if not dest:
        report("OK", "drive", "STATUS_GDRIVE_DEST not set, no push")
        return
    exe = shutil.which("rclone")
    if not exe:
        report("FAIL", "rclone", "not found, but STATUS_GDRIVE_DEST is set", "install rclone (https://rclone.org/install/)")
        return
    remote = dest.split(":", 1)[0] + ":"
    r = run([exe, "listremotes"], 20)
    if r is None or remote not in r.stdout.split():
        conf = run([exe, "config", "file"], 20)
        where = conf.stdout.strip().splitlines()[-1] if conf and conf.stdout.strip() else "?"
        report("FAIL", "rclone remote", f"{remote} not in the config this Python sees ({where})",
               f"run: rclone config  (create {remote}), or see the python sandbox check above")
        return
    report("OK", "rclone remote", remote)
    if offline:
        return
    r = run([exe, "lsf", dest, "--max-depth", "1"], 30)
    if r is None or r.returncode:
        detail = (r.stderr.strip().splitlines() or ["timeout"])[-1] if r else "timeout"
        report("FAIL", "drive", f"{dest} not reachable: {detail}", f"rclone config reconnect {remote}")
    else:
        report("OK", "drive", f"{dest} reachable")
    if r is not None and "shared Google Drive client_id" in r.stderr:
        report("WARN", "drive client id", "rclone's shared client_id is being retired during 2026",
               "create your own: https://rclone.org/drive/#making-your-own-client-id")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", help="status root (folder that holds projects/); default: STATUS_ROOT")
    ap.add_argument("--offline", action="store_true", help="skip the network request")
    args = ap.parse_args()
    if args.root:
        os.environ["STATUS_ROOT"] = args.root

    check_python()
    if check_yaml():
        import aggregate as agg  # needs PyYAML
        agg.safe_console()
        root = check_root(agg)
        check_registry(agg, root)
        check_git(root)
        check_drive(args.offline)

    for level, check, detail, fix in RESULTS:
        print(f"{level:4}  {check}: {detail}")
        if fix and level != "OK":
            print(f"      fix: {fix}")
    failed = sum(r[0] == "FAIL" for r in RESULTS)
    warned = sum(r[0] == "WARN" for r in RESULTS)
    print(f"{failed} failed, {warned} warnings")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
