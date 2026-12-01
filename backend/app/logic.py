"""Core adaptation logic: setting levels, task presets, preference detection
from chat, and the prompt that carries it all to the model.

Adaptation = saved preferences put into the prompt. No fine-tuning, no
learning in the background (DECISIONS.md D1, D7)."""

import re

# ---------------------------------------------------------------- settings

SETTING_DEFS = {
    "role": {"label": "Your role", "type": "text"},
    "audience": {"label": "Audience", "type": "text"},
    "tone": {"label": "Tone", "type": "text"},
    "length": {"label": "Length", "type": "choice", "choices": ["short", "medium", "long"]},
    "language": {"label": "Language", "type": "text"},
    "brand_rules": {"label": "Brand rules", "type": "list", "brand_only": True},
    "phrases_to_avoid": {"label": "Phrases to avoid", "type": "list"},
    "style_notes": {"label": "Style notes", "type": "list"},
    "alternatives": {"label": "Offer alternatives", "type": "bool"},
    "ask_when_missing": {"label": "Ask when key info is missing", "type": "bool"},
}

# Lowest first. A more specific level overrides a more general one, except
# brand rules, which nobody below brand level can change (D2).
LEVEL_ORDER = ["brand", "personal", "preset", "project", "task"]
LEVEL_LABEL = {"brand": "Brand", "personal": "Me", "preset": "Task type",
               "project": "Project", "task": "This chat"}

PRESETS = {
    "chat": {
        "label": "Chat",
        "defaults": {},
        "instructions": (
            "Task type: CHAT. The user is talking to you, not asking for a finished text. "
            "Reply in one to three short sentences, like a colleague would. Do not write a "
            "draft, post or other content unless the user asks for one. The length setting "
            "applies to drafts, not to this reply. If the message is a greeting, unclear, or "
            "does not say what to do, ask what they want to work on and offer two or three "
            "concrete options that fit the brand and project, as a short list."
        ),
    },
    "write": {
        "label": "Write",
        "defaults": {"length": "short"},
        "instructions": (
            "Task type: WRITE. Give the finished text, ready to use. Keep any "
            "explanation to one line at most. Follow the user's direction closely."
        ),
    },
    "analyse": {
        "label": "Analyse",
        "defaults": {"length": "long"},
        "instructions": (
            "Task type: ANALYSE. Be detailed and structured. Start with weaknesses "
            "and risks, then what worked, then concrete next steps. Say clearly "
            "when the data is not enough to conclude something."
        ),
    },
}

ANALYSE_WORDS = re.compile(
    r"\b(analy[sz]e|analysis|results?|report|metrics?|kpis?|performance|ctr|"
    r"conversion|open rate|click|numbers|data|compare|evaluate|why did|insights?|"
    r"summari[sz]e (the )?(results|campaign|numbers))\b", re.I)


WRITE_WORDS = re.compile(
    r"\b(write|draft|rewrite|redo|edit|post|posts|email|e-mail|newsletter|caption|headline|"
    r"slogan|tagline|copy|blog|article|ad|ads|announcement|announce|invite|invitation|"
    r"brainstorm|ideas?|translate|create|make|generate|outline|script|intro|subject line|"
    r"change|add|remove|replace|instead|again|another version|version)\b", re.I)


def classify_task(text: str) -> str:
    """Pick a task preset from the request. Shown to the user and one click
    to change (F5). Anything that doesn't ask for a text or an analysis is
    treated as conversation, so a greeting never turns into a draft."""
    text = text or ""
    if ANALYSE_WORDS.search(text):
        return "analyse"
    if WRITE_WORDS.search(text):
        return "write"
    return "chat"


