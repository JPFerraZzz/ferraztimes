"""Tasks in data/lista.md, under the "## Hoje" (today) heading.

Format: "- text" or "- [ ] text". "- [x] text" is done.
"- 2026-12-28: text" only shows from that day on.
The assistant also edits this file, so every other line is left alone.
"""
import os
import re
import tempfile
import threading

LINE = re.compile(r"\s*[-*]\s+(?:\[( |x|X)\]\s*)?(?:(\d{4}-\d{2}-\d{2}):\s*)?(.+)")
_lock = threading.Lock()


def _path(data_dir):
    return os.path.join(data_dir, "lista.md")


def _read(data_dir):
    try:
        with open(_path(data_dir), encoding="utf-8") as f:
            return f.read().splitlines()
    except FileNotFoundError:
        return []


def _open_tasks(lines):
    """(line index, date or None, text) of the open tasks."""
    active = False
    for i, line in enumerate(lines):
        if line.startswith("#"):
            active = line.lstrip("# ").strip().lower() == "hoje"
            continue
        m = LINE.match(line)
        if active and m and (m[1] or "").lower() != "x":
            yield i, m[2], m[3].strip()


def load_tasks(data_dir, today):
    """Open tasks that already count today."""
    return [t for _, d, t in _open_tasks(_read(data_dir)) if not d or d <= today]


def tasks_on(data_dir, date):
    """Open tasks dated exactly that day."""
    return [t for _, d, t in _open_tasks(_read(data_dir)) if d == date]


def _write(data_dir, lines):
    # keep owner and permissions: the container runs as root and the assistant does not
    path = _path(data_dir)
    try:
        st = os.stat(path)
        mode = st.st_mode & 0o777
    except FileNotFoundError:
        st, mode = os.stat(data_dir), 0o644
    fd, tmp = tempfile.mkstemp(dir=data_dir, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        os.chmod(tmp, mode)
        if os.geteuid() == 0:
            os.chown(tmp, st.st_uid, st.st_gid)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def set_tasks(data_dir, date, tasks):
    """Replaces that day's open tasks with the new ones."""
    new = [f"- {date}: {t}" for t in (" ".join(str(x).split()) for x in tasks) if t]
    with _lock:
        lines = _read(data_dir)
        old = {i for i, d, _ in _open_tasks(lines) if d == date}
        lines = [line for i, line in enumerate(lines) if i not in old]
        start = next((i for i, line in enumerate(lines)
                      if line.startswith("#") and line.lstrip("# ").strip().lower() == "hoje"), None)
        if start is None:
            lines += ["## Hoje"]
            start = len(lines) - 1
        end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("#")), len(lines))
        while end > start + 1 and not lines[end - 1].strip():
            end -= 1
        lines[end:end] = new
        _write(data_dir, lines)


def complete_task(data_dir, text, today):
    """Marks the first of today's tasks with this text as done."""
    with _lock:
        lines = _read(data_dir)
        for i, d, t in _open_tasks(lines):
            if t == text and (not d or d <= today):
                lines[i] = f"- [x] {d + ': ' if d else ''}{t}"
                _write(data_dir, lines)
                return True
    return False
