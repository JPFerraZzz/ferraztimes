import json
import os
import re
import tempfile

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _atomic_write(path, obj, mode=0o600):
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


class Store:
    def __init__(self, data_dir):
        self.dir = data_dir
        self.editions_dir = os.path.join(data_dir, "editions")
        os.makedirs(self.editions_dir, exist_ok=True)

    # editions
    def save_edition(self, edition, keep=30):
        _atomic_write(os.path.join(self.editions_dir, edition["date"] + ".json"), edition, mode=0o644)
        for old in self.dates()[keep:]:
            try:
                os.unlink(os.path.join(self.editions_dir, old + ".json"))
            except OSError:
                pass

    def dates(self):
        names = [n[:-5] for n in os.listdir(self.editions_dir) if n.endswith(".json")]
        return sorted((n for n in names if DATE_RE.match(n)), reverse=True)

    def get_edition(self, date):
        if not DATE_RE.match(date):
            return None
        try:
            with open(os.path.join(self.editions_dir, date + ".json"), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def latest(self):
        d = self.dates()
        return self.get_edition(d[0]) if d else None

    # calendar sent by the iPhone
    @property
    def _cal_path(self):
        return os.path.join(self.dir, "calendar.json")

    def save_calendar(self, events, updated_at):
        _atomic_write(self._cal_path, {"updatedAt": updated_at, "events": events})

    def load_calendar(self):
        try:
            with open(self._cal_path, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {"events": []}

    # profile
    def load_profile(self):
        try:
            with open(os.path.join(self.dir, "profile.json"), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}