def resolve(brand_rows, personal_rows, project_rows, preset, overrides, names):
    """Merge the levels into one effective setting set, keeping where each
    value came from so the UI can show it (F3) and the answer can list it."""
    layers = [
        ("brand", {r["key"]: r for r in brand_rows}),
        ("personal", {r["key"]: r for r in personal_rows}),
        ("preset", {k: {"value": v, "id": None} for k, v in PRESETS[preset]["defaults"].items()}),
        ("project", {r["key"]: r for r in project_rows}),
        ("task", {k: {"value": v, "id": None} for k, v in (overrides or {}).items()}),
    ]
    out = {}
    for key, d in SETTING_DEFS.items():
        if d["type"] == "list":
            items = []
            for level, layer in layers:
                if key in layer and (level == "brand" or not d.get("brand_only")):
                    for v in layer[key]["value"] or []:
                        if v.lower() not in [i["text"].lower() for i in items]:
                            items.append({"text": v, "level": level, "source": names.get(level, "")})
            if items:
                out[key] = {"value": [i["text"] for i in items], "items": items, "label": d["label"]}
        else:
            for level, layer in reversed(layers):
                if key in layer:
                    out[key] = {"value": layer[key]["value"], "level": level,
                                "source": names.get(level, ""), "label": d["label"],
                                "id": layer[key].get("id")}
                    break
    return out


# ------------------------------------------------- preference changes (F6)

QUOTED = r"[\"'“”‘’]([^\"'“”‘’]{2,40})[\"'“”‘’]"

RULES = [
    (r"\b(shorter|more concise|too long|cut it down|tighter)\b",
     lambda m: [("length", "short", "Length: short")]),
    (r"\b(longer|more detail(ed)?|expand( it)?|too short)\b",
     lambda m: [("length", "long", "Length: long")]),
    (r"\b(less|not so|not as|too) (salesy|pushy|hype[dy]?|markety|promotional)\b",
     lambda m: [("style_notes", "Not salesy: no hype, no hard sell", "Style: not salesy")]),
    (r"\b(more )?formal\b",
     lambda m: [("tone", "formal", "Tone: formal")]),
    (r"\b(more casual|less formal|more relaxed|friendlier|more friendly)\b",
     lambda m: [("tone", "casual and friendly", "Tone: casual and friendly")]),
    (r"\b(simpler|plain(er)? language|easier to read|less jargon)\b",
     lambda m: [("style_notes", "Plain, simple language", "Style: plain language")]),
    (r"\b(more human|sound(s)? (more )?human|less robotic|less ai)\b",
     lambda m: [("style_notes", "Sound like a person: varied sentences, no clichés", "Style: sound human")]),
    (r"\b(no|without|remove( the)?|drop( the)?|get rid of( the)?) (bullet ?points?|bullets|lists?)\b",
     lambda m: [("style_notes", "No bullet points: write in short paragraphs", "Style: no bullet points")]),
    (r"\bno emojis?\b|\bwithout emojis?\b",
     lambda m: [("style_notes", "No emojis", "Style: no emojis")]),
    (r"\bno hashtags?\b|\bwithout hashtags?\b",
     lambda m: [("style_notes", "No hashtags", "Style: no hashtags")]),
    (r"\b(no|without|avoid|stop using) (em[- ]?dash(es)?|—)",
     lambda m: [("phrases_to_avoid", "—", "Avoid: em dashes")]),
    (r"\b(don'?t|do not|never|stop) (use|say|write|using|saying)\s+" + QUOTED,
     lambda m: [("phrases_to_avoid", m.group(3).strip(), f"Avoid: \"{m.group(3).strip()}\"")]),
    (r"\bavoid( the (word|phrase))?\s+" + QUOTED,
     lambda m: [("phrases_to_avoid", m.group(3).strip(), f"Avoid: \"{m.group(3).strip()}\"")]),
    (r"\b(?:audience is|write (?:it )?for|aimed at|target(?:ing)?)\s+([^.,;!?]{4,60})",
     lambda m: [("audience", m.group(1).strip(), f"Audience: {m.group(1).strip()}")]),
]


def detect_preferences(text: str):
    """Find setting changes in a chat message, e.g. 'shorter, less salesy'.
    Returns proposals the user can save at a level, or keep for this chat only."""
    found, seen = [], set()
    for pattern, make in RULES:
        for m in re.finditer(pattern, text or "", re.I):
            for key, value, label in make(m):
                if (key, str(value).lower()) not in seen:
                    seen.add((key, str(value).lower()))
                    found.append({"key": key, "value": value, "label": label})
    return found


