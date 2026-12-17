"""Runs one council voice as a headless Claude Code call on this machine's plan.

Each call is isolated: no project instructions, no plugins, no tools except
(optionally) web search. Swapping this file for an API-key client is all a
move to Vercel needs.
"""
import asyncio
import json
import os
import shutil
import tempfile
from pathlib import Path

CLAUDE = shutil.which("claude") or "claude"
MODEL = os.environ.get("COUNCIL_MODEL", "sonnet")
WORKDIR = Path(tempfile.gettempdir()) / "council-engine"
_slots = asyncio.Semaphore(6)


class EngineError(RuntimeError):
    pass


def _env():
    # The child must not think it is a sub-session of whatever launched us,
    # but it does need CLAUDE_CONFIG_DIR to find this node's sign-in.
    env = dict(os.environ)
    for k in list(env):
        if k == "CLAUDE_CONFIG_DIR":
            continue
        if k.startswith("CLAUDE_CODE_") or k in ("CLAUDECODE", "CLAUDE_PID", "CLAUDE_EFFORT", "CLAUDE_AGENT_SDK_VERSION"):
            env.pop(k)
    return env


async def run(system, prompt, *, search=False, on_delta=None, on_reset=None, on_status=None, timeout=360, model=None):
    """Returns the final text. Callbacks receive live text as it is written."""
    WORKDIR.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, dir=WORKDIR, encoding="utf-8") as f:
        f.write(system)
        system_file = f.name

    args = [CLAUDE, "-p", "--safe-mode", "--strict-mcp-config", "--no-session-persistence",
            "--system-prompt-file", system_file, "--model", model or MODEL,
            "--output-format", "stream-json", "--verbose", "--include-partial-messages"]
    args += ["--tools", "WebSearch", "--allowedTools", "WebSearch"] if search else ["--tools", ""]

    final, is_error, buf, wrote = None, False, "", False
    async with _slots:
        proc = await asyncio.create_subprocess_exec(
            *args, cwd=WORKDIR, env=_env(), limit=32 * 1024 * 1024,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)

        async def pump():
            nonlocal final, is_error, buf, wrote
            proc.stdin.write(prompt.encode("utf-8"))
            await proc.stdin.drain()
            proc.stdin.close()
            async for raw in proc.stdout:
                try:
                    ev = json.loads(raw)
                except ValueError:
                    continue
                kind = ev.get("type")
                if kind == "stream_event":
                    e = ev.get("event", {})
                    et = e.get("type")
                    if et == "message_start" and wrote:
                        # text before a search is preamble, not the statement
                        buf, wrote = "", False
                        if on_reset:
                            on_reset()
                    elif et == "content_block_start":
                        if e.get("content_block", {}).get("type") in ("tool_use", "server_tool_use") and on_status:
                            on_status("searching")
                    elif et == "content_block_delta":
                        d = e.get("delta", {})
                        if d.get("type") == "text_delta" and d.get("text"):
                            buf += d["text"]
                            wrote = True
                            if on_delta:
                                on_delta(d["text"])
                elif kind == "result":
                    final = ev.get("result")
                    is_error = bool(ev.get("is_error"))
            await proc.wait()

        try:
            await asyncio.wait_for(pump(), timeout)
        except asyncio.TimeoutError:
            proc.kill()
            raise EngineError("took too long and was stopped")
        finally:
            try:
                os.unlink(system_file)
            except OSError:
                pass

    text = (final if isinstance(final, str) and final.strip() else buf).strip()
    if is_error or proc.returncode != 0 or not text:
        err = (await proc.stderr.read()).decode("utf-8", "replace").strip()[-300:]
        raise EngineError(text[:300] or err or "no response")
    return text
