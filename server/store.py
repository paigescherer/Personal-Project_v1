"""Everything the council remembers lives in plain files: soul files, journals,
the lexicon and one folder per case."""
import io
import json
import os
import re
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
PANEL = ROOT / "panel"
CASES = ROOT / "cases"
LOCAL = CASES / "_local"

MEMORY_TAIL = 12000   # characters of journal a panelist carries into a session
FILE_BUDGET = 60000   # characters of attached material shown to the panel

_cases = {}


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


# ---- panel ---------------------------------------------------------------

def panel():
    return json.loads((PANEL / "panel.json").read_text(encoding="utf-8"))


def members():
    return panel()["members"]


def member(who):
    return next(m for m in members() if m["id"] == who)


def soul(who):
    return (PANEL / who / "soul.md").read_text(encoding="utf-8")


def _memory_file(who, local=False):
    # notes from machine-only cases stay in a file that is never pushed
    return PANEL / who / ("memory.local.md" if local else "memory.md")


def memory(who, local=False):
    p = _memory_file(who, local)
    return p.read_text(encoding="utf-8") if p.exists() else ""


def memory_tail(who):
    text = "\n\n".join(t for t in (memory(who), memory(who, True)) if t.strip())
    if len(text) <= MEMORY_TAIL:
        return text
    cut = text[-MEMORY_TAIL:]
    i = cut.find("\n## ")
    return cut[i + 1:] if i >= 0 else cut


def upsert_memory(who, case, entry):
    """One journal entry per case; rewriting it as the case develops."""
    marker = f"<!-- case:{case['id']} -->"
    block = f"## {time.strftime('%Y-%m-%d')} · {case['title']}\n{marker}\n\n{entry.strip()}\n"
    local = bool(case.get("local"))
    parts = [p for p in re.split(r"(?m)^(?=## )", memory(who, local)) if p.strip() and marker not in p]
    head = [p for p in parts if not p.startswith("## ")]
    entries = [p for p in parts if p.startswith("## ")]
    if not head:
        head = [f"# Journal of {member(who)['name']}\n\nNotes this panelist keeps from every session. Newest last.\n\n"]
    _write(_memory_file(who, local), "".join(head) + "".join(e.rstrip() + "\n\n" for e in entries) + block)


# ---- sources ---------------------------------------------------------------

def policy():
    return json.loads((PANEL / "source-policy.json").read_text(encoding="utf-8"))


def tier(url):
    pol = policy()
    host = (urlparse(url).hostname or "").lower().removeprefix("www.")

    def hit(domains):
        return any(host == d or host.endswith("." + d) for d in domains)

    if hit(pol["blocked"]):
        return "blocked"
    if hit(pol["preprint"]):
        return "preprint"
    if hit(pol["primary"]) or any(host.endswith(s) for s in pol["primary_suffixes"]):
        return "primary"
    return "general"


LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)(?:\s*[—–-]\s*(.*))?")


def parse_statement(text):
    """Splits a statement into its position line, body and tiered sources."""
    text = text.strip()
    position = ""
    m = re.match(r"\**POSITION:?\**:?\s*(.+)", text)
    if m:
        position = m.group(1).strip().strip("*")
        text = text[m.end():].strip()
    body = re.split(r"(?mi)^\**SOURCES:?\**:?\s*$", text, maxsplit=1)[0].strip()
    sources, seen = [], set()
    for m in LINK.finditer(text):
        url = m.group(2).rstrip(".,")
        if url in seen:
            continue
        seen.add(url)
        sources.append({"title": m.group(1), "url": url, "note": (m.group(3) or "").strip(), "tier": tier(url)})
    return {"position": position, "text": body, "sources": sources}


# ---- lexicon ---------------------------------------------------------------

def lexicon():
    return json.loads((PANEL / "lexicon.json").read_text(encoding="utf-8"))


def merge_lexicon(case, rows):
    lex = lexicon()
    known = {r["term"].lower() for r in lex}
    for r in rows:
        if not r.get("term") or r["term"].lower() in known:
            continue
        known.add(r["term"].lower())
        lex.append({"term": r["term"], "trigger": r.get("trigger", ""), "grounded": r.get("grounded", ""),
                    "rewrite": r.get("rewrite", ""), "category": r.get("category", "Other"),
                    "kind": r.get("kind", "translation"), "case": case["id"]})
    _write(PANEL / "lexicon.json", json.dumps(lex, indent=2, ensure_ascii=False) + "\n")


# ---- cases ---------------------------------------------------------------

def _dir(case):
    return (LOCAL if case.get("local") else CASES) / case["id"]


