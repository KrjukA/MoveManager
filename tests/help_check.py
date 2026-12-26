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


PREP = {"projects", "samples", "presets", "tracks", "clips", "history"}      # подготовка шага: Guide PREP в help.js


def selector_missing(sel, html):
    """Части селектора (id, класс, атрибут), которых нет в интерфейсе."""
    out = []
    for a, v in re.findall(r"\[([a-z-]+)=([a-z0-9-]+)\]", sel):
        if not re.search(rf'{a}=\\?"{v}\\?"', html) and not re.search(rf"{a}=\\?\"\$\{{", html):
            out.append(f"[{a}={v}]")
    bare = re.sub(r"\[[^\]]*\]", " ", sel)
    out += [f"[{a}]" for a in re.findall(r"\[([a-z-]+)\]", sel) if a not in html]
    out += [f"#{i}" for i in re.findall(r"#([A-Za-z0-9_-]+)", bare) if f'id="{i}"' not in html]
    out += [f".{c}" for c in re.findall(r"\.([A-Za-z0-9_-]+)", bare) if not re.search(rf'class="[^"]*\b{c}\b', html)]
    return out


def guide_problems(lessons, news, topics, html):
    out, topic_ids, lesson_ids = [], {t["id"] for t in topics}, [x["id"] for x in lessons]

    def text(where, s):
        for lang in ("en", "ru"):
            v = (s or {}).get(lang)
            if not isinstance(v, str) or not v.strip():
                out.append(f"{where}: no {lang}")
            elif TAG.search(v):
                out.append(f"{where}: HTML tag in {lang}")

    def sel(where, s):
        out.extend(f"{where}: no {x} on the page" for x in selector_missing(s, html))
    if len(set(lesson_ids)) != len(lesson_ids):
        out.append("duplicate lesson")
    for x in lessons:
        if x.get("topic") not in topic_ids:
            out.append(f"{x['id']}: unknown topic {x.get('topic')}")
        text(x["id"], x.get("title"))
        for n, s in enumerate(x["steps"], 1):
            where = f"{x['id']}/{n}"
            text(where, s.get("text"))
            if s.get("prep", "projects") not in PREP:
                out.append(f"{where}: unknown prep {s['prep']}")
            for w in [s] if s.get("sel") else []:
                sel(where, w["sel"])
            for w in s.get("wait", []):
                sel(where, w["sel"])
                text(where + " wait", w.get("text"))
    seen = set()
    for n in news:
        text(n["id"], n.get("title"))
        text(n["id"], n.get("text"))
        if (n["id"], n["version"]) in seen or not re.fullmatch(r"\d+\.\d+\.\d+", n["version"]):
            out.append(f"{n['id']}: bad version or duplicate")
        seen.add((n["id"], n["version"]))
        if n.get("lesson") and n["lesson"] not in lesson_ids or n.get("topic") and n["topic"] not in topic_ids:
            out.append(f"{n['id']}: unknown lesson or topic")
        if not (n.get("lesson") or n.get("topic")):
            out.append(f"{n['id']}: nothing to show")
        if n.get("sel"):
            sel(n["id"], n["sel"])
    return out
