#!/usr/bin/env python3
"""P2 diagnostic guides — synthetic text HTTP against an isolated Core.

This drives the real Core HTTP contract and the real AI /v1/guide selection.
It is NOT a live SIP call and not evidence of STT/TTS quality. Every call and
card is synthetic and must live in a disposable Core database:

    CORE_DB=/tmp/qa-p2.sqlite3 AI_URL=http://127.0.0.1:8001/v1/analyze \
      python -m uvicorn main:app --host 127.0.0.1 --port 8100
    python diagnostic-cases.py --url http://127.0.0.1:8100 --output report.json

The guides are educational and synthetic: they are not SkyNet policy, and Core
speaks only guide IDs from its own allowlist.
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

CASES = []
GUIDE_IDS = {
    "guide_internet_one_device",
    "guide_internet_all_devices",
    "guide_slow_wifi",
}


class Api:
    def __init__(self, base):
        self.base = base.rstrip("/")

    def call(self, method, path, payload=None):
        data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode()
        req = urllib.request.Request(
            self.base + path,
            data=data,
            headers={"Content-Type": "application/json"} if data else {},
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as res:
                body = res.read()
                return res.status, (json.loads(body) if body else None)
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode("utf-8", "replace")

    def ok(self, method, path, payload=None):
        code, body = self.call(method, path, payload)
        if code != 200:
            raise AssertionError(f"{method} {path}: HTTP {code}: {str(body)[:500]}")
        return body


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def event(api, call_id, kind, text=None):
    payload = {"event_id": uuid.uuid4().hex, "call_id": call_id, "type": kind}
    if text is not None:
        payload["text"] = text
    started = time.perf_counter()
    body = api.ok("POST", "/v1/voice/events", payload)
    body["_ms"] = round((time.perf_counter() - started) * 1000, 1)
    body["_input"] = text if text is not None else kind
    return body


def cards_for(api, call_id):
    return [c for c in api.ok("GET", "/v1/crm/requests") if c.get("call_id") == call_id]


def diagnostics(api, call_id):
    session = api.ok("GET", f"/v1/calls/{call_id}")
    return (session.get("issues", {}).get("technical") or {}).get("diagnostics")


def record(case_id, title, call_id, trace, extra):
    entry = {
        "id": case_id,
        "title": title,
        "test_type": "synthetic_text_http",
        "live_sip": False,
        "call_id": call_id,
        "trace": trace,
    }
    entry.update(extra)
    CASES.append(entry)
    return entry


def run_case(api, case_id, title, script):
    call_id = f"qa-diag-{case_id.lower()}-" + uuid.uuid4().hex[:12]
    trace = []
    extra = {"guide_id": None, "outcome": None, "answers": None, "card_id": None,
             "cards_created": 0, "disclaimer": "synthetic text, not a live call"}
    started = time.perf_counter()
    try:
        trace.append(event(api, call_id, "call.started"))
        script(call_id, trace, extra)
        extra["pass"] = True
    except Exception as exc:  # noqa: BLE001 - report the actual failure
        extra["pass"] = False
        extra["error"] = str(exc)
    extra["turn_ms"] = [t["_ms"] for t in trace]
    extra["total_ms"] = round((time.perf_counter() - started) * 1000, 1)
    return record(case_id, title, call_id, trace, extra)


def case_resolved(api):
    def script(call_id, trace, extra):
        first = event(api, call_id, "speech.final",
                      "Не работает интернет на ноутбуке, вай-фай включён")
        trace.append(first)
        check(first["state"] == "troubleshoot", f"resolved: state {first['state']}")
        check("Шаг 1 из 3" in first["text"], f"resolved: step text {first['text']}")
        check(not cards_for(api, call_id), "resolved: card created before the outcome")

        wait = event(api, call_id, "speech.final", "Секунду, проверяю")
        trace.append(wait)
        check(wait["state"] == "troubleshoot", f"resolved: wait changed state to {wait['state']}")
        check("подожду" in wait["text"].casefold(), f"resolved: wait reply {wait['text']}")
        check(diagnostics(api, call_id)["answers"] == [],
              "resolved: wait request was recorded as an answer")

        yes = event(api, call_id, "speech.final", "Помогло, спасибо")
        trace.append(yes)
        check(yes["state"] == "ended", f"resolved: end state {yes['state']}")
        check(yes["action"] == "end", f"resolved: end action {yes['action']}")
        check(not cards_for(api, call_id), "resolved: card created for a resolved issue")
        diag = diagnostics(api, call_id)
        check(diag["guide_id"] in GUIDE_IDS, f"resolved: guide {diag.get('guide_id')}")
        check(diag["outcome"] == "resolved", f"resolved: outcome {diag['outcome']}")
        check([a["result"] for a in diag["answers"]] == ["yes"], f"resolved: answers {diag['answers']}")
        extra.update(guide_id=diag["guide_id"], outcome=diag["outcome"],
                     answers=[a["result"] for a in diag["answers"]])
    return run_case(api, "A", "Одно устройство: шаг помог, карточка не нужна", script)


def case_unresolved(api):
    def script(call_id, trace, extra):
        first = event(api, call_id, "speech.final",
                      "Нет интернета на всех устройствах, роутер не работает")
        trace.append(first)
        check(first["state"] == "troubleshoot", f"unresolved: state {first['state']}")
        for number in (2, 3):
            step = event(api, call_id, "speech.final", "Не помогло")
            trace.append(step)
            check(step["state"] == "troubleshoot", f"unresolved: step {number} state {step['state']}")
            check(f"Шаг {number} из 3" in step["text"], f"unresolved: step {number} text {step['text']}")
        last = event(api, call_id, "speech.final", "Не помогло")
        trace.append(last)
        check(last["state"] == "confirm", f"unresolved: state {last['state']}")
        check("Удалённая диагностика не помогла" in last["text"],
              f"unresolved: missing diagnostic note: {last['text']}")
        check(not cards_for(api, call_id), "unresolved: card created before consent")

        consent = event(api, call_id, "speech.final", "Да")
        trace.append(consent)
        check(consent["state"] == "handoff_ready", f"unresolved: consent state {consent['state']}")
        cards = cards_for(api, call_id)
        check(len(cards) == 1, f"unresolved: expected 1 card, got {len(cards)}")
        card = cards[0]
        diag = card.get("diagnostics") or {}
        check(diag.get("guide_id") in GUIDE_IDS, f"unresolved: card guide {diag.get('guide_id')}")
        check(diag.get("outcome") == "unresolved", f"unresolved: card outcome {diag.get('outcome')}")
        check(len(diag.get("steps") or []) == 3, "unresolved: card lost guide steps")
        check([a["result"] for a in diag.get("answers", [])] == ["no", "no", "no"],
              f"unresolved: card answers {diag.get('answers')}")
        check(card.get("department") == "support", f"unresolved: department {card.get('department')}")
        check(card.get("confirmation_status") == "confirmed", "unresolved: card is not confirmed")
        check(card.get("recommendation"), "unresolved: existing recommendation block was lost")
        check(card.get("open_questions"), "unresolved: existing open_questions block was lost")
        extra.update(guide_id=diag["guide_id"], outcome=diag["outcome"],
                     answers=[a["result"] for a in diag["answers"]],
                     card_id=card["id"], cards_created=len(cards))
    return run_case(api, "B", "Все устройства: 3 шага не помогли, эскалация с diagnostics", script)


def case_slow_wifi(api):
    def script(call_id, trace, extra):
        first = event(api, call_id, "speech.final",
                      "Интернет работает, но очень медленно грузит видео на телефоне")
        trace.append(first)
        check(first["state"] == "troubleshoot", f"slow: state {first['state']}")
        check("Шаг 1 из 3" in first["text"], f"slow: step text {first['text']}")
        diag = diagnostics(api, call_id)
        check(diag["guide_id"] == "guide_slow_wifi", f"slow: guide {diag['guide_id']}")

        second = event(api, call_id, "speech.final", "Не помогло")
        trace.append(second)
        check("Шаг 2 из 3" in second["text"], f"slow: step 2 text {second['text']}")
        yes = event(api, call_id, "speech.final", "Теперь работает")
        trace.append(yes)
        check(yes["state"] == "ended", f"slow: end state {yes['state']}")
        check(not cards_for(api, call_id), "slow: card created for a resolved issue")
        diag = diagnostics(api, call_id)
        check(diag["outcome"] == "resolved", f"slow: outcome {diag['outcome']}")
        check([a["result"] for a in diag["answers"]] == ["no", "yes"], f"slow: answers {diag['answers']}")
        extra.update(guide_id=diag["guide_id"], outcome=diag["outcome"],
                     answers=[a["result"] for a in diag["answers"]])
    return run_case(api, "C", "Медленный вай-фай: второй шаг помог, карточка не нужна", script)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8100")
    parser.add_argument("--output", default="diagnostic-cases.json")
    args = parser.parse_args()
    api = Api(args.url)
    health = api.ok("GET", "/health")
    if health.get("data") != "synthetic_demo":
        raise SystemExit(f"refusing: health does not look like an isolated Core: {health}")

    for case in (case_resolved, case_unresolved, case_slow_wifi):
        case(api)
    passed = sum(1 for c in CASES if c.get("pass"))
    report = {
        "mode": "synthetic_text_http_real_ai",
        "live_sip": False,
        "url": args.url,
        "health": health,
        "passed": passed,
        "total": len(CASES),
        "disclaimer": ("Synthetic text events against an isolated Core with the real AI guide endpoint; "
                       "not a live SIP call and not evidence of STT/TTS quality. Guides are educational "
                       "and synthetic, not SkyNet policy."),
        "cases": CASES,
    }
    Path(args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    for c in CASES:
        print(("PASS" if c.get("pass") else "FAIL"), c["id"], c["title"], c.get("error", ""))
    print(f"{passed}/{len(CASES)} diagnostic cases; report: {args.output}")
    return 0 if passed == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
