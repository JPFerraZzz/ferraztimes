import json
import os
import sys
import tempfile
import time
import unittest
import urllib.request
import urllib.error
from datetime import datetime, timedelta
from email.utils import format_datetime
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app import collectors as col
from app import reminder
from app.tasks import complete_task, set_tasks, tasks_on
from app.config import Config
from app.llm import Writer
from app.main import App, due
from app.pipeline import build_edition
from app.rss import parse_feed
from app.server import make_server
from app.store import Store

TZ = ZoneInfo("Europe/Lisbon")
NOW = datetime(2026, 12, 20, 9, 30, tzinfo=TZ)


def rss(items):
    body = ""
    for title, link, hours_ago, desc in items:
        d = format_datetime(NOW - timedelta(hours=hours_ago))
        body += (f"<item><title>{title}</title><link>{link}</link><pubDate>{d}</pubDate>"
                 f"<description><![CDATA[<p>{desc}</p>]]></description></item>")
    return f"<?xml version='1.0'?><rss version='2.0'><channel><title>x</title>{body}</channel></rss>".encode()


def atom(items):
    body = ""
    for title, link, hours_ago, desc in items:
        d = (NOW - timedelta(hours=hours_ago)).isoformat()
        body += (f"<entry><title>{title}</title><link href='{link}' rel='alternate'/>"
                 f"<updated>{d}</updated><summary>{desc}</summary></entry>")
    return f"<feed xmlns='http://www.w3.org/2005/Atom'><title>x</title>{body}</feed>".encode()


LONG = "O Governo anunciou hoje novas medidas para a habitação, que incluem apoios e alterações fiscais. " * 3


def fake_fetch(url, headers=None, timeout=15, max_bytes=0, data=None, method=None):
    if "observador" in url:
        return rss([("Governo anuncia medidas para a habitação", "https://o.pt/1", 2, LONG),
                    ("Moedas responde ao BE", "https://o.pt/2", 5, LONG)])
    if "feedburner.com/PublicoRSS" in url:
        return rss([("Parlamento debate orçamento", "https://p.pt/1", 3, LONG)])
    if "rtp.pt" in url:
        return rss([("Aviso vermelho no litoral", "https://r.pt/1", 1, LONG)])
    if "arstechnica" in url:
        return rss([("New Linux kernel ships", "https://a.com/1", 4, "A new Linux release with many changes.")])
    if "huggingface" in url:
        return rss([("Qwen4 adapters released", "https://hf.co/1", 6, "Small LoRA adapters for coding.")])
    if "krebsonsecurity" in url:
        return rss([("Zero day exploit hits routers", "https://k.com/1", 3, "A pentest team found a vulnerability CVE-2026-1.")])
    if "feedburner.com/TheHackersNews" in url:
        return atom([("Ransomware gang leaks data", "https://thn.com/1", 8, "Details of the leak.")])
    if "open-meteo" in url:
        return json.dumps({"daily": {"weather_code": [61], "temperature_2m_max": [14.4],
                                     "temperature_2m_min": [9.2], "precipitation_probability_max": [80]}}).encode()
    if "docker" in url:
        return json.dumps([{"Names": ["/jellyfin"], "State": "running"},
                           {"Names": ["/ntfy"], "State": "exited"}]).encode()
    if "/api/v1/movie/" in url:
        return json.dumps({"releases": {"results": [{"iso_3166_1": "US", "release_dates": [
            {"type": 4, "release_date": "2026-12-10T00:00:00.000Z"}]}]}}).encode()
    if "/discover/trending" in url:
        return json.dumps({"results": [
            {"id": 1, "mediaType": "movie", "title": "Filme Recente", "releaseDate": "2026-12-01",
             "overview": "Um filme.", "popularity": 5},
            {"id": 3, "mediaType": "movie", "title": "Filme Futuro", "releaseDate": "2027-01-10",
             "overview": "Em breve.", "popularity": 50},
            {"id": 2, "mediaType": "tv", "name": "Serie", "firstAirDate": "2026-12-01"}]}).encode()
    if "/discover/movies/upcoming" in url:
        return json.dumps({"results": [
            {"id": 3, "title": "Filme Futuro", "releaseDate": "2027-01-10", "overview": "Em breve."}]}).encode()
    if "api.github.com" in url:
        return json.dumps([{"type": "PushEvent", "created_at": (NOW - timedelta(hours=5)).astimezone().isoformat(),
                            "repo": {"name": "me/ferrazweb"},
                            "payload": {"before": "a", "head": "b", "push_id": 1, "ref": "refs/heads/main",
                                        "repository_id": 1}}]).encode()
    raise urllib.error.URLError("sem rede nos testes: " + url)


