"""Testes de regressao: casos que os dados simulados de test_all.py nao cobriam."""
import os
import stat
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app import collectors as col
from app.config import Config
from app.llm import Writer, _clean
from app.main import should_build
from app.pipeline import event_meta
from app.rss import parse_feed
from app.store import Store
from app.util import http_get

TZ = ZoneInfo("Europe/Lisbon")
NOW = datetime(2026, 12, 20, 9, 30, tzinfo=TZ)


def feed(item, prolog=b""):
    return prolog + b"<rss version='2.0'><channel><item>" + item + b"</item></channel></rss>"


class TestFeeds(unittest.TestCase):
    ITEM = b"<title>A&nbsp;casa &eacute; nova &amp; cara</title><link>https://x/1</link>"

    def test_html_entities_do_not_kill_the_feed(self):
        items = parse_feed(feed(self.ITEM), "S")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "A casa \u00e9 nova & cara")

    def test_leading_blank_lines_and_control_chars(self):
        items = parse_feed(feed(b"<title>Um\x0btitulo</title><link>https://x/1</link>",
                                b"\n\n<?xml version='1.0'?>"), "S")
        self.assertEqual(len(items), 1)

    def test_atom_prefers_published_over_updated(self):
        data = (b"<feed xmlns='http://www.w3.org/2005/Atom'><entry><title>T</title>"
                b"<link href='https://x/1'/><updated>2026-12-20T08:00:00Z</updated>"
                b"<published>2025-01-01T08:00:00Z</published></entry></feed>")
        self.assertEqual(parse_feed(data, "S")[0]["published"].year, 2025)


class TestCalendar(unittest.TestCase):
    def test_bad_entries_are_skipped(self):
        events = ["lixo", None, {"start": 5}, {"title": "Boa", "start": "2026-12-20T10:00:00Z"}]
        self.assertEqual([e["title"] for e in col.calendar_events(events, NOW)], ["Boa"])

    def test_ongoing_multiday_event_is_shown_as_today(self):
        events = [{"title": "Viagem", "start": "2026-12-18T09:00:00Z", "end": "2026-12-22T18:00:00Z"}]
        out = col.calendar_events(events, NOW)
        self.assertEqual([e["title"] for e in out], ["Viagem"])
        self.assertEqual(event_meta(out[0], NOW), "Hoje, em curso")

    def test_yesterday_all_day_event_is_not_shown(self):
        events = [{"title": "Ontem", "start": "2026-12-19T00:00:00Z", "end": "2026-12-19T23:59:59Z", "allDay": True}]
        self.assertEqual(col.calendar_events(events, NOW), [])


class TestConfig(unittest.TestCase):
    def test_empty_values_use_defaults(self):
        env = {"FERRAZ_TOKEN": "t" * 16, "LLM_BUDGET_SECONDS": "", "LATITUDE": "", "BUILD_AT": ""}
        with mock.patch.dict(os.environ, env, clear=True):
            cfg = Config.from_env()
        self.assertEqual((cfg.llm_budget_seconds, cfg.latitude, cfg.build_at), (1200, 41.15, "09:30"))


class TestScheduler(unittest.TestCase):
    def test_first_build_does_not_wait_for_host_uptime(self):
        # logo a seguir a um reinicio do servidor, time.monotonic() e pequeno
        self.assertTrue(should_build(NOW, "09:30", False, None, 60.0))
        self.assertFalse(should_build(NOW, "09:30", False, 60.0, 600.0))
        self.assertTrue(should_build(NOW, "09:30", False, 60.0, 1900.0))


class TestStore(unittest.TestCase):
    def test_editions_are_readable_outside_the_container(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)
            store.save_edition({"date": "2026-12-20"})
            store.save_calendar([], "x")
            mode = lambda *p: stat.S_IMODE(os.stat(os.path.join(tmp, *p)).st_mode)
            self.assertEqual(mode("editions", "2026-12-20.json"), 0o644)
            self.assertEqual(mode("calendar.json"), 0o600)


class TestWriter(unittest.TestCase):
    def test_keeps_csharp_and_underscores(self):
        self.assertEqual(_clean("**Novo** C# em my_repo."), "Novo C# em my_repo.")

    def test_truncated_summary_is_cut_at_last_sentence(self):
        w = Writer(lambda p, n: "A primeira frase est\u00e1 completa. A segunda fica a mei")
        self.assertEqual(w.summarize("t", "texto"), "A primeira frase est\u00e1 completa.")

    def test_summary_without_any_full_sentence_uses_fallback(self):
        w = Writer(lambda p, n: "O Governo anunciou que vai")
        self.assertEqual(w.summarize("t", "Texto original."), "Texto original.")


class TestHttpGet(unittest.TestCase):
    def test_slow_drip_response_has_a_total_deadline(self):
        class Drip(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                try:
                    for _ in range(40):
                        self.wfile.write(b"x")
                        self.wfile.flush()
                        time.sleep(0.1)
                except OSError:
                    pass

        srv = ThreadingHTTPServer(("127.0.0.1", 0), Drip)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            t0 = time.monotonic()
            with self.assertRaises(TimeoutError):
                http_get(f"http://127.0.0.1:{srv.server_address[1]}/", timeout=0.5)
            self.assertLess(time.monotonic() - t0, 2.5)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()


class TestSoNoticias(unittest.TestCase):
    def test_opiniao_boletins_e_brasil_ficam_fora_de_portugal(self):
        from app import collectors as col
        links = ["https://observador.pt/opiniao/x/", "https://observador.pt/programas/noticiario/x/",
                 "https://www.publico.pt/2026/12/22/newsletter/despertador",
                 "https://www.publico.pt/2026/12/22/publico-brasil/noticia/x",
                 "https://www.rtp.pt/noticias/noticiario-antena1/x", "https://www.publico.pt/2026/12/22/p/cronica/x",
                 "https://observador.pt/2026/12/22/uma-noticia/"]
        body = "".join(f"<item><title>T{i}</title><link>{u}</link></item>" for i, u in enumerate(links))
        data = f"<rss><channel>{body}</channel></rss>".encode()
        now = datetime(2026, 12, 22, 9, 30, tzinfo=ZoneInfo("UTC"))
        out = col.fetch_section("portugal", [["x", "u"]], lambda url, timeout: data, now, [], 10)
        self.assertEqual([i["link"] for i in out], [links[-1]])


class TestTravessoes(unittest.TestCase):
    def test_travessao_passa_a_virgula(self):
        from app.util import no_dashes
        self.assertEqual(no_dashes("Lisboa \u2014 hoje \u2013 chove"), "Lisboa, hoje, chove")


class TestEntradaInteira(unittest.TestCase):
    def test_frase_cortada_nao_vai_para_o_modelo(self):
        from app.llm import _whole_input
        self.assertEqual(_whole_input("Entraram na rede. O atacante leu ou [...]"), "Entraram na rede.")
        self.assertEqual(_whole_input("Uma frase. " + "palavra " * 200, 60), "Uma frase.")
        self.assertEqual(_whole_input("Frase completa."), "Frase completa.")
