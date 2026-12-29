import time
from datetime import datetime
from zoneinfo import ZoneInfo

from . import collectors as col
from .tasks import load_tasks
from .util import clip, log, no_dashes

WEEKDAYS = ["Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira", "Sábado", "Domingo"]
WEEKDAYS_SHORT = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
MONTHS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
          "setembro", "outubro", "novembro", "dezembro"]

MASTHEAD = "The New York Ferraz"
TAGLINE = "Aprovado por um router e zero jornalistas"


_PICK = "Escolhe as notícias mais importantes, cada uma sobre um assunto diferente. "
CRITERIA = {
    "portugal": _PICK + "São de um jornal português: dá prioridade à política e à informática. "
                "Nada de futebol nem de outro desporto.",
    "tech": _PICK + "Secção de tecnologia.",
    "ia": _PICK + "Secção de inteligência artificial.",
    "ciber": _PICK + "Secção de cibersegurança: falhas e ataques com mais impacto.",
}


def date_label(d):
    return f"{WEEKDAYS[d.weekday()]}, {d.day} de {MONTHS[d.month - 1]} de {d.year}"


def safe(name, fn, default=None):
    try:
        return fn()
    except Exception as e:
        log(f"collector {name} failed: {type(e).__name__}: {e}")
        return default


def rel_time(published, now):
    if published is None:
        return ""
    hours = (now - published).total_seconds() / 3600
    if hours < 1:
        return "há minutos"
    if hours < 24:
        return f"há {int(hours)} h"
    return f"há {int(hours // 24)} d"


def event_meta(ev, now):
    s, e = ev["start"], ev["end"]
    if s.date() < now.date():
        return "Hoje, em curso"
    if s.date() == now.date():
        day = "Hoje"
    elif (s.date() - now.date()).days == 1:
        day = "Amanhã"
    else:
        day = WEEKDAYS_SHORT[s.weekday()].capitalize() + f" {s.day}"
    if ev["all_day"]:
        return f"{day}, dia inteiro"
    return f"{day}, {s:%H:%M} a {e:%H:%M}"


def server_bulletin(dk):
    if not dk:
        return "Sem notícias dos contentores."
    n = len(dk["down"])
    if n == 0:
        return f"Noite calma na sala das máquinas: os {dk['running']} contentores estão a correr."
    return f"Atenção na sala das máquinas: {n} {'contentor parado' if n == 1 else 'contentores parados'}."


