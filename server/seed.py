"""Seeds the flagship example from the original brief so the room is never empty.
Its words are the brief's own, not generated; talking in it continues it live."""
from . import store

QUESTION = ("Instantaneous Healing & Radical Remission: when a person recovers suddenly and against the odds, "
            "what is actually happening?")

OPENINGS = {
    "archivist": ("Rule out the ordinary explanations before invoking fields or miracles.",
                  "Calling it 'instantaneous' usually ignores years of silent immune activity or an initial misdiagnosis. "
                  "Before we invoke quantum fields or miracles, we have to rule out regression to the mean, spontaneous "
                  "mutation loss, and the documented ceiling of the placebo effect."),
    "alchemist": ("A shift out of chronic stress changes measurable biology faster than linear models predict.",
                  "When a person shifts from chronic survival stress into elevated emotion and physiological coherence, "
                  "they stop signaling stress genes. We are observing rapid shifts in autonomic regulation, HRV, and "
                  "neurochemistry that happen far faster than classical linear biology predicted."),
    "keeper": ("Healing arrives at the moment of surrender, and that doorway is inner and relational.",
               "Across every spiritual tradition, healing arrives in the moment of total surrender—when the ego stops "
               "trying to force an outcome. You can measure the blood work afterward, but the doorway itself is "
               "relational, inner, and beyond what a petri dish can capture."),
    "cartographer": ("Bodies are complex systems that sit still and then tip.",
                     "Complex biological systems don't always change linearly; they hit tipping points. Just like water "
                     "suddenly freezes at 0°C after gradually losing heat, a human body can look 'stuck' until one final "
                     "internal shift tips the entire system into a new equilibrium."),
}

TABLE = {
    "thread": ("All four lenses agree that human biology is capable of rapid, non-linear shifts—and that a radical change "
               "in internal state (moving from chronic fear/stress to safety/surrender) frequently precedes the physical "
               "turning point, even though they disagree on whether the mechanism is divine, neurochemical, or systemic."),
    "verdict": "",
    "agreements": ["Human biology is capable of rapid, non-linear shifts.",
                   "A radical change in internal state frequently precedes the physical turning point."],
    "tensions": ["Whether the mechanism is divine (Keeper), neurochemical (Alchemist) or systemic (Cartographer).",
                 "Whether the cases survive ordinary explanations such as misdiagnosis and regression to the mean (Archivist)."],
    "shifts": [],
    "actions": [],
    "lexicon": [],
    "bridge": {
        "friction": "Mystics point to inner surrender; Clinicians demand immune biomarkers; Investors need repeatable, scalable interventions.",
        "mistake": "Running blood tests only after the fact (misses the mental shift) OR collecting only anecdotal stories (immediately rejected by science).",
        "test": ("A longitudinal, real-time autonomic & biomarker study tracking patients during deep meditative/prayer "
                 "states using continuous HRV, EEG coherence, and inflammatory gene expression (cytokines) simultaneously."),
        "unlocks": ["Scientists: mechanism measured as it happens", "Investors: a repeatable, scalable protocol",
                    "Practitioners & Patients: the inner shift is taken seriously"],
    },
    "balance": 55,
    "balance_note": "An inner, lived shift (Nurture) appears to precede a hardwired biological one (Nature).",
}


def ensure():
    if store.all_cases():
        return
    case = store.new_case(QUESTION)
    case.update(id="example-instantaneous-healing", title="Instantaneous Healing & Radical Remission", seeded=True)
    for who, (position, text) in OPENINGS.items():
        store.add_message(case, who, "opening", f"POSITION: {position}\n\n{text}")
    case["table"] = dict(TABLE, ts=store.now())
    store.save(case)