def save(case):
    case["updated"] = now()
    _cases[case["id"]] = case
    _write(_dir(case) / "case.json", json.dumps(case, indent=2, ensure_ascii=False) + "\n")
    _write(_dir(case) / "transcript.md", transcript_md(case))


def _load_all():
    for base in (CASES, LOCAL):
        if not base.exists():
            continue
        for f in base.glob("*/case.json"):
            try:
                c = json.loads(f.read_text(encoding="utf-8"))
                _cases.setdefault(c["id"], c)
            except (ValueError, KeyError):
                pass


def all_cases():
    _load_all()
    return sorted(_cases.values(), key=lambda c: c["created"], reverse=True)


def get(case_id):
    if case_id not in _cases:
        _load_all()
    return _cases.get(case_id)


def new_case(question, local=False):
    title = re.sub(r"\s+", " ", question).strip()
    title = title if len(title) <= 70 else title[:67].rsplit(" ", 1)[0] + "…"
    case = {"id": time.strftime("%Y%m%d-") + uuid.uuid4().hex[:6], "title": title, "question": question.strip(),
            "local": bool(local), "created": now(), "updated": now(), "stage": 1, "files": [], "messages": [],
            "private": {}, "proofs": {}, "audiences": {}, "table": None}
    return case


def add_message(case, who, kind, text, round_=0, **extra):
    msg = {"id": uuid.uuid4().hex[:10], "who": who, "kind": kind, "round": round_, "ts": now(), **extra}
    if who == "user":
        msg.update(position="", text=text.strip(), sources=[])
    else:
        msg.update(parse_statement(text))
    case["messages"].append(msg)
    return msg


def attach(case, name, data):
    """Stores an attached file and extracts its text for the panel."""
    safe = re.sub(r"[^A-Za-z0-9._ -]", "_", Path(name).name)[:120] or "file"
    path = _dir(case) / "files" / safe
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    ext = path.suffix.lower()
    try:
        if ext == ".pdf":
            from pypdf import PdfReader
            text = "\n\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages)
        elif ext == ".docx":
            from docx import Document
            text = "\n".join(p.text for p in Document(io.BytesIO(data)).paragraphs)
        else:
            text = data.decode("utf-8", "replace")
    except Exception as e:  # unreadable file: keep it, tell the panel nothing
        text = ""
        note = f"could not be read ({type(e).__name__})"
    else:
        note = "" if text.strip() else "no readable text found"
    _write(path.with_suffix(path.suffix + ".txt"), text)
    case["files"].append({"name": safe, "chars": len(text), "note": note})


def file_text(case):
    out, budget = [], FILE_BUDGET
    for f in case["files"]:
        p = _dir(case) / "files" / (f["name"] + ".txt")
        text = p.read_text(encoding="utf-8") if p.exists() else ""
        if not text.strip() or budget <= 0:
            continue
        chunk = text[:budget]
        budget -= len(chunk)
        cut = "\n[…file continues; the rest was not shown to you]" if len(chunk) < len(text) else ""
        out.append(f"--- attached file: {f['name']} ---\n{chunk}{cut}")
    return "\n\n".join(out)


def speaker(who):
    if who == "user":
        return "Paige"
    if who == "loom":
        return "The Loom"
    return member(who)["name"]


def transcript_md(case):
    lines = [f"# {case['title']}", "", f"**Question:** {case['question']}", ""]
    if case["files"]:
        lines += ["**Attached:** " + ", ".join(f["name"] for f in case["files"]), ""]
    for m in case["messages"]:
        label = {"opening": "opening view", "round": f"discussion round {m['round']}", "reply": "reply", "say": "to the room", "voice": "spoken reply"}.get(m["kind"], m["kind"])
        lines += [f"## {speaker(m['who'])} · {label}", ""]
        if m.get("position"):
            lines += [f"*{m['position']}*", ""]
        lines += [m["text"], ""]
        for s in m.get("sources", []):
            lines.append(f"- [{s['title']}]({s['url']}) ({s['tier']})")
        if m.get("sources"):
            lines.append("")
    t = case.get("table")
    if t:
        lines += ["## The Loom · what holds", "", f"> {t.get('thread', '')}", "", t.get("verdict", ""), ""]
        for key, head in (("agreements", "Agreed"), ("tensions", "Still disputed"), ("actions", "Next steps")):
            if t.get(key):
                lines += [f"**{head}**", ""] + [f"- {x}" for x in t[key]] + [""]
        if t.get("bridge", {}).get("test"):
            lines += ["**Bridge test**", "", t["bridge"]["test"], ""]
    return "\n".join(lines) + "\n"