def build_edition(cfg, writer, fetch, now, profile, calendar_store):
    t0 = time.monotonic()
    tz = ZoneInfo(cfg.tz)
    now = now.astimezone(tz)
    interests = profile.get("interests", [])
    name = profile.get("name", "")
    feeds = col.load_feeds(cfg.data_dir)

    # ---- collection (any collector may fail without spoiling the paper) ----
    news = {}
    for sid, (_, limit) in col.SECTION_META.items():
        # fetch a list of candidates so the model can pick the best
        pool_size = 24 if sid == "portugal" else 10
        news[sid] = safe(f"noticias:{sid}",
                         lambda sid=sid: col.fetch_section(
                             sid, feeds.get(sid, []), fetch, now, interests, pool_size),
                         []) or []

    for sid, (title, limit) in col.SECTION_META.items():
        keep = limit + 1 if sid == "portugal" else limit  # one extra for the headline
        items = news[sid]
        if len(items) > keep:
            chosen = writer.pick(CRITERIA[sid], [it["title"] for it in items], keep)
            news[sid] = [items[i] for i in chosen] if chosen else items[:keep]

    pool = news.get("portugal") or next((v for v in news.values() if v), [])
    head_item = pool[0] if pool else None
    if head_item is not None:
        for lst in news.values():
            if head_item in lst:
                lst.remove(head_item)

    wx = safe("tempo", lambda: col.weather(cfg, fetch))
    sysi = safe("sistema", lambda: col.sysinfo(cfg), {})
    dk = safe("docker", lambda: col.containers(cfg, fetch)) if cfg.docker_url else None
    movies = safe("cinema", lambda: col.seerr(cfg, fetch, now.date())) if cfg.seerr_url and cfg.seerr_api_key else None
    gh = safe("github", lambda: col.github(cfg, fetch, now)) if cfg.github_user else None
    events = col.calendar_events(calendar_store.get("events", []), now)

    today_events = [e for e in events if e["start"].date() <= now.date()]

    # ---- writing ----
    # Portugal sources are already in European Portuguese: the newspaper's own text is used, without
    # the model (which rewrote it worse and could make things up). The model only handles English.
    from_portugal = pool is news.get("portugal")

    def title_and_summary(it, is_portuguese):
        text = it["text"] or it["summary"]
        if is_portuguese:
            return no_dashes(it["title"]), clip(no_dashes(text), 240)
        title, summary = writer.translate(it["title"], text)
        return no_dashes(title), summary

    headline = None
    if head_item:
        title, deck = title_and_summary(head_item, from_portugal)
        headline = {
            "title": title,
            "deck": deck,
            "url": head_item["link"],
            "source": head_item["source"],
        }

    def news_items(lst, is_portuguese):
        written = [(it, title_and_summary(it, is_portuguese)) for it in lst]
        return [{
            "title": title,
            "summary": summary,
            "source": it["source"],
            "meta": rel_time(it["published"], now),
            "url": it["link"],
        } for it, (title, summary) in written]

    sections = []

    # Today's list: tasks are printed as written; the model only suggests where to start
    tasks = safe("lista", lambda: load_tasks(cfg.data_dir, now.strftime("%Y-%m-%d")), []) or []
    if tasks:
        plan = writer.paragraph(
            "Em 1 ou 2 frases curtas, sugere por que ordem tratar as tarefas de hoje, tendo em conta a agenda. "
            "Não acrescentes tarefas.",
            [f"Tarefa: {t}" for t in tasks] + ([f"Agenda: {e['title']} ({e['start']:%H:%M})" for e in today_events] or ["Agenda: hoje não há eventos"]),
            "")
        sections.append({"id": "lista", "title": "Lista do dia", "intro": plan or None,
                         "items": [{"title": t} for t in tasks]})

    # Today
    hoje = []
    if wx:
        place = "no Porto e em Gaia" if wx["city"] == "Porto" else f"em {wx['city']}"
        hoje.append({"title": f"Tempo {place}",
                     "summary": f"{wx['text'].capitalize()}, mínima de {wx['tmin']}° e máxima de {wx['tmax']}°."})
    for ev in events[:8]:
        hoje.append({"title": ev["title"], "summary": ev["location"] or None, "meta": event_meta(ev, now)})
    sections.append({"id": "hoje", "title": "Hoje e próximos dias", "items": hoje})

    for sid, (title, _) in col.SECTION_META.items():
        if news.get(sid):
            sections.append({"id": sid, "title": title, "items": news_items(news[sid], sid == "portugal")})

    # Server
    srv = []
    if dk:
        srv.append({"title": "Contentores", "summary": f"{dk['running']} a correr" +
                    (f"; parados: {', '.join(dk['down'])}" if dk["down"] else "; nenhum parado")})
    if sysi:
        bits = []
        if "ram_free_gb" in sysi:
            bits.append(f"RAM livre {sysi['ram_free_gb']} de {sysi['ram_total_gb']} GB")
        if "disk_used_pct" in sysi:
            bits.append(f"disco {sysi['disk_used_pct']}% usado ({sysi['disk_free_gb']} GB livres)")
        if "uptime_days" in sysi:
            bits.append(f"ligado há {sysi['uptime_days']} dias")
        if "load" in sysi:
            bits.append(f"carga {sysi['load']}")
        if bits:
            line = ", ".join(bits)
            srv.append({"title": "Sistema", "summary": line[0].upper() + line[1:] + "."})
    if srv:
        # fixed sentence: the model swapped "free" for "in use" and got the numbers wrong
        server_note = server_bulletin(dk)
        sections.append({"id": "servidor", "title": "O Servidor", "intro": server_note, "items": srv})

    # Cinema
    if movies:
        sections.append({"id": "cinema", "title": "Cinema para pedir", "items": [
            {k: v for k, v in m.items() if k != "day"} for m in movies]})

    # Projects and studies
    proj = []
    for repo, n in gh or []:
        proj.append({"title": repo, "summary": f"{n} {'envio' if n == 1 else 'envios'} nas últimas 48 horas.",
                     "source": "GitHub"})
    nxt = (profile.get("studies", {}).get("next") or [])
    if nxt:
        proj.append({"title": "Próximo curso na fila", "summary": nxt[0]})
    if profile.get("projects"):
        proj.append({"title": "Projetos em mãos", "summary": ", ".join(profile["projects"])})
    if proj:
        sections.append({"id": "projetos", "title": "Projetos e estudos", "items": proj})

    return {
        "date": now.strftime("%Y-%m-%d"),
        "dateLabel": date_label(now),
        "masthead": MASTHEAD,
        "tagline": TAGLINE,
        "generatedAt": now.isoformat(timespec="seconds"),
        "headline": headline or {"title": "Dia calmo no servidor", "deck": "Sem notícias novas chegadas às fontes."},
        "sections": sections,
        "meta": {
            "model": cfg.claude_model,
            "llmCalls": writer.calls,
            "llmFallbacks": writer.fallbacks,
            "buildSeconds": round(time.monotonic() - t0),
        },
    }
