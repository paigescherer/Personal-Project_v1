"""The conversation itself: who speaks when, what they are shown, and what
they write down afterwards."""
import asyncio
import json
import re
import uuid

from . import engine, store

ROUNDS = 2

SPOKEN = ("# Right now\nPaige is talking with the council out loud, across the table, and your reply will be spoken by a "
          "voice. Answer the way you would speak: two to four sentences, under 60 words. No POSITION line, no lists, no "
          "links, no markdown, no stage directions. If you are unsure of a fact, say so in words. Speak from your own lens "
          "and answer her, not the room in general.")
VOICE = "Paige has just said the last entry above, aloud. Reply to her now."
TRANSCRIPT_BUDGET = 45000

subscribers = {}   # case id -> set of queues
live = {}          # case id -> {message id: partial statement}
busy = set()       # case ids where the room is speaking


_tasks = set()


def spawn(coro):
    """Runs something in the background without holding the room."""
    t = asyncio.ensure_future(coro)
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)
    return t


def emit(case_id, **event):
    for q in list(subscribers.get(case_id, ())):
        q.put_nowait(event)


# ---- prompts ---------------------------------------------------------------

def source_rules():
    pol = store.policy()
    return (f"# Sources\n{pol['rule']}\n"
            f"Never cite these sites, and pass them as blocked_domains when you search: {', '.join(pol['blocked'])}.\n"
            "Never invent a study, statistic, quotation or link. Anything you assert from memory without a source in "
            "hand, mark \"(unverified)\".")


def panelist_system(who, private=False, spoken=False):
    me = store.member(who)
    others = "\n".join(f"- {m['name']}: {m['one_line']}" for m in store.members() if m["id"] != who)
    journal = store.memory_tail(who)
    parts = [store.soul(who), f"""# How this council works
You are one of four standing members of a think tank that Paige convenes to examine a question. The others:
{others}
A fifth, the Loom, never argues; it listens and distils what holds.

- Speak only as yourself, in the first person, in your own voice. Never write the others' lines.
- This is a live conversation, not a paper: plain prose, no headings, no bullet lists.
- Hold your ground where you have reason to, and concede out loud when someone lands a point. Agreement you do not mean is worthless here, and so is stubbornness for show.
- Argue from your own lens and your own kind of proof. The room already has the other three: if what you are about to say is what one of them would say, say what only you would say instead. Finding common ground is the Loom's job, not yours.
- You stay honest while you do it. You never assert what you believe is false; you press the questions, evidence and meaning that your lens cares about and the others neglect.
- Name the others when you answer them.
- This is a thought experiment. You are nobody's doctor or adviser, and you never promise an outcome.""", source_rules()]
    if journal.strip():
        parts.append("# Your journal\nThese are your own notes from earlier sessions. They are part of who you are now. "
                     "Stay continuous with them: your views may refine as evidence accumulates, but you do not lurch. "
                     "If today's question touches an earlier one, say so.\n\n" + journal)
    if private:
        parts.append("# Right now\nPaige has stepped into your alcove for a private one-to-one. Talk with her directly and "
                     "candidly, as yourself. No POSITION line. Under 160 words unless she asks for more. If you cite "
                     "sources, give them as markdown links.")
    elif spoken:
        parts.append(SPOKEN)
    else:
        parts.append("# Format of every statement to the room\nLine 1: `POSITION: ` then your current position in one sentence "
                     "of at most 25 words.\nThen a blank line and your statement.\nIf you used sources, finish with a line "
                     "`SOURCES:` and one line per source: `- [Title](url) — what it shows`.")
    return "\n\n".join(parts)


def case_block(case):
    out = [f"# The question before the council\n{case['question']}"]
    files = store.file_text(case)
    if files:
        out.append("# Material Paige attached\n" + files)
    return "\n\n".join(out)


