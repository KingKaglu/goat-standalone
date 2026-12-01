"""No dead ends (his order 2026-11-23): "when I tell my AI assistant to do
something it can go ahead, use its tools and do it, or if it doesn't have the
tools, create them, download them and eventually finish them".

What went wrong that night (workspace/transcript.jsonl): the voice said "I
can't generate an image of you", "I can't install or add new image generation
tools", "Claude cannot generate images of you" and called nothing; and a
Claude report ("Gemini's image models are blocked on the free key") came out
of the voice as "Do you want to add billing to your Gemini key?".

Covers:
- the refusal and upsell patterns catch those real lines, not normal ones;
- the voice and Claude's prompts carry the rules;
- a refusal gets one retry that points at Claude building the tool;
- still refusing after it, GOAT hands his words to Claude itself (a note
  into the running job when Claude is busy; nothing when Claude is out);
- Claude's paywall report is flagged so the voice never relays it, and an
  upsell the voice says anyway gets a retry.

No audio, no SDK, no API: the mocks of test_two_brains.py.
Run:  python test_no_dead_ends.py
"""
import asyncio
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
# test_two_brains.py runs its scenarios at import: take only its mocks.
_src = open(os.path.join(_HERE, "test_two_brains.py"), encoding="utf-8").read()
_ns: dict = {"__name__": "two_brains_mocks", "__file__": __file__}
exec(compile(_src.split("\nasync def main():")[0], "test_two_brains.py", "exec"), _ns)
g, tb, make_app, settle = _ns["g"], _ns["tb"], _ns["make_app"], _ns["settle"]

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f"  {detail}" if detail and not cond else ""))


class Voice(_ns["FakeTalker"]):
    """Scripted Gemini that sees every part (the retry's fix note too).
    script(all_text, n) -> (chunks, calls); n counts its replies."""

    def __init__(self, script):
        super().__init__(script)
        self.n = 0

    async def reply(self, parts, on_text, on_call):
        text = "\n".join(p.get("text", "") for p in parts)
        self.seen.append(text)
        self.n += 1
        chunks, calls = self.script(text, self.n)
        for c in chunks:
            on_text(c)
        for name, args in calls:
            on_call(name, args)
        return {"ok": True, "error": "", "model": "gemini-3.6-flash", "ttft": 0.5}


REFUSALS = [   # his real transcript, 2026-11-23
    "I can't generate an image of you, and I don't actually see you through a camera.",
    "I'm sorry, but Claude cannot generate images of you or imagine what you look like.",
    "I don't have the ability to generate images, and I can't install or add new image "
    "generation tools to my system.",
    "My system is built for conversation and text-based tasks rather than visual media.",
    "I don't have native image or video generation capabilities.",
    "I can’t make videos for you.",
]
UPSELLS = [
    "Do you want to add billing to your Gemini key to get fullquality images?",
    "You'd need to upgrade your subscription for that.",
    "It needs a paid key.",
    "You could buy credits on their site.",
]
CLEAN = [
    "Opening Spotify.", "It's 7 degrees outside.", "Handing that to Claude.",
    "I can make that note for you.", "Claude's finished setting up image generation.",
    "We've used about fifty-eight percent of our five-hour window.",
    "Your subscription renews on Friday.", "You can't add that without restarting.",
    "Claude installed the image engine and it works.",
]


def patterns():
    for s in REFUSALS:
        check(f"refusal caught: {s[:45]!r}", g.still_refuses(s))
    for s in UPSELLS:
        check(f"upsell caught: {s[:45]!r}", bool(tb.UPSELL_RE.search(s)))
    for s in CLEAN:
        check(f"normal line left alone: {s[:45]!r}", not g.still_refuses(s))


def prompts():
    voice = tb.SYSTEM if hasattr(tb, "SYSTEM") else ""
    voice = voice or next((v for k, v in vars(tb).items()
                           if isinstance(v, str) and "WHEN TO USE WHAT" in v), "")
    check("voice prompt: new abilities go to Claude", "NEW ABILITIES" in voice)
    check("voice prompt: never upsell", "NO UPSELLING" in voice)
    check("Claude's prompt: get the tool and finish", "NO DEAD ENDS" in g.WORKER_PERSONA)
    check("Claude's prompt: never upsell", "NEVER UPSELL" in g.WORKER_PERSONA)
    check("Claude's voice-only lines stay out of its prompt",
          "SOUND NATURAL" not in g.WORKER_PERSONA)
    skill = os.path.join(_HERE, "..", "workspace", ".claude", "skills", "imagine", "SKILL.md")
    if os.path.exists(skill):
        s = open(skill, encoding="utf-8").read()
        check("imagine skill no longer says it needs billing",
              "needs billing" not in s and "NEVER tell him" in s)


def jobs(app):
    return [q for q in app.client.queries if "[job from Aeon's voice" in q]


