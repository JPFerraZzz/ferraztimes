"""Recolha de dados. Cada funcao recebe `fetch` (igual a util.http_get) para poder ser testada sem rede."""
import json
import os
import re
import shutil
import time
from datetime import datetime, timedelta, timezone

from .rss import parse_feed
from .util import clip, norm

DEFAULT_FEEDS = {
    "portugal": [
        ["Observador", "https://observador.pt/feed/"],
        ["Público", "https://feeds.feedburner.com/PublicoRSS"],
        ["RTP Notícias", "https://www.rtp.pt/noticias/rss"],
    ],
    "tech": [
        ["Ars Technica", "https://feeds.arstechnica.com/arstechnica/index"],
        ["Hackaday", "https://hackaday.com/blog/feed/"],
    ],
    "ia": [
        ["Hugging Face", "https://huggingface.co/blog/feed.xml"],
        ["Simon Willison", "https://simonwillison.net/atom/everything/"],
    ],
    "ciber": [
        ["Krebs on Security", "https://krebsonsecurity.com/feed/"],
        ["BleepingComputer", "https://www.bleepingcomputer.com/feed/"],
        ["The Hacker News", "https://feeds.feedburner.com/TheHackersNews"],
        ["Schneier on Security", "https://www.schneier.com/feed/atom/"],
    ],
}

# id -> (titulo da secao, numero de artigos)
SECTION_META = {
    "portugal": ("Portugal", 3),
    "tech": ("Tecnologia", 3),
    "ia": ("Inteligência Artificial", 3),
    "ciber": ("Cibersegurança", 3),
}


def load_feeds(data_dir):
    """Se existir /data/feeds.json, substitui a lista por defeito (mesmo formato)."""
    path = os.path.join(data_dir, "feeds.json")
    try:
        with open(path, encoding="utf-8") as f:
            custom = json.load(f)
        if isinstance(custom, dict):
            return {**DEFAULT_FEEDS, **custom}
    except (OSError, ValueError):
        pass
    return DEFAULT_FEEDS


# ---------- noticias ----------

# Na seccao Portugal so entram noticias: opiniao e cronicas nao sao neutras, os boletins de
# radio juntam varios assuntos num item e o Publico Brasil nao vem em pt-PT.
NOT_NEWS = re.compile(r"/(opiniao|cronica|programas|newsletter|publico-brasil|noticiario-antena1)/")

# O utilizador nao quer desporto na seccao Portugal
SPORT_LINK = re.compile(r"/(desporto|futebol[\w-]*|modalidades|mundial[\w-]*)/")
SPORT_WORDS = re.compile(
    r"\b(futebol|futsal|benfica|sporting|fc porto|i liga|liga dos campeoes|liga europa|championship|"
    r"premier league|selecao nacional|treinador|golos?|jornada|campeonato|taca de portugal|jogos olimpicos|"
    r"tenis|andebol|basquetebol|ciclismo|formula 1|motogp)\b")


def is_sport(it):
    return bool(SPORT_LINK.search(it["link"]) or SPORT_WORDS.search(norm(it["title"] + " " + it["summary"])))


def interest_score(text, interests):
    t = " " + norm(text) + " "
    s = 0.0
    for it in interests:
        k = norm(it.get("keyword", ""))
        if not k:
            continue
        needle = " " + k if len(k) >= 4 else " " + k + " "
        if needle in t:
            s += float(it.get("weight", 1))
    return s