def transcript(case):
    lines = []
    for m in case["messages"]:
        label = {"opening": "opening view", "round": f"discussion round {m['round']}", "reply": "reply to Paige",
                 "say": "to the room", "voice": "spoken reply to Paige"}.get(m["kind"], m["kind"])
        head = f"[{store.speaker(m['who'])} · {label}]"
        pos = f"Position: {m['position']}\n" if m.get("position") else ""
        lines.append(f"{head}\n{pos}{m['text']}")
    text = "\n\n".join(lines)
    if len(text) > TRANSCRIPT_BUDGET:   # keep the openings and the most recent talk
        text = text[:TRANSCRIPT_BUDGET // 3] + "\n\n[…earlier discussion omitted…]\n\n" + text[-2 * TRANSCRIPT_BUDGET // 3:]
    return "# The conversation so far\n" + text if text else ""


def parse_json(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise engine.EngineError("did not return a readable result")
    try:
        return json.loads(m.group(0))
    except ValueError:
        raise engine.EngineError("did not return a readable result")


# ---- one voice speaking ----------------------------------------------------

async def speak(case, who, kind, task, round_=0, search=False, spoken=False):
    cid, mid = case["id"], uuid.uuid4().hex[:10]
    live.setdefault(cid, {})[mid] = {"id": mid, "who": who, "kind": kind, "round": round_, "text": ""}
    emit(cid, type="start", id=mid, who=who, kind=kind, round=round_)

    def on_delta(t):
        live[cid][mid]["text"] += t
        emit(cid, type="delta", id=mid, who=who, text=t)

    def on_reset():
        live[cid][mid]["text"] = ""
        emit(cid, type="reset", id=mid, who=who)

    try:
        prompt = "\n\n".join(p for p in (case_block(case), transcript(case), "# Your turn\n" + task) if p)
        text = await engine.run(panelist_system(who, spoken=spoken), prompt, search=search, on_delta=on_delta, on_reset=on_reset,
                                on_status=lambda s: emit(cid, type="status", id=mid, who=who, status=s))
        return {"who": who, "kind": kind, "round": round_, "text": text, "id": mid}
    except Exception as e:
        emit(cid, type="failed", id=mid, who=who, error=str(e))
        return None
    finally:
        live[cid].pop(mid, None)


async def everyone(case, kind, task, round_=0, search=False, who=None, spoken=False):
    """The named members (all four by default) speak at once, none hearing the others until all have finished."""
    ids = who or [m["id"] for m in store.members()]
    results = await asyncio.gather(*(speak(case, i, kind, task, round_, search, spoken) for i in ids))
    for r in results:
        if r:
            msg = store.add_message(case, r["who"], r["kind"], r["text"], r["round"])
            emit(case["id"], type="message", temp=r["id"], message=msg)
    store.save(case)


def set_stage(case, stage):
    case["stage"] = stage
    emit(case["id"], type="stage", stage=stage)


OPENING = ("The council has just been convened and you have not heard the others yet. First run one or two web searches for "
           "real sources of the kind your lens counts as proof. Then give your opening view through your lens: what you think "
           "is actually going on, what the others are likely to miss, and what you would need to see. Under 170 words after "
           "the POSITION line.")
ROUND = ("Open discussion, round {n}. Answer the others directly: take on the strongest point against you and press on the "
         "place where you genuinely differ from someone in the room. Say plainly what, if anything, has shifted for you. Do "
         "not repeat yourself and do not simply agree. Under 130 words after the POSITION line.")
REPLY = ("Paige has just spoken to the room (her words are the last entry above). Answer her directly, as yourself, and pick "
         "up anything the others said that bears on it. Under 120 words after the POSITION line.")


async def room(case, work):
    cid = case["id"]
    busy.add(cid)
    emit(cid, type="busy", busy=True)
    try:
        await work()
    finally:
        busy.discard(cid)
        store.save(case)
        emit(cid, type="busy", busy=False)


async def convene(case):
    async def work():
        set_stage(case, 1)
        await everyone(case, "opening", OPENING, search=True)
        set_stage(case, 2)
        for n in range(1, ROUNDS + 1):
            await everyone(case, "round", ROUND.format(n=n), n)
    await room(case, work)
    spawn(journal(case))


async def say(case, text):
    async def work():
        msg = store.add_message(case, "user", "say", text)
        emit(case["id"], type="message", message=msg)
        set_stage(case, 2)
        await everyone(case, "reply", REPLY, search=True)
    await room(case, work)
    spawn(journal(case))


async def argue(case):
    async def work():
        n = max((m["round"] for m in case["messages"]), default=0) + 1
        set_stage(case, 2)
        await everyone(case, "round", ROUND.format(n=n), n)
    await room(case, work)
    spawn(journal(case))



# ---- talking out loud ------------------------------------------------------

async def pick_speakers(case, text):
    """Who answers a spoken remark: anyone she names, otherwise the one or two the chair picks."""
    ids = [m["id"] for m in store.members()]
    low = text.lower()
    if re.search(r"\b(everyone|everybody|all of you|each of you|all four|whole council)\b", low):
        return ids
    named = [i for i in ids if i in low]
    if named:
        return named
    roster = "\n".join(f"- {m['id']}: {m['one_line']}" for m in store.members())
    recent = "\n".join(f"{m['who']}: {m['text'][:240]}" for m in case["messages"][-6:])
    ask = (f"Members:\n{roster}\n\nRecent conversation:\n{recent}\n\nPaige just said aloud: \"{text}\"\n\n"
           "Who should answer, in order? Choose the one or two members whose lens bears most on what she said, and prefer "
           "someone who has not just spoken. Reply ONLY with JSON: {\"speakers\": [\"id\"]}")
    try:
        out = await engine.run("You chair a four-member council and decide who answers next. Reply with JSON only.",
                               ask, model="haiku", timeout=30)
        picked = [i for i in parse_json(out).get("speakers", []) if i in ids][:2]
    except Exception:
        picked = []
    if picked:
        return picked
    spoken = [m["who"] for m in case["messages"] if m["kind"] == "voice"]
    return sorted(ids, key=spoken.count)[:2]


_pending_journal = {}


def journal_later(case, delay=60):
    """Spoken talk moves fast, so the journals are written once it goes quiet."""
    old = _pending_journal.pop(case["id"], None)
    if old:
        old.cancel()

    async def wait():
        await asyncio.sleep(delay)
        _pending_journal.pop(case["id"], None)
        await journal(case)
    _pending_journal[case["id"]] = spawn(wait())


async def voice(case, text):
    async def work():
        msg = store.add_message(case, "user", "say", text)
        emit(case["id"], type="message", message=msg)
        who = await pick_speakers(case, text)
        await everyone(case, "voice", VOICE, who=who, spoken=True)
    await room(case, work)
    journal_later(case)

# ---- the Loom --------------------------------------------------------------

DISTIL = """Read the whole conversation and weave it. Return ONLY a JSON object, no prose around it, in exactly this shape:
{
 "thread": "The Through-Thread: one or two sentences stating what all four agree is actually happening, worded so each would sign it",
 "verdict": "The council's answer to the question as asked, in two or three sentences. Include the dissent if there is one.",
 "agreements": ["up to 4 short points of real agreement"],
 "tensions": ["up to 4 short points still in dispute, naming who holds which side"],
 "shifts": ["who moved during the conversation, and on what; empty list if nobody did"],
 "actions": ["up to 4 concrete next steps or insights Paige could act on"],
 "lexicon": [{"term": "a loaded word actually used in this conversation", "trigger": "why a skeptic tunes out", "grounded": "the grounded scientific or engineering equivalent", "rewrite": "an example sentence using the grounded version", "kind": "translation or new-claim", "category": "Healing & Mind-Body | Physics & Water | Systems & Energy | Other"}],
 "bridge": {"friction": "where the lenses hit a wall", "mistake": "the siloed approach that would waste effort", "test": "the single experiment, measurement or proof point that would satisfy the most rooms at once", "unlocks": ["Scientists: why it satisfies them", "Investors: why", "Practitioners: why"]},
 "balance": 50,
 "balance_note": "one line on where the shared truth sits between Nature and Nurture"
}
"balance" is a number from 0 (entirely Nature: hardwired physical reality) to 100 (entirely Nurture: lived environment, belief, care). At most 5 lexicon entries. Do not add evidence of your own."""


async def distil(case):
    async def work():
        cid = case["id"]
        emit(cid, type="weaving", on=True)
        try:
            prompt = "\n\n".join((case_block(case), transcript(case), "# Your task\n" + DISTIL))
            table = parse_json(await engine.run(store.soul("loom"), prompt))
            table["ts"] = store.now()
            try:
                table["balance"] = max(0, min(100, int(table.get("balance", 50))))
            except (TypeError, ValueError):
                table["balance"] = 50
            case["table"] = table
            case["audiences"] = {}
            if not case.get("local"):
                store.merge_lexicon(case, table.get("lexicon") or [])
            set_stage(case, 4)
            emit(cid, type="table", table=table)
        except Exception as e:
            emit(cid, type="error", error=f"The Loom {e}")
        finally:
            emit(cid, type="weaving", on=False)
    await room(case, work)
    spawn(journal(case))


ROOMS = {
    "scientist": "a Technical Gatekeeper / skeptical Scientist, who cares about mechanism and method",
    "investor": "a Capital Allocator / Investor, who cares about return, repeatability and scale",
    "practitioner": "a Practitioner (nurse, chaplain, grower), who cares about practical results in the real world",
    "novice": "a Curious Novice or a kid, who needs a relatable analogy",
}


async def audience(case, room_id):
    task = f"""Translate what the council found for one specific room: {ROOMS[room_id]}.
Return ONLY a JSON object: {{"cares": "what they care about most, one sentence", "avoid": ["3 to 5 words or phrases to avoid with them"], "proof": "what counts as proof to them", "hook": "a ready-to-use opening pitch of two or three sentences in words that will land with them, faithful to what the council actually concluded"}}"""
    woven = json.dumps(case.get("table") or {}, ensure_ascii=False)
    prompt = "\n\n".join((case_block(case), transcript(case), "# What you wove\n" + woven, "# Your task\n" + task))
    card = parse_json(await engine.run(store.soul("loom"), prompt))
    case["audiences"][room_id] = card
    store.save(case)
    return card


# ---- proof portals -----------------------------------------------------------

async def proof(case, who):
    me = store.member(who)
    task = f"""Paige has pressed "Show me the proof". Step into your own proof environment: {me['habitat']}
Lay out the actual evidence for your position on this question, as it stands at this point in the conversation. Search the web for real sources (up to four searches) and follow the source rules strictly.
Return ONLY a JSON object, no prose around it:
{{"title": "a name for this scene, specific to this topic", "scene": "two sentences setting the scene in your habitat, in your voice", "cards": [{{"label": "SHORT TAG", "claim": "what you are asserting", "evidence": "what the source actually shows, with real numbers only", "source_title": "title of the source", "url": "https://… or empty string if you have none", "strength": "strong | moderate | weak | anecdotal"}}], "missing": "the one piece of evidence that does not exist yet and would matter most"}}
Three or four cards. Be honest about strength: a card with no source is 'anecdotal' at best."""
    prompt = "\n\n".join(p for p in (case_block(case), transcript(case), "# Your turn\n" + task) if p)
    system = panelist_system(who).rsplit("# Format of every statement", 1)[0]
    data = parse_json(await engine.run(system, prompt, search=True))
    for c in data.get("cards", []):
        c["tier"] = store.tier(c["url"]) if c.get("url") else "none"
    data["ts"] = store.now()
    case["proofs"][who] = data
    store.save(case)
    return data


# ---- one-to-one ----------------------------------------------------------------

async def private(case, who, text):
    cid, mid = case["id"], uuid.uuid4().hex[:10]
    thread = case["private"].setdefault(who, [])
    thread.append({"who": "user", "text": text.strip(), "ts": store.now()})
    store.save(case)
    talk = "\n\n".join(f"[{'Paige' if t['who'] == 'user' else 'You'}]\n{t['text']}" for t in thread)
    prompt = "\n\n".join(p for p in (case_block(case), transcript(case), "# Your private conversation with Paige\n" + talk,
                                     "Reply to Paige's last message.") if p)
    emit(cid, type="pstart", id=mid, who=who)
    try:
        reply = await engine.run(panelist_system(who, private=True), prompt, search=True,
                                 on_delta=lambda t: emit(cid, type="pdelta", id=mid, who=who, text=t),
                                 on_reset=lambda: emit(cid, type="preset", id=mid, who=who),
                                 on_status=lambda s: emit(cid, type="pstatus", id=mid, who=who, status=s))
    except Exception as e:
        emit(cid, type="pfailed", id=mid, who=who, error=str(e))
        return
    parsed = store.parse_statement(reply)
    entry = {"who": who, "text": reply.strip(), "sources": parsed["sources"], "ts": store.now()}
    thread.append(entry)
    store.save(case)
    emit(cid, type="pmessage", id=mid, who=who, message=entry)


# ---- memory ----------------------------------------------------------------

JOURNAL = """The session is pausing. Write your private journal entry about this case, in the first person, under 140 words, in exactly this shape:
**Where I stand:** …
**What moved me:** … (or "Nothing yet.")
**Worth keeping:** sources or ideas to carry forward, with links only if they appeared in the conversation
**Still open:** …
Write the entry only."""


async def journal(case):
    """Each panelist records what they said and learned, so they carry it forward."""
    async def one(who):
        mine = case["private"].get(who) or []
        side = "\n\n".join(f"[{'Paige' if t['who'] == 'user' else 'You'}]\n{t['text']}" for t in mine)
        prompt = "\n\n".join(p for p in (case_block(case), transcript(case),
                                         "# Your private conversation with Paige\n" + side if side else "",
                                         "# Your task\n" + JOURNAL) if p)
        system = panelist_system(who).rsplit("# Format of every statement", 1)[0]
        try:
            store.upsert_memory(who, case, await engine.run(system, prompt))
            emit(case["id"], type="remembered", who=who)
        except Exception:
            pass
    await asyncio.gather(*(one(m["id"]) for m in store.members()))