def make_cfg(tmp):
    return Config(token="t" * 16, data_dir=tmp, docker_url="http://docker",
                  seerr_url="http://seerr", seerr_api_key="k", github_user="me")


PROFILE = {"name": "Ana", "interests": [{"keyword": "pentest", "weight": 3}, {"keyword": "linux", "weight": 2}],
           "studies": {"next": ["Curso de Linux"]}, "projects": ["FerrazWeb"]}

CAL = {"events": [
    {"title": "Reunião", "start": "2026-12-20T14:00:00+00:00", "end": "2026-12-20T15:00:00+00:00", "location": "Porto"},
    {"title": "Antigo", "start": "2026-12-10T14:00:00+00:00", "end": "2026-12-10T15:00:00+00:00"},
]}


def good_llm(prompt, max_tokens):
    if "duas linhas" in prompt:
        return "Título: Título traduzido\nResumo: Resumo do modelo."
    return "Resumo do modelo."


class TestRss(unittest.TestCase):
    def test_rss_and_atom(self):
        a = parse_feed(rss([("T1", "https://x/1", 1, "desc <b>bold</b>")]), "S")
        self.assertEqual(a[0]["title"], "T1")
        self.assertEqual(a[0]["summary"], "desc bold")
        self.assertIsNotNone(a[0]["published"])
        b = parse_feed(atom([("T2", "https://x/2", 1, "sum")]), "S")
        self.assertEqual(b[0]["link"], "https://x/2")
        self.assertEqual(parse_feed(b"not xml", "S"), [])


col.RETRY_SECONDS = 0