def fetch_section(section_id, feeds, fetch, now, interests, limit):
    items = []
    for name, url in feeds:
        try:
            items += parse_feed(fetch(url, timeout=15), name)
        except Exception:
            continue

    horizon = now - timedelta(hours=72)
    seen, fresh = set(), []
    for it in items:
        if section_id == "portugal" and (NOT_NEWS.search(it["link"]) or is_sport(it)):
            continue
        key = norm(it["title"])
        if key in seen:
            continue
        seen.add(key)
        if it["published"] is not None and it["published"] < horizon:
            continue
        it["score"] = interest_score(it["title"] + " " + it["summary"], interests)
        fresh.append(it)

    def when(it):
        return it["published"] or (now - timedelta(hours=48))

    if section_id == "portugal":
        # Intercala as fontes por data, para nenhum jornal dominar a edicao
        by_source = {}
        for it in sorted(fresh, key=when, reverse=True):
            by_source.setdefault(it["source"], []).append(it)
        out, queues = [], list(by_source.values())
        while queues and len(out) < limit:
            for q in list(queues):
                if q and len(out) < limit:
                    out.append(q.pop(0))
                if not q:
                    queues.remove(q)
        return out

    def rank(it):
        age_h = max(0.0, (now - when(it)).total_seconds() / 3600)
        return (it["score"] + 0.5) / (1 + age_h / 24)

    return sorted(fresh, key=rank, reverse=True)[:limit]


# ---------- tempo ----------

WMO = {
    0: "céu limpo", 1: "pouco nublado", 2: "parcialmente nublado", 3: "nublado",
    45: "nevoeiro", 48: "nevoeiro", 51: "chuvisco", 53: "chuvisco", 55: "chuvisco",
    61: "chuva fraca", 63: "chuva", 65: "chuva forte", 80: "aguaceiros", 81: "aguaceiros",
    82: "aguaceiros fortes", 95: "trovoada", 96: "trovoada", 99: "trovoada",
}


RETRY_SECONDS = 5


def weather(cfg, fetch):
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={cfg.latitude}&longitude={cfg.longitude}"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,"
        "apparent_temperature_max,wind_speed_10m_max,uv_index_max,sunrise,sunset"
        f"&timezone={cfg.tz}&forecast_days=1"
    )
    try:
        raw = fetch(url, timeout=10)
    except OSError:  # o Open-Meteo da 503 de vez em quando
        time.sleep(RETRY_SECONDS)
        raw = fetch(url, timeout=10)
    d = json.loads(raw)["daily"]
    return {
        "city": cfg.city,
        "tmax": round(d["temperature_2m_max"][0]),
        "tmin": round(d["temperature_2m_min"][0]),
        "rain": d["precipitation_probability_max"][0],
        "text": WMO.get(d["weather_code"][0], "tempo variável"),
        "feels": (d.get("apparent_temperature_max") or [None])[0],
        "wind": (d.get("wind_speed_10m_max") or [None])[0],
        "uv": (d.get("uv_index_max") or [None])[0],
        "sunrise": (d.get("sunrise") or [""])[0][-5:],
        "sunset": (d.get("sunset") or [""])[0][-5:],
    }


def temperature_now(cfg, fetch):
    url = ("https://api.open-meteo.com/v1/forecast"
           f"?latitude={cfg.latitude}&longitude={cfg.longitude}&current=temperature_2m")
    return round(json.loads(fetch(url, timeout=10))["current"]["temperature_2m"])


# ---------- servidor ----------

def sysinfo(cfg):
    out = {}
    try:
        mem = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, _, v = line.partition(":")
                mem[k] = int(v.split()[0])
        out["ram_total_gb"] = round(mem["MemTotal"] / 1048576, 1)
        out["ram_free_gb"] = round(mem["MemAvailable"] / 1048576, 1)
    except (OSError, KeyError, ValueError):
        pass
    try:
        with open("/proc/uptime") as f:
            out["uptime_days"] = round(float(f.read().split()[0]) / 86400, 1)
    except (OSError, ValueError):
        pass
    try:
        out["load"] = round(os.getloadavg()[0], 2)
    except OSError:
        pass
    try:
        du = shutil.disk_usage(cfg.data_dir)
        out["disk_used_pct"] = round(du.used / du.total * 100)
        out["disk_free_gb"] = round(du.free / 1e9)
    except OSError:
        pass
    return out


def containers(cfg, fetch):
    data = json.loads(fetch(cfg.docker_url + "/containers/json?all=1", timeout=10))
    running, down = 0, []
    for c in data:
        name = (c.get("Names") or ["?"])[0].lstrip("/")
        if c.get("State") == "running":
            running += 1
        else:
            down.append(f"{name} ({c.get('State', '?')})")
    return {"running": running, "down": down}