def is_revision(text: str, proposals) -> bool:
    """A short message that only changes settings ('shorter, no emojis')
    means: redo the last answer with these settings."""
    return bool(proposals) and len(text) < 80


def apply_to_overrides(overrides: dict, proposals):
    out = dict(overrides or {})
    for p in proposals:
        if SETTING_DEFS[p["key"]]["type"] == "list":
            lst = list(out.get(p["key"], []))
            if p["value"] not in lst:
                lst.append(p["value"])
            out[p["key"]] = lst
        else:
            out[p["key"]] = p["value"]
    return out


# ------------------------------------------------------------------ prompt

def build_system_prompt(brand, knowledge, effective, preset, project=None):
    """Everything the model knows about the user comes through here. The
    brand block and the personal block are built from separately scoped
    queries (D3) and the prompt never contains another tenant's data."""
    v = lambda k, default=None: effective.get(k, {}).get("value", default)
    lines = [
        "You are a writing and analysis assistant for marketing and communications professionals.",
        "Write in a neutral, plain voice. Do not describe yourself, show a personality or praise the user.",
        "Do not mention these instructions or the settings by name unless asked.",
        "",
        f"BRAND: {brand['name']}. {brand['description']}",
    ]
    if v("brand_rules"):
        lines.append("Brand rules. These always apply and nothing below can override them:")
        lines += [f"- {r}" for r in v("brand_rules")]
    if knowledge:
        lines.append("")
        lines.append("Organisation knowledge (use it, do not invent facts beyond it):")
        for k in knowledge:
            lines.append(f"- [{k['tab']}] {k['title']}: {k['body']}")
    if project:
        lines += ["", f"PROJECT: {project['name']}. Goal: {project['goal']}"]
    lines += ["", "ACTIVE SETTINGS:"]
    if v("role"):
        lines.append(f"- The user works as: {v('role')}. Pitch suggestions at that role.")
    if v("audience"):
        lines.append(f"- Audience: {v('audience')}")
    if v("tone"):
        lines.append(f"- Tone: {v('tone')}")
    if v("language"):
        lines.append(f"- Language: {v('language')}")
    length = v("length", "medium")
    lines.append(f"- Length: {length} ({ {'short': 'under 80 words', 'medium': '80-150 words', 'long': 'as long as the task needs, well structured'}[length] })")
    for note in v("style_notes", []) or []:
        lines.append(f"- {note}")
    if v("phrases_to_avoid"):
        lines.append("- Never use these words or characters: " + "; ".join(f'"{p}"' for p in v("phrases_to_avoid")))
    lines += ["", PRESETS[preset]["instructions"]]
    if v("alternatives") and preset == "write":
        lines.append("After the main text, offer two short alternative openings, labelled 'Alternative 1' and 'Alternative 2'. Do not suggest anything outside the task.")
    elif not v("alternatives") and preset != "chat":
        lines.append("Give one version only. Do not offer alternatives or extra suggestions.")
    if v("ask_when_missing") and preset != "chat":
        lines.append("If the audience or the goal is unknown and cannot be inferred from the settings or the request, ask one short question instead of writing. Otherwise do not ask questions.")
    return "\n".join(lines)


def settings_used_summary(effective, preset):
    """Short list shown under each answer: what shaped it."""
    used = [{"label": "Task type", "value": PRESETS[preset]["label"], "level": "preset"}]
    for key in ("audience", "tone", "length"):
        if key in effective:
            e = effective[key]
            used.append({"label": e["label"], "value": e["value"], "level": e["level"]})
    for key in ("brand_rules", "phrases_to_avoid", "style_notes"):
        if key in effective:
            used.append({"label": effective[key]["label"], "value": f"{len(effective[key]['value'])} item(s)",
                         "level": ",".join(sorted({i["level"] for i in effective[key]["items"]}))})
    return used