class TestPipeline(unittest.TestCase):
    def build(self, generate):
        with tempfile.TemporaryDirectory() as tmp:
            return build_edition(make_cfg(tmp), Writer(generate), fake_fetch, NOW, PROFILE, CAL)

    def test_full_edition_with_llm(self):
        ed = self.build(good_llm)
        ids = [s["id"] for s in ed["sections"]]
        for expected in ["hoje", "portugal", "tech", "ia", "ciber", "servidor", "cinema", "projetos"]:
            self.assertIn(expected, ids)
        self.assertEqual(ed["date"], "2026-12-20")
        self.assertEqual(ed["dateLabel"], "Domingo, 20 de dezembro de 2026")
        # Portugal keeps the newspaper's lead; the model only handles English
        self.assertTrue(ed["headline"]["deck"].startswith("O Governo"))
        pt = next(s for s in ed["sections"] if s["id"] == "portugal")
        self.assertTrue(all(i["summary"].startswith("O Governo") for i in pt["items"]))
        tech = next(s for s in ed["sections"] if s["id"] == "tech")
        self.assertEqual(tech["items"][0]["summary"], "Resumo do modelo.")
        self.assertEqual(tech["items"][0]["title"], "Título traduzido")
        # the headline is not repeated in the section
        self.assertNotIn(ed["headline"]["url"], [i["url"] for i in pt["items"]])
        # calendar: only today's event, the old one is left out
        hoje = next(s for s in ed["sections"] if s["id"] == "hoje")
        titles = [i["title"] for i in hoje["items"]]
        self.assertIn("Reunião", titles)
        self.assertNotIn("Antigo", titles)
        srv = next(s for s in ed["sections"] if s["id"] == "servidor")
        self.assertEqual(srv["items"][0]["title"], "Contentores")
        cin = next(s for s in ed["sections"] if s["id"] == "cinema")
        # unreleased films are left out, however popular
        self.assertEqual([m["title"] for m in cin["items"]], ["Filme Recente"])
        self.assertTrue(cin["items"][0]["url"].endswith("/movie/1"))
        json.dumps(ed, ensure_ascii=False)

    def test_interest_ranking_puts_pentest_first(self):
        ed = self.build(None)
        ciber = next(s for s in ed["sections"] if s["id"] == "ciber")
        self.assertEqual(ciber["items"][0]["title"], "Zero day exploit hits routers")

    def test_llm_down_falls_back(self):
        def boom(prompt, n):
            raise TimeoutError("modelo off")
        ed = self.build(boom)
        tech = next(s for s in ed["sections"] if s["id"] == "tech")
        self.assertTrue(tech["items"][0]["summary"].startswith("A new Linux"))
        self.assertGreaterEqual(ed["meta"]["llmFallbacks"], 1)
        self.assertLessEqual(ed["meta"]["llmCalls"], 3)  # gives up after 3 failures

    def test_collector_failures_do_not_break_paper(self):
        def only_feeds(url, **kw):
            if "observador" in url:
                return rss([("Uma noticia", "https://o.pt/1", 2, LONG)])
            raise urllib.error.URLError("down")
        with tempfile.TemporaryDirectory() as tmp:
            ed = build_edition(make_cfg(tmp), Writer(None), only_feeds, NOW, PROFILE, {"events": []})
        ids = [s["id"] for s in ed["sections"]]
        self.assertIn("hoje", ids)
        self.assertNotIn("cinema", ids)
        self.assertEqual(ed["headline"]["url"], "https://o.pt/1")


class TestTaskList(unittest.TestCase):
    def test_tasks_and_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "lista.md"), "w") as f:
                f.write("# Lista\n## Hoje\n- [ ] Estudar\n- [x] Feita\n- 2026-12-19: Atrasada\n"
                        "- 2026-12-21: Futura\n## Para depois\n- Depois\n")
            ed = build_edition(make_cfg(tmp), Writer(None), fake_fetch, NOW, PROFILE, CAL)
        sec = ed["sections"][0]
        self.assertEqual(sec["id"], "lista")
        self.assertEqual([i["title"] for i in sec["items"]], ["Estudar", "Atrasada"])


class TestAgenda(unittest.TestCase):
    def test_set_and_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "lista.md")
            with open(path, "w") as f:
                f.write("# Lista\n## Hoje\n- Estudar\n- 2026-12-21: Antiga\n\n## Para depois\n- Depois\n")
            set_tasks(tmp, "2026-12-21", ["Ginásio", "  ", "Ligar\nao João"])
            self.assertEqual(tasks_on(tmp, "2026-12-21"), ["Ginásio", "Ligar ao João"])
            self.assertTrue(complete_task(tmp, "Estudar", "2026-12-20"))
            self.assertFalse(complete_task(tmp, "Ginásio", "2026-12-20"))
            with open(path) as f:
                text = f.read()
        self.assertEqual(text, "# Lista\n## Hoje\n- [x] Estudar\n- 2026-12-21: Ginásio\n"
                               "- 2026-12-21: Ligar ao João\n\n## Para depois\n- Depois\n")

    def test_reminder_only_without_tasks_and_once_per_time(self):
        calls = []

        def fetch(url, **kw):
            calls.append(url)

        with tempfile.TemporaryDirectory() as tmp:
            cfg = make_cfg(tmp)
            cfg.ntfy_url = "http://ntfy/t"
            at = NOW.replace(hour=21, minute=5)
            self.assertFalse(reminder.check(cfg, NOW, fetch))
            self.assertTrue(reminder.check(cfg, at, fetch))
            self.assertFalse(reminder.check(cfg, at, fetch))
            self.assertTrue(reminder.check(cfg, at.replace(hour=23), fetch))
            set_tasks(tmp, "2026-12-22", ["Coisa"])
            self.assertFalse(reminder.check(cfg, at + timedelta(days=1), fetch))
        self.assertEqual(len(calls), 2)


