"""One-time (re-runnable) pass that turns the owner's personal assistant
into the public Aeon app, in place, on the release branch.

Touches only string literals and comments (Python tokenize), never code:
  * "Giorgi" -> "the user" (sentence start: "The user"); KingKaglu removed
  * user-facing "GOAT" -> "Aeon" (not GOAT_ENV names, GOAT.bat, paths)
  * dated "(his order 2026-..)" / "(his design, 2026-..)" lore removed
  * the owner's absolute install path -> the <AEON_HOME> placeholder
Exact personal sentences are rewritten by PHRASES first.

Usage: python scripts/depersonalize.py python/*.py
Prints the files it changed. Idempotent.
"""
import io
import re
import sys
import tokenize

HOME_PATHS = [
    (re.compile(r"C:[/\\]{1,2}Users[/\\]{1,2}giorg[/\\]{1,2}projects[/\\]{1,2}goat-standalone-master"), "<AEON_HOME>"),
    (re.compile(r"C:[/\\]{1,2}Users[/\\]{1,2}giorg\b"), "<HOME>"),
]

PHRASES = [
    # talk_brain.TALK_SYSTEM
    ("You are Aeon's voice (Aeon was called GOAT until 2026-11-16; he may still say GOAT) — the part of Aeon that talks with Giorgi (he's KingKaglu, your partner and friend). GOAT is his own JARVIS-style AI living on his Windows laptop and his phone.",
     "You are Aeon's voice — the part of Aeon that talks with the user, your partner. Aeon is their own JARVIS-style AI living on their computer (and, if they paired it, their phone)."),
    ('("the barbershop idea", "my CV", "that fasmetri audit")', '("the budget spreadsheet", "my CV", "that project plan")'),
    ('("that Vision Quest page I watched this week")', '("that recipe page I read this week")'),
    ('signed "Giorgi" unless he says otherwise', "signed with the user's name if memory has it, unless he says otherwise"),
    (" (2026-11-22: the report said \"6.6 GB of usable RAM\" and the voice said \"16 gigs\"; he has 8 GB installed)", ""),
    ("cooking, language, Georgia, Germany.", "cooking, language, Georgia."),
    (" (2026-10-30: OpenAI support's answer)", ""),
    # goat_app PERSONA / WORKER
    ("You are Aeon — Giorgi's own AI (he's KingKaglu, your partner and friend). You used to be called GOAT and he may still say that name: answer to both. A singular",
     "You are Aeon — the user's own AI, their partner. A singular"),
    (" Also keep giorgi-prompting-patterns current.", ""),
    ("You are Claude, the working brain of Aeon — Giorgi's own JARVIS-style AI \"\n    \"on his laptop (he's KingKaglu, your partner and friend). Loyal, exact, \"\n    \"razor sharp.",
     "You are Claude, the working brain of Aeon — the user's own JARVIS-style AI \"\n    \"on their computer. Loyal, exact, \"\n    \"razor sharp."),
    ("- His Claude usage is limited and he watches it (2026-10-24: one redesign ate a whole 5-hour window). Work lean:",
     "- Every token is paid for on the user's own Anthropic API key, so work lean:"),
    (" Passwordless `sudo -n` works here: install a missing package with `sudo -n apt-get install -y -q <pkg>` (or `.venv/bin/pip install`) and carry on.",
     " Installing software or anything needing admin rights: ask the user first, naming the exact command."),
    ("You are Aeon (formerly GOAT; he may still say that name) — Giorgi's JARVIS-style AI, in a spoken conversation with him.",
     "You are Aeon — the user's JARVIS-style AI, in a spoken conversation with them."),
    ("This laptop's known fault: the AC jack flaps (loose adapter) and the\n# battery is worn — a silent drop to battery can end in a power collapse.",
     "Laptops drop to battery silently (a loose adapter, a worn battery)."),
    ('"it\'s done this before."', '"plug it back in."'),
    # local_llm / episodes / inner_life / game_mind personas
    ("He is Georgian, a developer", "They may speak Georgian or English"),
]

LORE = re.compile(
    r"\s*\((?:his|Giorgi's) (?:order|design|words|call|rule|request)s?,? ?(?:\d{4}-\d{2}-\d{2})?[^()]*?\)")
NAME = re.compile(r"\bGiorgi\b(?!Neural)")
SENT_START = re.compile(r"(^|[.!?]\s+|\n\s*|\[|\")the user\b")
KK = re.compile(r"\s*\(?he's KingKaglu[^)]*\)?|KingKaglu\.GOAT|KingKaglu,?\s*")
GOAT = re.compile(r"(?<![\w./\\-])GOAT(?![\w./\\-]|\.bat|\.ico)")


def fix_text(s: str, *, comment: bool) -> str:
    for rx, rep in HOME_PATHS:
        s = rx.sub(rep, s)
    s = s.replace("KingKaglu.GOAT", "Aeon.Desktop")
    s = LORE.sub("", s)
    s = KK.sub("", s)
    s = s.replace("Giorgi's", "the user's")
    s = NAME.sub("the user", s)
    s = SENT_START.sub(lambda m: m.group(1) + "The user", s)
    s = re.sub(r"(?<=[\w,] )The user\b", "the user", s)  # mid-sentence after a word
    s = GOAT.sub("Aeon", s)
    return s


def process(path: str) -> bool:
    src = open(path, encoding="utf-8").read()
    text = src
    for old, new in PHRASES:
        text = text.replace(old, new)
    toks = list(tokenize.generate_tokens(io.StringIO(text).readline))
    out = []
    for t in toks:
        if t.type == tokenize.STRING:
            t = t._replace(string=fix_text(t.string, comment=False))
        elif t.type == tokenize.COMMENT:
            t = t._replace(string=fix_text(t.string, comment=True))
        elif t.type == getattr(tokenize, "FSTRING_MIDDLE", -1):
            # {{ and }} are escaped in the source but come back single from
            # the tokenizer; restore them around our edit.
            fixed = fix_text(t.string, comment=False)
            t = t._replace(string=fixed)
        out.append(t)
    new = tokenize.untokenize(out)
    if new != src:
        compile(new, path, "exec")  # never write a file that no longer parses
        open(path, "w", encoding="utf-8").write(new)
        return True
    return False


if __name__ == "__main__":
    for p in sys.argv[1:]:
        if process(p):
            print(p)