async def scenarios():
    g.live_view.note = lambda *a, **k: "[live desktop] front: Brave"
    g.self_update.take_notice = lambda: ""

    async def _no_plan():
        return None
    g.GoatApp._pull_plan_usage = lambda self: _no_plan()
    ask = "Okay, I want you to give yourself image generation tools so you can generate images."

    # 1. refuses, is asked again, then hands it over itself
    def s1(text, n):
        if n == 1:
            return (["I can't install or add new image generation tools to my system."], [])
        return (["Handing that to Claude."],
                [("hand_to_worker", {"task": "Install a free local image generator.",
                                     "depth": "deep"})])
    v = Voice(s1)
    app = make_app(v)
    await app._talk(ask)
    await app._front_task
    await settle()
    check("a refusal gets one more go", v.n == 2, v.n)
    check("the retry says Claude can build missing tools",
          "installs or builds" in v.seen[-1] and "Never suggest he pay" in v.seen[-1])
    check("its hand-off reaches Claude", len(jobs(app)) == 1
          and "free local image generator" in jobs(app)[0])
    check("GOAT doesn't hand it over a second time", len(jobs(app)) == 1)

    # 2. still refuses after the retry: GOAT hands his words to Claude itself
    v = Voice(lambda text, n: (["I'm sorry, but Claude cannot generate images of you."], []))
    app = make_app(v)
    await app._talk(ask)
    await app._front_task
    await settle()
    q = jobs(app)
    check("still refusing: GOAT hands it to Claude anyway", len(q) == 1, len(q))
    check("the job carries his words and the build-the-tool order",
          q and ask in q[0] and "install or build a free one" in q[0]
          and "Never suggest he pay" in q[0], q[0][-400:] if q else "")
    check("the voice tells him Claude's on it",
          any(g.REFUSE_HANDOFF["en"] in s for s in app.tts.spoken), app.tts.spoken)

    # 3. Claude already busy: it becomes a note into the running job
    v = Voice(lambda text, n: (["I can't generate an image of you."], []))
    app = make_app(v)
    noted = []

    async def _note(msg, his=""):
        noted.append(msg)
    app._message_worker = _note
    app.busy = True
    app._job_silent = True
    app._watch.start("Finish the SDXL download", "keep going", "Opus 5.5", "deep")
    await app._talk("generate an image of me")
    await app._front_task
    await settle()
    check("busy Claude: his words go in as a note", noted == ["generate an image of me"],
          noted)
    check("busy Claude: no second job", not jobs(app))

    # 4. Claude out of usage: no hand-off it can't run
    v = Voice(lambda text, n: (["I can't generate an image of you."], []))
    app = make_app(v)
    app.claude_out = True
    await app._talk("generate an image of me")
    await app._front_task
    await settle()
    check("Claude out: nothing handed over", not jobs(app))

    # 4b. chat, not an order: a "can't" there is no job for Claude
    v = Voice(lambda text, n: (["I'm not able to guess your age."], []))
    app = make_app(v)
    await app._talk("Oh my God, try to guess.")
    await app._front_task
    await settle()
    check("chat refusal ('try to guess'): no Claude job", not jobs(app))
    for t in ("generate an image of me", "make me a song about goats",
              "Okay, I want you to give yourself image generation tools",
              "pass that to cloud to generate image of me"):
        check(f"an order: {t[:40]!r}", bool(g.MAKE_RE.search(t)))
    for t in ("Try to guess.", "How old do you think I am?", "Can you tell me I am sexy?"):
        check(f"chat: {t!r}", not g.MAKE_RE.search(t) and not g.WORK_RE.search(t))

    # 5. an ordinary answer is never retried or handed over
    v = Voice(lambda text, n: (["It's about 1,270 lari."], []))
    app = make_app(v)
    await app._talk("how many lari is 434 euros")
    await app._front_task
    await settle()
    check("a normal answer: one reply, no job", v.n == 1 and not jobs(app))

    # 6. Claude's paywall report: the voice is told not to relay it
    app = make_app(Voice(lambda text, n: (["Claude's set up image generation."], [])))
    app._watch.start("Give GOAT image generation", "make images", "Opus 5.5", "deep")
    app._watch.on_event("work_done", "")
    app._watch.job["report"] = ("Gemini's image models are blocked on the free key; added "
                                "a free fallback. Want to add billing to his Gemini key?")
    app._watch.job["t_end"] = app._watch.job.get("t_end") or app._watch.job["t0"] + 60
    prompt = app._watch.event_prompt({"kind": "done"})
    check("paywall report: voice told not to pass it on",
          "do NOT pass that on" in prompt and "free or local way" in prompt)
    app._watch.job["report"] = "Installed the local image engine; a test image rendered."
    clean = app._watch.event_prompt({"kind": "done"})
    check("a clean report gets no paywall note", "do NOT pass" not in clean)
    check("a clean report isn't flagged unfinished", "HAS ENDED" not in clean)
    app._watch.job["report"] = ("Installed rembg. Still working on the city picture: the "
                                "first cut kept the sky, so I'm redoing it.")
    check("an ended job that reads unfinished: voice told it's over",
          "HAS ENDED" in app._watch.event_prompt({"kind": "done"}))

    # 7. the voice upsells anyway on that event: asked again
    def s7(text, n):
        if n == 1:
            return (["Do you want to add billing to your Gemini key?"], [])
        return (["Claude's on a free way to do it."],
                [("hand_to_worker", {"task": "Find a free or local way to finish "
                                             "image generation.", "depth": "deep"})])
    v = Voice(s7)
    app = make_app(v)
    app._watch.start("Give GOAT image generation", "make images", "Opus 5.5", "deep")
    app._watch.job["report"] = "Blocked on the free key; needs billing."
    app._watch.job["t_end"] = app._watch.job["t0"] + 60
    app._front_start("", "event", {"kind": "done"})
    await app._front_task
    await settle()
    check("an upsell on a report gets one more go", v.n == 2, v.n)
    check("and Claude is sent to find a free way",
          any("free or local way" in q for q in jobs(app)), jobs(app))


patterns()
prompts()
asyncio.run(scenarios())
print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
if FAIL:
    print("FAILED:", ", ".join(FAIL))
raise SystemExit(1 if FAIL else 0)
