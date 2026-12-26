"""Проверка текстов справки (static/help-*.json): оба языка на месте, параметры совпадают с интерфейсом."""
import json
import re
from pathlib import Path

SECTIONS = ["start", "projects", "key", "listen", "clips", "drumgen", "samples", "presets", "history", "schwung",
            "app", "safety", "trouble"]
REQUIRED = ("id", "section", "since", "title", "what")
TAG = re.compile(r"</?[a-zA-Z][^>]*>")


def load(path):
    return json.loads(Path(path).read_text("utf-8"))["topics"]


def _texts(topic):
    """(где, {en, ru}) — все двуязычные строки темы."""
    for k in ("title", "what"):
        if k in topic:
            yield k, topic[k]
    for k in ("steps", "notes"):
        for i, t in enumerate(topic.get(k, [])):
            yield f"{k}[{i}]", t
    for i, p in enumerate(topic.get("params", [])):
        for k in ("label", "what", "values"):
            if k in p or k != "values":
                yield f"params[{i}].{k}", p.get(k)


def _tag(control, html):
    """Тег элемента с таким id; интерфейс частью лежит в строках JS, поэтому поиск по тексту."""
    m = re.search(r"<\w+\b(?:[^<>]|\$\{[^}]*\})*?\bid=\"" + re.escape(control) + r"\"(?:[^<>]|\$\{[^}]*\})*", html)
    if m:
        return m.group(0)
    return '"%s"' % control if '"%s"' % control in html else None      # id передан строкой: slider("pgFx", …)


def problems(topics, html):
    out, seen = [], set()
    for n, t in enumerate(topics):
        tid = t.get("id") or f"#{n}"
        bad = lambda msg: out.append(f"{tid}: {msg}")
        for k in REQUIRED:
            if k not in t:
                bad(f"no {k}")
        if "id" in t and not re.fullmatch(r"[a-z0-9-]+", t["id"]):
            bad("bad id")
        if tid in seen:
            bad("duplicate id")
        seen.add(tid)
        if "section" in t and t["section"] not in SECTIONS:
            bad(f"unknown section {t['section']}")
        for where, s in _texts(t):
            for lang in ("en", "ru"):
                v = s.get(lang) if isinstance(s, dict) else None
                if not isinstance(v, str) or not v.strip():
                    bad(f"{where}: no {lang}")
                elif TAG.search(v):
                    bad(f"{where}: HTML tag in {lang}")
        for p in t.get("params", []):
            c = p.get("control")
            if not c:
                continue
            tag = _tag(c, html)
            if not tag:
                bad(f"no control {c}")
                continue
            for a in ("min", "max"):
                if a in p:
                    m = re.search(rf'\b{a}="([^"]*)"', tag)
                    if not m or m.group(1) != str(p[a]):
                        bad(f"{c}: {a} is {m and m.group(1)}, help says {p[a]}")
    return out
