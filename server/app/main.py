import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from . import reminder
from .config import Config
from .llm import Writer, claude_generate
from .pipeline import build_edition
from .server import serve_in_thread
from .store import Store
from .util import http_get, log


class App:
    def __init__(self, cfg, fetch=http_get, make_writer=None):
        self.cfg = cfg
        self.store = Store(cfg.data_dir)
        self.fetch = fetch
        self.make_writer = make_writer or (lambda: Writer(
            claude_generate(cfg.claude_model, cfg.llm_timeout), cfg.llm_budget_seconds))
        self._lock = threading.Lock()

    @property
    def building(self):
        return self._lock.locked()

    def build_now(self, force=False):
        """Monta e guarda a edicao de hoje. Devolve False se ja havia uma a ser montada."""
        if not self._lock.acquire(blocking=False):
            return False
        try:
            now = datetime.now(ZoneInfo(self.cfg.tz))
            today = now.strftime("%Y-%m-%d")
            if not force and self.store.get_edition(today):
                return True
            log("a montar a edicao de", today)
            edition = build_edition(self.cfg, self.make_writer(), self.fetch, now,
                                    self.store.load_profile(), self.store.load_calendar())
            self.store.save_edition(edition)
            log(f"edicao pronta em {edition['meta']['buildSeconds']} s "
                f"(llm: {edition['meta']['llmCalls']} chamadas, {edition['meta']['llmFallbacks']} fallbacks)")
            return True
        except Exception as e:
            log(f"build falhou: {type(e).__name__}: {e}")
            return True
        finally:
            self._lock.release()

    def trigger_build(self, force=False):
        if self.building:
            return False
        threading.Thread(target=self.build_now, kwargs={"force": force}, daemon=True).start()
        return True


def due(now, build_at, has_today):
    """Verdadeiro se ja passou a hora de montar e ainda nao ha edicao de hoje."""
    hh, mm = (int(x) for x in build_at.split(":"))
    return not has_today and (now.hour, now.minute) >= (hh, mm)


def should_build(now, build_at, has_today, last_try, mono):
    """Como due(), mas depois de uma tentativa falhada so volta a tentar passados 30 minutos."""
    return due(now, build_at, has_today) and (last_try is None or mono - last_try > 1800)


def main():
    cfg = Config.from_env()
    app = App(cfg)
    serve_in_thread(app, cfg.port)
    log(f"Ferraz Times a ouvir na porta {cfg.port}; edicao diaria as {cfg.build_at} ({cfg.tz})")
    last_try = None
    while True:
        now = datetime.now(ZoneInfo(cfg.tz))
        has_today = app.store.get_edition(now.strftime("%Y-%m-%d")) is not None
        if should_build(now, cfg.build_at, has_today, last_try, time.monotonic()):
            last_try = time.monotonic()
            app.build_now()
        try:
            reminder.check(cfg, datetime.now(ZoneInfo(cfg.tz)))
        except Exception as e:
            log(f"aviso falhou: {type(e).__name__}: {e}")
        time.sleep(30)


if __name__ == "__main__":
    main()
