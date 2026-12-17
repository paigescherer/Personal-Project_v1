"""Builds the character brief: one self-contained markdown file describing the
council, for taking into another chat to develop personalities and looks."""
from . import store

INTRO = """# The Council: character brief

This file describes a cast of characters I am developing. Please read it all, then help me go deeper on who they are and what they look like. Suggested prompts are at the end.

## What the project is

The Cross-Disciplinary Translation Engine is a think tank I can sit down with. I pose a question, and a standing council of four characters each forms a view alone, argues it out with the others, and keeps talking with me for as long as I like. A fifth character, the Loom, never argues: it listens and states what all four actually agree on, what they still dispute, and the one test that would settle the most.

The point is translation. Real science that uses words like *frequency*, *energy* or *miracle* gets dismissed by skeptics, and lived human experience gets dismissed by labs. Each council member stands for a different way of knowing, placed somewhere between **Nature** (hardwired physical reality) and **Nurture** (lived environment, belief and care). They are meant to disagree honestly and never to merge into one voice.

## How a character is defined

Each character has two files:

- A **soul file**, which is fixed. It always has the same eight sections: who they are, what they believe, what counts as proof to them, how they talk, their blind spots, what would change their mind, what they never do, and who they clash with.
- A **journal**, which grows. After every conversation the character writes what they said, what moved them and what is still open, and they carry it into the next question. Their views drift slowly over time and never lurch.

The blind spots and the clashes are deliberate. They are what make the council feel like four minds.

## Where this is going

The next version is a place you enter, more game than website: a council chamber with the characters present as avatars or sprites, each with a voice, where you sit down at the table, talk to them aloud, and can review, add or bench members. So each character needs a look, a voice, a posture, a way of moving and a personal space.

## The world they live in

One room that changes its light: a cross between a 19th-century astronomical observatory, a quiet philosophical library and a minimalist frontier research lab.

- **Materials:** matte charcoal and indigo glass, hairline brass or brushed-steel edges, indirect light like candlelight, instrument backlighting or starlight through a dome. Faint drafting lines in the background: concentric circles, degree ticks, contour lines.
- **Type:** a literary serif for names, a clean sans for speech, small monospace labels like museum plaques.
- **Each character has:** an origin (their alcove in the room), a relic (one object, drawn in thin single-colour line art), an accent colour, and a "proof habitat" you can step into.
- **The four qualities everything is judged by:** unhurried, even-handed (no character looks smarter or more dominant than another), porous (every edge invites you deeper), grounded (crisp and architectural, never space-nebula or crystal-shop).

---

## The characters as they stand

These are first drafts. Everything below is open to change.
"""

OUTRO = """---

## What I would like help with

Pick any of these, or ask me questions first.

1. **Deepen one character.** Interview me about them, then propose a fuller backstory: where they grew up, what they lost, what they are proud of, a formative failure, a habit, a phrase they overuse. Keep it consistent with their soul file.
2. **Sharpen the differences.** The four currently agree with each other too quickly. For each one, suggest convictions they would hold even when the other three push back, and topics where they would refuse to concede.
3. **Envision the look.** For each character describe age, build, face, hair, clothing, posture, hands, how they sit at a table and what they do while listening. Tie it to their origin, relic and accent colour, and keep all four equally dignified.
4. **Write image prompts.** Give me prompts for a consistent set of portraits or game sprites in one art style that suits the room described above, plus an idle pose, a speaking pose and a "conceding a point" pose for each.
5. **Give them voices.** Describe how each one sounds: pitch, pace, accent, warmth, verbal tics. I will use this to choose text-to-speech voices.
6. **Give them real names.** They currently have titles only. Suggest names that fit without tying any of them to a single culture or religion in a way that would feel like a stereotype.
7. **Propose new members.** Suggest two or three additional council members who would bring a way of knowing the current four lack, each written in the same eight-section soul file format so I can add them directly.
8. **Design their spaces.** Describe each character's alcove and proof habitat as a place you could walk into.

When you write or revise a soul file, keep the eight section headings exactly as they are, so I can drop it straight into the project.
"""


def build():
    out = [INTRO]
    for m in store.members():
        out.append(f"""### {m['name']}

| | |
|---|---|
| Origin | {m['origin'].title()} |
| Lens | {m['lens'].title()} |
| Kind of proof | {m['proof'].capitalize()} |
| Relic | {m['relic']} |
| Accent colour | `{m['accent']}` |
| Proof habitat | {m['habitat']} |
| In one line | {m['one_line'].capitalize()} |

**Soul file**

{_body(store.soul(m['id']))}
""")
    loom = store.panel()["loom"]
    out.append(f"""### {loom['name']}

| | |
|---|---|
| Origin | {loom['origin'].title()} |
| Lens | None. The Loom takes no side. |
| Accent colour | `{loom['accent']}` |

**Soul file**

{_body(store.soul('loom'))}
""")
    out.append(OUTRO)
    return "\n".join(out)


def _body(soul):
    # drop the title line and push headings down so they nest under the character
    lines = [l for l in soul.strip().splitlines() if not l.startswith("# ")]
    return "\n".join("##" + l if l.startswith("## ") else l for l in lines).strip()
