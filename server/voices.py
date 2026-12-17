"""Turns a panelist's words into audio with ElevenLabs, when a key is present.
Without one the page falls back to the browser's own voice."""
import os

import httpx

from . import store

API = "https://api.elevenlabs.io/v1"
MODEL = os.environ.get("ELEVENLABS_MODEL", "eleven_flash_v2_5")
# first names of stock voices to try for each member, in order
PREFER = {
    "archivist": ["Daniel", "George", "Bill", "Brian"],
    "alchemist": ["Charlie", "Will", "Liam", "Chris", "Eric"],
    "keeper": ["Lily", "Matilda", "Alice", "Charlotte"],
    "cartographer": ["Sarah", "Jessica", "Laura", "River", "Aria"],
}
_assigned = {}


class Unavailable(RuntimeError):
    pass


def _key():
    return os.environ.get("ELEVENLABS_API_KEY", "")


def available():
    return bool(_key())


async def _assign(client):
    r = await client.get(f"{API}/voices", headers={"xi-api-key": _key()})
    if r.status_code != 200:
        raise Unavailable(f"The voice service refused the key ({r.status_code})")
    stock = [(v["name"], v["voice_id"]) for v in r.json().get("voices", [])]
    if not stock:
        raise Unavailable("The voice service has no voices on this account")
    taken = set()
    for i, m in enumerate(store.members()):
        vid = m.get("voice_id")
        if not vid:
            for want in PREFER.get(m["id"], []):
                vid = next((v for n, v in stock if n.split()[0] == want and v not in taken), None)
                if vid:
                    break
        if not vid:
            free = [v for _, v in stock if v not in taken] or [v for _, v in stock]
            vid = free[i % len(free)]
        taken.add(vid)
        _assigned[m["id"]] = vid


async def synth(who, text):
    if not available():
        raise Unavailable("No voice key is set")
    async with httpx.AsyncClient(timeout=30) as client:
        if who not in _assigned:
            await _assign(client)
        r = await client.post(f"{API}/text-to-speech/{_assigned[who]}", params={"output_format": "mp3_44100_128"},
                              headers={"xi-api-key": _key()}, json={"text": text, "model_id": MODEL})
    if r.status_code != 200:
        raise Unavailable(f"The voice service could not speak ({r.status_code})")
    return r.content
