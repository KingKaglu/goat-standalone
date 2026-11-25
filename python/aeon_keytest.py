"""Test an Anthropic API key with one tiny Haiku call and explain any failure
in plain words (English + Georgian).

check_key(key) -> KeyResult(ok, code, message_en, message_ka)

The call: POST /v1/messages, claude-haiku-5-5, max_tokens=1, prompt "Hi".
Cost: a few millionths of a dollar. The key is sent only to api.anthropic.com
and never logged (aeon_keys redaction).
"""
from __future__ import annotations

from dataclasses import dataclass

import httpx

import aeon_keys

API_URL = "https://api.anthropic.com/v1/messages"
TEST_MODEL = "claude-haiku-5-5"
CONSOLE_KEYS = "https://console.anthropic.com/settings/keys"
CONSOLE_BILLING = "https://console.anthropic.com/settings/billing"
CONSOLE_LIMITS = "https://console.anthropic.com/settings/limits"


@dataclass
class KeyResult:
    ok: bool
    code: str            # ok | format | auth | permission | billing | rate | overloaded | network | server | unknown
    en: str
    ka: str

    def text(self, lang: str) -> str:
        return self.ka if lang == "ka" else self.en


MESSAGES = {
    "ok": ("Your key works. Aeon is ready to think.",
           "გასაღები მუშაობს. Aeon მზადაა."),
    "empty": ("Paste your key into the box first.",
              "ჯერ გასაღები ჩასვით ველში."),
    "format": ("That doesn't look like an Anthropic API key. Keys start with \"sk-ant-\" and are "
               "about 100 characters long. Copy the whole key again from the Console.",
               "ეს Anthropic-ის API გასაღებს არ ჰგავს. გასაღები იწყება \"sk-ant-\"-ით და დაახლოებით "
               "100 სიმბოლოა. Console-დან მთლიანი გასაღები ხელახლა დააკოპირეთ."),
    "auth": ("Anthropic didn't accept this key. It may have been deleted, mistyped, or only "
             "partly copied. Create a new key in the Console and paste it here.",
             "Anthropic-მა ეს გასაღები არ მიიღო. შესაძლოა წაშლილია, არასწორადაა აკრეფილი ან "
             "ბოლომდე არ დაკოპირდა. Console-ში ახალი გასაღები შექმენით და აქ ჩასვით."),
    "permission": ("This key isn't allowed to use Claude models. Check the key's workspace "
                   "permissions in the Console, or create a new key.",
                   "ამ გასაღებს Claude-ის მოდელებთან წვდომა არ აქვს. Console-ში შეამოწმეთ "
                   "workspace-ის უფლებები ან შექმენით ახალი გასაღები."),
    "billing": ("The key is fine, but the account has no credit left. Add credit under "
                "Billing in the Console (even $5 lasts a long time), then try again.",
                "გასაღები სწორია, მაგრამ ანგარიშზე კრედიტი არ არის. Console-ში, Billing-ში "
                "დაამატეთ თანხა (5 დოლარიც დიდხანს გყოფნით) და თავიდან სცადეთ."),
    "rate": ("Anthropic says too many requests right now. Wait a minute and press Test again.",
             "Anthropic ამბობს, რომ ახლა ძალიან ბევრი მოთხოვნაა. ერთი წუთი მოიცადეთ და "
             "ხელახლა დააჭირეთ „შემოწმებას“."),
    "overloaded": ("Anthropic's servers are busy at the moment. Your key may be fine — try again "
                   "in a minute.",
                   "Anthropic-ის სერვერები ახლა გადატვირთულია. გასაღები შეიძლება სწორიც იყოს — "
                   "ერთ წუთში სცადეთ."),
    "network": ("Aeon couldn't reach Anthropic. Check that you're online (and that a firewall "
                "or VPN isn't blocking api.anthropic.com), then try again.",
                "Aeon-მა Anthropic-თან დაკავშირება ვერ შეძლო. შეამოწმეთ ინტერნეტი (და რომ "
                "firewall ან VPN არ ბლოკავს api.anthropic.com-ს) და თავიდან სცადეთ."),
    "server": ("Anthropic had a problem on its side. Try again in a minute.",
               "Anthropic-ის მხარეს შეცდომა მოხდა. ერთ წუთში თავიდან სცადეთ."),
    "unknown": ("Something unexpected went wrong while testing the key ({detail}). "
                "Try again, or create a new key.",
                "გასაღების შემოწმებისას მოულოდნელი შეცდომა მოხდა ({detail}). "
                "სცადეთ თავიდან ან შექმენით ახალი გასაღები."),
}