# ---------- cinema (Seerr / Jellyseerr / Overseerr) ----------

STATUS = {2: "Pedido pendente", 3: "A descarregar", 4: "Parcialmente disponível", 5: "Já disponível"}


def _parse_day(s):
    try:
        return datetime.strptime((s or "")[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def seerr(cfg, fetch, today, count=3):
    """Os filmes mais populares que um pedido ja consegue descarregar."""
    base, h = cfg.seerr_url, {"X-Api-Key": cfg.seerr_api_key}

    def get(path):
        return json.loads(fetch(f"{base}/api/v1{path}", headers=h, timeout=15))

    found = {}
    for page in (1, 2, 3):
        for m in get(f"/discover/trending?language=pt&page={page}").get("results", []):
            day = _parse_day(m.get("releaseDate"))
            status = (m.get("mediaInfo") or {}).get("status")
            # os que ja estao na biblioteca nao sao para pedir
            if (m.get("mediaType") == "movie" and day and status != 5
                    and today - timedelta(days=365) <= day <= today):
                found[m["id"]] = m

    def digital(movie_id):
        """Ja saiu em digital ou disco? Sem resposta da Seerr conta como nao."""
        try:
            countries = get(f"/movie/{movie_id}?language=pt")["releases"]["results"]
        except Exception:
            return False
        return any(r.get("type") in (4, 5) and (_parse_day(r.get("release_date")) or today + timedelta(1)) <= today
                   for c in countries for r in c.get("release_dates", []))

    out = []
    for m in sorted(found.values(), key=lambda m: m.get("popularity") or 0, reverse=True):
        if len(out) == count:
            break
        if not digital(m["id"]):
            continue
        day = _parse_day(m.get("releaseDate"))
        state = STATUS.get((m.get("mediaInfo") or {}).get("status"))
        out.append({
            "title": m.get("title") or m.get("originalTitle") or "?",
            "summary": clip(m.get("overview") or "", 160),
            "meta": " · ".join(x for x in (f"Estreou a {day.strftime('%d/%m')}", state) if x),
            "url": f"{base}/movie/{m.get('id')}",
            "source": "Seerr",
        })
    return out


# ---------- github ----------

def github(cfg, fetch, now):
    """Envios (pushes) por repositorio: o PushEvent publico ja nao diz quantos commits traz."""
    url = f"https://api.github.com/users/{cfg.github_user}/events/public?per_page=50"
    events = json.loads(fetch(url, headers={"Accept": "application/vnd.github+json"}, timeout=15))
    cutoff = now - timedelta(hours=48)
    per_repo = {}
    for e in events:
        if e.get("type") != "PushEvent":
            continue
        try:
            when = datetime.fromisoformat(e["created_at"].replace("Z", "+00:00"))
        except (KeyError, ValueError):
            continue
        if when < cutoff:
            continue
        repo = e.get("repo", {}).get("name", "?").split("/")[-1]
        per_repo[repo] = per_repo.get(repo, 0) + 1
    return sorted(per_repo.items(), key=lambda kv: kv[1], reverse=True)


# ---------- agenda (vem do iPhone) ----------

def calendar_events(events, now, days=3):
    """events: lista de dicts {title,start,end,location,allDay} enviados pela app."""
    start_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end_day = start_day + timedelta(days=days)

    def when(value):
        d = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return d.replace(tzinfo=now.tzinfo) if d.tzinfo is None else d.astimezone(now.tzinfo)

    out = []
    for e in events:
        try:
            s = when(e["start"])
            t = when(e.get("end") or e["start"])
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
            continue
        # entra o que comeca na janela e o que ja vinha de antes e ainda nao acabou
        if not (s < end_day and (s >= start_day or t > start_day)):
            continue
        out.append({"title": str(e.get("title") or "(sem título)"), "start": s, "end": t,
                    "all_day": bool(e.get("allDay")), "location": str(e.get("location") or "")})
    return sorted(out, key=lambda x: x["start"])
