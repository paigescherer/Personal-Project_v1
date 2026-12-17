"""Web server for the council chamber. Run with ./run.sh (binds 0.0.0.0:7105)."""
import asyncio
import json

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import brief, council, seed, store, voices

app = FastAPI(title="Cross-Disciplinary Translation Engine")
WEB = store.ROOT / "web"
MAX_UPLOAD = 25 * 1024 * 1024

seed.ensure()


class Say(BaseModel):
    text: str


def case_or_404(case_id):
    case = store.get(case_id)
    if not case:
        raise HTTPException(404, "No such case")
    return case


def room_free(case):
    if case["id"] in council.busy:
        raise HTTPException(409, "The council is still speaking")
    if not any(m["who"] != "user" for m in case["messages"]) and not case.get("seeded"):
        raise HTTPException(409, "The council has not spoken yet")


def summary(c):
    return {"id": c["id"], "title": c["title"], "created": c["created"], "local": c.get("local", False),
            "woven": bool(c.get("table")), "example": c.get("seeded", False)}


@app.get("/api/panel")
def get_panel():
    p = store.panel()
    for m in p["members"]:
        m["soul"] = store.soul(m["id"])
        m["memory"] = "\n\n".join(t for t in (store.memory(m["id"]), store.memory(m["id"], True)) if t.strip())
    p["loom"]["soul"] = store.soul("loom")
    p["policy"] = store.policy()
    return p


@app.get("/api/lexicon")
def get_lexicon():
    return store.lexicon()


@app.get("/api/cases")
def list_cases():
    return [summary(c) for c in store.all_cases()]


@app.post("/api/cases")
async def create_case(question: str = Form(...), local: bool = Form(False), files: list[UploadFile] = File(default=[])):
    if not question.strip():
        raise HTTPException(400, "Ask a question first")
    case = store.new_case(question, local)
    for f in files:
        data = await f.read()
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, f"{f.filename} is larger than 25 MB")
        if data:
            store.attach(case, f.filename or "file", data)
    store.save(case)
    council.spawn(council.convene(case))
    return case


@app.get("/api/cases/{case_id}")
def get_case(case_id: str):
    return case_or_404(case_id)


@app.get("/api/cases/{case_id}/events")
async def events(case_id: str):
    case = case_or_404(case_id)
    q = asyncio.Queue()
    council.subscribers.setdefault(case_id, set()).add(q)

    async def stream():
        try:
            sync = {"type": "sync", "case": case, "busy": case_id in council.busy,
                    "live": list(council.live.get(case_id, {}).values())}
            yield f"data: {json.dumps(sync, ensure_ascii=False)}\n\n"
            while True:
                try:
                    ev = await asyncio.wait_for(q.get(), 20)
                    yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            council.subscribers.get(case_id, set()).discard(q)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/cases/{case_id}/say")
async def say(case_id: str, body: Say):
    case = case_or_404(case_id)
    room_free(case)
    if not body.text.strip():
        raise HTTPException(400, "Say something first")
    council.spawn(council.say(case, body.text))
    return {"ok": True}


@app.post("/api/cases/{case_id}/voice")
async def voice(case_id: str, body: Say):
    case = case_or_404(case_id)
    room_free(case)
    if not body.text.strip():
        raise HTTPException(400, "Nothing was heard")
    council.spawn(council.voice(case, body.text))
    return {"ok": True}


class Speak(BaseModel):
    who: str
    text: str


@app.get("/api/voice")
def voice_config():
    return {"service": voices.available()}


@app.post("/api/speak")
async def speak(body: Speak):
    try:
        audio = await voices.synth(body.who, body.text[:1500])
    except voices.Unavailable as e:
        raise HTTPException(503, str(e))
    return Response(audio, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


@app.post("/api/cases/{case_id}/argue")
async def argue(case_id: str):
    case = case_or_404(case_id)
    room_free(case)
    council.spawn(council.argue(case))
    return {"ok": True}


@app.post("/api/cases/{case_id}/distil")
async def distil(case_id: str):
    case = case_or_404(case_id)
    room_free(case)
    council.spawn(council.distil(case))
    return {"ok": True}


@app.post("/api/cases/{case_id}/stage/{stage}")
def stage(case_id: str, stage: int):
    case = case_or_404(case_id)
    if case_id not in council.busy and 1 <= stage <= 4:
        case["stage"] = stage
    return {"ok": True}


@app.post("/api/cases/{case_id}/private/{who}")
async def private(case_id: str, who: str, body: Say):
    case = case_or_404(case_id)
    if who not in {m["id"] for m in store.members()} or not body.text.strip():
        raise HTTPException(400, "Nothing to send")
    council.spawn(council.private(case, who, body.text))
    return {"ok": True}


@app.post("/api/cases/{case_id}/proof/{who}")
async def proof(case_id: str, who: str):
    case = case_or_404(case_id)
    if who not in {m["id"] for m in store.members()}:
        raise HTTPException(404, "No such panelist")
    try:
        return await council.proof(case, who)
    except Exception as e:
        raise HTTPException(502, f"{store.member(who)['name']} {e}")


@app.post("/api/cases/{case_id}/audience/{room}")
async def audience(case_id: str, room: str):
    case = case_or_404(case_id)
    if room not in council.ROOMS:
        raise HTTPException(404, "No such room")
    if not case.get("table"):
        raise HTTPException(409, "Bring the conversation to the table first")
    if room in case["audiences"]:
        return case["audiences"][room]
    try:
        return await council.audience(case, room)
    except Exception as e:
        raise HTTPException(502, f"The Loom {e}")


@app.get("/api/character-brief.md")
def character_brief():
    return Response(brief.build(), media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="council-character-brief.md"'})


@app.get("/")
def index():
    return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-store"})


app.mount("/", StaticFiles(directory=WEB), name="web")
