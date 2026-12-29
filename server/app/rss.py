import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from .util import strip_html


def _local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def parse_date(value):
    value = (value or "").strip()
    if not value:
        return None
    try:
        d = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        d = None
    if d is None:
        try:
            d = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d


_NAMED = re.compile(rb"&([A-Za-z][A-Za-z0-9]{1,31});")
_CONTROL = re.compile(rb"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_XML_ENTITIES = {b"amp", b"lt", b"gt", b"quot", b"apos"}


def _entity(m):
    if m.group(1) in _XML_ENTITIES:
        return m.group(0)
    char = html.unescape(m.group(0).decode("ascii"))
    if char.startswith("&"):
        return m.group(0)
    return "".join(f"&#{ord(c)};" for c in char).encode("ascii")


def _parse_xml(data):
    """XML de feeds reais: linhas em branco no inicio, entidades HTML (&nbsp;) e
    caracteres de controlo fariam o ElementTree deitar fora o feed inteiro."""
    data = data.lstrip()
    try:
        return ET.fromstring(data)
    except ET.ParseError:
        pass
    try:
        return ET.fromstring(_NAMED.sub(_entity, _CONTROL.sub(b" ", data)))
    except ET.ParseError:
        return None


def parse_feed(data, source):
    """RSS 2.0 e Atom. Devolve lista de dicts com title, link, summary, text, published, source."""
    root = _parse_xml(data)
    if root is None:
        return []

    out = []
    for el in root.iter():
        if _local(el.tag) not in ("item", "entry"):
            continue
        f = {"title": "", "link": "", "summary": "", "content": "", "date": None, "updated": None}
        for c in el:
            name = _local(c.tag)
            if name == "title" and not f["title"]:
                f["title"] = strip_html(c.text or "")
            elif name == "link":
                href = c.attrib.get("href")
                if href:
                    if c.attrib.get("rel", "alternate") == "alternate" and not f["link"]:
                        f["link"] = href
                elif (c.text or "").strip() and not f["link"]:
                    f["link"] = c.text.strip()
            elif name in ("description", "summary") and not f["summary"]:
                f["summary"] = strip_html(c.text or "")
            elif name in ("encoded", "content") and not f["content"]:
                f["content"] = strip_html(c.text or "")
            elif name in ("pubDate", "published", "date") and f["date"] is None:
                f["date"] = parse_date(c.text)
            elif name == "updated" and f["updated"] is None:
                f["updated"] = parse_date(c.text)
        if not f["title"] or not f["link"]:
            continue
        out.append({
            "title": f["title"],
            "link": f["link"],
            "summary": f["summary"] or f["content"],
            "text": f["content"] or f["summary"],
            "published": f["date"] or f["updated"],
            "source": source,
        })
    return out
