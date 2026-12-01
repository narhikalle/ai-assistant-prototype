"""Model providers. LLM_PROVIDER=vertex uses Gemini on Vertex AI in an EU
region (data stays in Europe, D4). LLM_PROVIDER=mock (the default) needs no
key: it builds answers from the same settings with templates, so the whole
adaptation flow can be demoed offline. The mock is clearly labelled in the UI."""

import json
import os
import re

from .logic import build_system_prompt

EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")


class MockProvider:
    name = "mock"
    label = "Mock model (no API key)"

    # ---- chat
    def generate(self, ctx, history):
        system = build_system_prompt(ctx["brand"], ctx["knowledge"], ctx["effective"], ctx["preset"], ctx["project"])
        eff = ctx["effective"]
        v = lambda k, d=None: eff.get(k, {}).get("value", d)
        request = ctx["request"]
        if ctx["preset"] != "chat" and v("ask_when_missing") and not v("audience") and not ctx["project"]:
            return ("Who is this for? Tell me the audience (for example regular customers or "
                    "local families) and I'll write it."), system
        if ctx["preset"] == "chat":
            text = self._chat(ctx, v)
        elif ctx["preset"] == "analyse":
            text = self._analyse(ctx, v)
        elif re.search(r"\b(brainstorm|ideas?)\b", request, re.I):
            text = self._ideas(ctx, v)
        else:
            text = self._write(ctx, v)
        return self._clean(text, v), system

    def _topic(self, request):
        t = re.sub(r"^(please )?(can you |could you )?(write|draft|create|make)( me)?( a| an)?"
                   r"( short| quick)?( linkedin| social media| newsletter| email| blog)?"
                   r"( post| intro| text| copy| update| message)?( about| on| for| announcing| inviting (people|everyone|customers) to)?\s*",
                   "", request.strip(), flags=re.I)
        t = t.rstrip(".!?")
        return t or "our news"

    def _fact(self, ctx):
        for k in ctx["knowledge"]:
            if k["tab"] == "Products and Services":
                return k["body"].split(". ")[0].rstrip(".") + "."
        return ""

    def _write(self, ctx, v):
        brand = ctx["brand"]["name"]
        topic = self._topic(ctx["request"])
        tone = (v("tone") or "").lower()
        notes = " ".join(v("style_notes", []) or []).lower()
        salesy = "not salesy" not in notes
        audience = v("audience")
        if audience and audience.split()[0] in ("Heads", "Buyers", "Managers", "People", "Marketing", "Finance", "Local", "Regular", "Families", "Students"):
            audience = audience[0].lower() + audience[1:]
        goal = ctx["project"]["goal"] if ctx["project"] else ""
        if "formal" in tone and "less formal" not in tone:
            hook = f"{brand} is pleased to share an update: {topic}."
        elif "casual" in tone or "humour" in tone:
            hook = f"Quick one from the {brand} team: {topic}."
        elif salesy:
            hook = f"🚀 Big news — {topic}!"
        else:
            hook = f"New from {brand}: {topic}."
        parts = [hook, self._fact(ctx)]
        if salesy:
            parts.append("We are excited to bring you something truly revolutionary. It's a game-changer.")
        if audience:
            parts.append(f"It's built for {audience}, who need answers they can act on."
                         if "formal" not in tone else f"It is designed for {audience}.")
        parts.append("Don't miss out — sign up today!" if salesy else
                     ("Details and registration are on our website." if goal else "More on our website."))
        length = v("length", "medium")
        keep = {"short": 3, "medium": 5, "long": 7}[length]
        if length == "long":
            parts.insert(-1, "Teams that try it usually see the difference within the first month.")
            parts.insert(-1, "Questions? Message us and a specialist will answer.")
        body = " ".join(p for p in parts[:keep - 1] + parts[-1:] if p)
        # Event details as a short list, unless the user asked for no bullet points
        if ctx["project"] and "no bullet points" not in notes:
            for k in ctx["knowledge"]:
                if k["title"].lower() == ctx["project"]["name"].lower():
                    items = [x.strip().rstrip(".") for x in re.split(r",| and |\. ", k["body"]) if x.strip()]
                    body += "\n\n" + "\n".join(f"- {x[0].upper() + x[1:]}" for x in items[:5])
                    break
        if "no hashtags" not in notes:
            body += f"\n\n#{brand.replace(' ', '')} #Marketing"
        if v("alternatives"):
            body += ("\n\n---\n**Alternative 1:** " + f"Short on time? Here is {topic} in brief."
                     + "\n**Alternative 2:** " + f"{brand} update: {topic}.")
        return body

    def _chat(self, ctx, v):
        where = ctx["project"]["name"] if ctx["project"] else ctx["brand"]["name"]
        return (f"Hi. What would you like to work on for {where}? For example:\n"
                "- Draft a LinkedIn post\n- Brainstorm content ideas\n- Analyse campaign results")

    def _ideas(self, ctx, v):
        n = {"short": 3, "medium": 5, "long": 8}[v("length", "medium")]
        topic = self._topic(ctx["request"])
        aud = v("audience") or "your audience"
        pool = [f"Customer story: one {aud.split(' at ')[0].lower()} explains {topic} in 60 seconds",
                f"Myth vs fact post about {topic}",
                f"Short poll: what is the hardest part of {topic}?",
                "Behind the scenes with the product team",
                "Checklist carousel: five questions to ask before you buy",
                "Short video: meet the people behind the counter",
                "Numbers post: one chart, one sentence",
                "FAQ thread answering the three most common sales questions"]
        return "\n".join(f"{i + 1}. {p}" for i, p in enumerate(pool[:n]))

    def _analyse(self, ctx, v):
        nums = [n.strip() for n in re.findall(r"\d+(?:[.,]\d+)?\s?%?", ctx["request"])]
        aud = v("audience") or "the audience"
        weak = [f"The numbers given ({', '.join(nums[:4]) if nums else 'none in the request'}) are not enough to separate channel effects from timing.",
                "Registrations without attendance figures can hide a drop-off between sign-up and the event.",
                "No comparison period is given, so it is unclear whether results are above normal."]
        worked = [f"The message reached the intended audience ({aud}), which matches the project goal.",
                  "LinkedIn and partner channels produced most of the traffic."]
        nxt = ["Add attendance and pipeline numbers before the leadership review.",
               "Compare against the same period last year.",
               "Test one change at a time in the next send (subject line first)."]
        length = v("length", "long")
        k = 1 if length == "short" else (2 if length == "medium" else 3)
        out = "**Weaknesses and risks**\n" + "\n".join(f"- {w}" for w in weak[:k])
        out += "\n\n**What worked**\n" + "\n".join(f"- {w}" for w in worked[:max(1, k - 1)])
        out += "\n\n**Next steps**\n" + "\n".join(f"- {w}" for w in nxt[:k])
        return out

    def _clean(self, text, v):
        notes = " ".join(v("style_notes", []) or []).lower()
        if "no emojis" in notes or "not salesy" in notes:
            text = EMOJI.sub("", text).replace("  ", " ")
        for phrase in v("phrases_to_avoid", []) or []:
            if phrase == "—":
                text = text.replace(" — ", ", ").replace("—", ", ")
                continue
            # drop whole sentences that contain an avoided phrase
            sentences = re.split(r"(?<=[.!?])\s+", text)
            text = " ".join(s for s in sentences if phrase.lower() not in s.lower()) if any(
                phrase.lower() in s.lower() for s in sentences) else text
        return text.strip()

    # ---- revise a selected part (F11)
    def rewrite_span(self, ctx, full_text, selected, instruction):
        ins = instruction.lower()
        s = selected
        if re.search(r"short|concise|cut", ins):
            words = s.split()
            s = " ".join(words[: max(3, len(words) // 2)]).rstrip(",;:") + "."
        if re.search(r"salesy|hype|calm", ins):
            s = EMOJI.sub("", s).replace("!", ".")
            s = re.sub(r"\b(big news|game-changer|truly|amazing|don't miss out)\b,?\s*", "", s, flags=re.I).strip()
        if "formal" in ins and "less" not in ins:
            s = EMOJI.sub("", s).replace("!", ".").replace("Big news", "An update").strip()
            s = re.sub(r"New from ([^:]+): (.*)", r"\1 is pleased to announce \2", s)
            for a, b in (("it's", "it is"), ("don't", "do not"), ("we're", "we are"), ("here's", "here is"), ("Quick one", "An update")):
                s = re.sub(a, b, s, flags=re.I)
        if re.search(r"casual|friend|relax", ins):
            s = s.replace("is pleased to share", "has").replace("It is designed", "It's made")
        if s == selected:
            s = selected + " (mock model has no rule for this instruction; real rewrites need Vertex AI)"
        return s

    # ---- guided setup from example texts (F7)
    def extract_style(self, examples):
        text = "\n".join(examples)
        sentences = [x for x in re.split(r"[.!?]+", text) if x.strip()]
        words = len(text.split())
        avg = words / max(1, len(sentences))
        out = {"length": "short" if words / max(1, len(examples)) < 70 else ("medium" if words / max(1, len(examples)) < 160 else "long")}
        if text.count("!") > len(examples):
            out["tone"] = "energetic and upbeat"
        elif avg > 20:
            out["tone"] = "formal and thorough"
        else:
            out["tone"] = "plain and direct"
        notes = []
        if not EMOJI.search(text):
            notes.append("No emojis")
        if "#" not in text:
            notes.append("No hashtags")
        if notes:
            out["style_notes"] = notes
        return out

    def extract_preferences(self, text):
        return []


class VertexProvider(MockProvider):
    """Gemini via Vertex AI. Needs GOOGLE_CLOUD_PROJECT and Application
    Default Credentials (gcloud auth application-default login, or a service
    account). Region defaults to europe-north1 (Finland)."""

    name = "vertex"

    def __init__(self):
        from google import genai
        from google.genai import types

        self.types = types
        self.location = os.environ.get("GOOGLE_CLOUD_LOCATION", "europe-north1")
        self.model = os.environ.get("VERTEX_MODEL", "gemini-2.5-flash")
        self.client = genai.Client(vertexai=True, project=os.environ["GOOGLE_CLOUD_PROJECT"], location=self.location)
        self.label = f"Gemini {self.model} on Vertex AI ({self.location})"

    def _call(self, system, contents, json_out=False):
        cfg = self.types.GenerateContentConfig(
            system_instruction=system, temperature=0.6,
            response_mime_type="application/json" if json_out else None)
        r = self.client.models.generate_content(model=self.model, contents=contents, config=cfg)
        return r.text or ""

    def generate(self, ctx, history):
        system = build_system_prompt(ctx["brand"], ctx["knowledge"], ctx["effective"], ctx["preset"], ctx["project"])
        contents = [{"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["content"]}]}
                    for m in history]
        contents.append({"role": "user", "parts": [{"text": ctx["request"]}]})
        return self._call(system, contents).strip(), system

    def rewrite_span(self, ctx, full_text, selected, instruction):
        system = build_system_prompt(ctx["brand"], ctx["knowledge"], ctx["effective"], "write", ctx["project"])
        prompt = (f"Here is a text:\n<text>\n{full_text}\n</text>\n\nRewrite ONLY this part: <part>{selected}</part>\n"
                  f"Instruction: {instruction}\nReturn only the rewritten part, nothing else. "
                  "It must fit back into the text in the same place.")
        return self._call(system, [{"role": "user", "parts": [{"text": prompt}]}]).strip()

    def extract_style(self, examples):
        prompt = ("Read these example texts written by the user and describe their style as JSON with keys "
                  "tone (short phrase), length (short|medium|long), style_notes (list of max 3 short rules). "
                  "Examples:\n\n" + "\n\n---\n\n".join(examples))
        try:
            return json.loads(self._call("You extract writing style. Output JSON only.",
                                         [{"role": "user", "parts": [{"text": prompt}]}], json_out=True))
        except Exception:
            return super().extract_style(examples)

    def extract_preferences(self, text):
        """Fallback when the rule-based detector finds nothing: ask the model
        whether the message asks for a lasting style change."""
        prompt = ("Does this chat message ask the assistant to change how it writes (length, tone, audience, "
                  "style, words to avoid)? Answer JSON: {\"changes\": [{\"key\": one of audience|tone|length|"
                  "style_notes|phrases_to_avoid, \"value\": string (length must be short|medium|long), "
                  "\"label\": short human label}]}. Empty list if not. Message: " + text)
        try:
            data = json.loads(self._call("Output JSON only.", [{"role": "user", "parts": [{"text": prompt}]}], json_out=True))
            return [c for c in data.get("changes", []) if c.get("key") in
                    ("audience", "tone", "length", "style_notes", "phrases_to_avoid")]
        except Exception:
            return []


class GeminiApiProvider(VertexProvider):
    """Gemini through the Gemini API with an API key (GEMINI_API_KEY or
    GOOGLE_API_KEY). Simpler to set up than Vertex AI, but Google does not
    guarantee EU-only processing, so it is for the course demo with made-up
    data only (DECISIONS.md D4)."""

    name = "gemini_api"

    def __init__(self):
        from google import genai
        from google.genai import types

        key = os.environ.get("GEMINI_API_KEY") or os.environ["GOOGLE_API_KEY"]
        self.types = types
        self.model = os.environ.get("GEMINI_MODEL", os.environ.get("VERTEX_MODEL", "gemini-2.5-flash"))
        self.client = genai.Client(api_key=key)
        self.label = f"Gemini {self.model} (Gemini API, not EU-guaranteed)"


def get_provider():
    choice = os.environ.get("LLM_PROVIDER", "mock").lower()
    if choice in ("gemini_api", "gemini"):
        try:
            return GeminiApiProvider()
        except Exception as e:
            print(f"[provider] Gemini API not available ({e}); falling back to mock")
    if choice == "vertex":
        try:
            return VertexProvider()
        except Exception as e:  # missing package, project or credentials
            print(f"[provider] Vertex AI not available ({e}); falling back to mock")
    return MockProvider()