class TestSelection(unittest.TestCase):
    def test_pick_and_sport(self):
        self.assertEqual(Writer(lambda p, n: "3, 1, 9").pick("x", ["a", "b", "c"], 2), [2, 0])
        self.assertEqual(Writer(lambda p, n: "Não sei, talvez a 1").pick("x", ["a"], 1), [])
        self.assertTrue(col.is_sport({"link": "https://x/a", "title": "NEC muda de treinador", "summary": ""}))
        self.assertFalse(col.is_sport({"link": "https://x/a", "title": "Governo aprova orçamento", "summary": ""}))


class TestSchedule(unittest.TestCase):
    def test_due(self):
        self.assertFalse(due(NOW.replace(hour=9, minute=29), "09:30", False))
        self.assertTrue(due(NOW.replace(hour=9, minute=30), "09:30", False))
        self.assertTrue(due(NOW.replace(hour=15, minute=0), "09:30", False))
        self.assertFalse(due(NOW.replace(hour=15, minute=0), "09:30", True))


class TestHttp(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = make_cfg(tmp)
            app = App(cfg, fetch=fake_fetch, make_writer=lambda: Writer(good_llm))
            srv = make_server(app, 0)
            import threading
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            auth = {"Authorization": "Bearer " + cfg.token}

            def call(path, method="GET", body=None, headers=auth):
                req = urllib.request.Request(base + path, data=body, method=method, headers=headers)
                try:
                    with urllib.request.urlopen(req, timeout=10) as r:
                        return r.status, json.loads(r.read())
                except urllib.error.HTTPError as e:
                    return e.code, json.loads(e.read())

            self.assertEqual(call("/health", headers={})[0], 200)
            self.assertEqual(call("/edition/latest", headers={})[0], 401)
            self.assertEqual(call("/edition/latest", headers={"Authorization": "Bearer errado"})[0], 401)
            self.assertEqual(call("/edition/latest")[0], 404)
            self.assertEqual(call("/edition/..%2f..%2fetc", )[0], 404)

            code, _ = call("/calendar", "POST", json.dumps(CAL).encode())
            self.assertEqual(code, 200)
            self.assertEqual(call("/calendar", "POST", b"lixo")[0], 400)

            self.assertEqual(call("/weather", headers={})[0], 401)
            self.assertEqual(call("/tasks", headers={})[0], 401)
            tomorrow = call("/tasks")[1]["tomorrow"]
            body = json.dumps({"date": tomorrow, "tasks": ["Coisa"]}).encode()
            self.assertEqual(call("/tasks", "POST", body)[1]["tomorrowTasks"], ["Coisa"])
            self.assertEqual(call("/tasks", "POST", b'{"date": "x", "tasks": []}')[0], 400)

            Path = os.path
            with open(Path.join(tmp, "profile.json"), "w") as f:
                json.dump(PROFILE, f)
            self.assertEqual(call("/build?force=1", "POST", b"")[0], 202)
            for _ in range(100):
                code, ed = call("/edition/latest")
                if code == 200:
                    break
                time.sleep(0.1)
            self.assertEqual(code, 200)
            self.assertIn("sections", ed)
            self.assertEqual(call("/editions")[1]["dates"], [ed["date"]])
            srv.shutdown()


if __name__ == "__main__":
    unittest.main()