def _r(ok: bool, code: str, detail: str = "") -> KeyResult:
    en, ka = MESSAGES[code]
    return KeyResult(ok, code, en.replace("{detail}", detail), ka.replace("{detail}", detail))


def classify(status: int, body: dict | None) -> str:
    err = ((body or {}).get("error") or {}) if isinstance(body, dict) else {}
    etype = str(err.get("type") or "")
    msg = str(err.get("message") or "").lower()
    if status == 200:
        return "ok"
    if status == 401 or etype == "authentication_error":
        return "auth"
    if "credit balance" in msg or "billing" in msg or status == 402:
        return "billing"
    if status == 403 or etype == "permission_error":
        return "permission"
    if status == 429 or etype == "rate_limit_error":
        return "rate"
    if status == 529 or etype == "overloaded_error":
        return "overloaded"
    if status >= 500:
        return "server"
    if status == 404 or etype == "not_found_error":
        # The test model id is unknown to this key's org: the key itself works.
        return "ok"
    return "unknown"


def check_key(key: str, *, timeout: float = 20.0, transport=None) -> KeyResult:
    key = (key or "").strip()
    if not key:
        return _r(False, "empty") if "empty" in MESSAGES else _r(False, "format")
    if not aeon_keys.looks_like_anthropic_key(key):
        return _r(False, "format")
    aeon_keys.register_redaction(key)
    try:
        with httpx.Client(timeout=timeout, transport=transport) as c:
            resp = c.post(API_URL, headers={
                "x-api-key": key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            }, json={"model": TEST_MODEL, "max_tokens": 1,
                     "messages": [{"role": "user", "content": "Hi"}]})
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout,
            httpx.NetworkError, httpx.TimeoutException):
        return _r(False, "network")
    except Exception as e:  # noqa: BLE001 — never crash the wizard
        return _r(False, "unknown", type(e).__name__)
    try:
        body = resp.json()
    except ValueError:
        body = None
    code = classify(resp.status_code, body)
    if code == "unknown":
        return _r(False, "unknown", f"HTTP {resp.status_code}")
    return _r(code == "ok", code)


_TEXT_PATTERNS = (
    ("auth", ("invalid api key", "invalid x-api-key", "authentication_error", "authentication failed",
              "please run /login", "401")),
    ("billing", ("credit balance", "billing", "402")),
    ("permission", ("permission_error", "403")),
    ("rate", ("rate_limit", "rate limit", "429", "too many requests")),
    ("overloaded", ("overloaded", "529")),
    ("network", ("connection error", "connecterror", "network", "getaddrinfo", "timed out",
                 "name or service not known", "enotfound", "econnrefused")),
)


def friendly_error(text: str, lang: str = "en") -> str | None:
    """Map an engine / API error message to the wizard's plain-words text,
    with where to fix it. None = not an API/key problem."""
    low = (text or "").lower()
    for code, needles in _TEXT_PATTERNS:
        if any(n in low for n in needles):
            r = _r(False, code)
            where = (" Fix it under Help (F1) → API keys." if lang != "ka"
                     else " გამოსწორება: დახმარება (F1) → API გასაღებები.")
            return r.text(lang) + (where if code in ("auth", "permission", "billing") else "")
    return None
