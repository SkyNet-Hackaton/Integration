#!/usr/bin/env python3
"""Official case A/B acceptance — synthetic text HTTP against an isolated Core.

This drives the real Core HTTP contract with the configured AI endpoint. It is
NOT a live SIP call and must not be presented as one. Every call/card it creates
is synthetic and lives in a disposable Core database (or at least is filtered by
call_id). Run only against a disposable Core, never the demo database:

    CORE_DB=/tmp/qa.sqlite3 AI_URL=http://127.0.0.1:8001/v1/analyze \
      python -m uvicorn main:app --host 127.0.0.1 --port 8100
    python official-cases.py --url http://127.0.0.1:8100 --output report.json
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
            body = exc.read().decode("utf-8", "replace")
            return exc.code, body

    def ok(self, method, path, payload=None):
        code, body = self.call(method, path, payload)
        if code != 200:
            raise AssertionError(f"{method} {path}: HTTP {code}: {str(body)[:500]}")
        return body


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def event(api, call_id, kind, text=None, request_id=None):
    payload = {"event_id": uuid.uuid4().hex, "call_id": call_id, "type": kind}
    if text is not None:
        payload["text"] = text
    if request_id is not None:
        payload["request_id"] = request_id
    started = time.perf_counter()
    body = api.ok("POST", "/v1/voice/events", payload)
    body["_ms"] = round((time.perf_counter() - started) * 1000, 1)
    body["_input"] = text if text is not None else kind
    return body


def cards_for(api, call_id):
    return [c for c in api.ok("GET", "/v1/crm/requests") if c.get("call_id") == call_id]


def drafts_for(api, call_id):
    return [d for d in api.ok("GET", "/v1/crm/drafts") if d.get("call_id") == call_id]


def employee_continue(api, card_id, question):
    api.ok(
        "PATCH",
        f"/v1/crm/requests/{card_id}/status",
        {"status": "in_progress", "note": "Синтетическая приёмка: беру обращение в работу"},
    )
    card = api.ok("GET", f"/v1/crm/requests/{card_id}")
    check(card["status"] == "in_progress", f"card not in_progress: {card['status']}")
    turn = {
        "event_id": uuid.uuid4().hex,
        "speaker": "employee",
        "text": question,
    }
    api.ok("POST", f"/v1/crm/requests/{card_id}/employee-turns", turn)
    # Contract is idempotent on event_id; a retry must not duplicate the turn.
    api.ok("POST", f"/v1/crm/requests/{card_id}/employee-turns", turn)
    card = api.ok("GET", f"/v1/crm/requests/{card_id}")
    turns = card.get("employee_transcript") or []
    check(len(turns) == 1, f"employee turn retry duplicated: {len(turns)} rows")
    check(turns[0]["text"] == question, "employee turn text not persisted")
    return card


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


def case_a(api):
    call_id = "qa-official-a-" + uuid.uuid4().hex[:12]
    trace = []
    extra = {"card_id": None, "department": None, "status": None, "confirmation": None}
    start = time.perf_counter()
    try:
        started = event(api, call_id, "call.started")
        trace.append(started)
        check(started["state"] == "identify_intent", f"start state {started['state']}")

        turn1 = event(
            api,
            call_id,
            "speech.final",
            "Перед созвоном пропал интернет. Я оплатила интернет, хочу узнать, прошла ли оплата",
        )
        trace.append(turn1)
        check(turn1["state"] == "collect", f"case A turn 1 state {turn1['state']}")
        check("плат" in turn1["text"].casefold(), f"case A turn 1 does not ask about payment: {turn1['text']}")
        check(not cards_for(api, call_id), "case A created a card before consent")

        turn2 = event(
            api,
            call_id,
            "speech.final",
            "Ага, деньги на месте, вижу платёж в личном кабинете. Но ни телефон, ни ноутбук не грузят",
        )
        trace.append(turn2)
        check(turn2["state"] == "confirm", f"case A turn 2 state {turn2['state']}")
        summary = turn2["text"].casefold()
        check("телефон" in summary and "ноутбук" in summary, f"case A summary lost devices: {turn2['text']}")
        check("плат" in summary, f"case A summary lost the payment claim: {turn2['text']}")
        check(not cards_for(api, call_id), "case A created a card before consent")

        consent = event(api, call_id, "speech.final", "Да, всё верно")
        trace.append(consent)
        check(consent["state"] == "handoff_ready", f"case A consent state {consent['state']}")
        cards = cards_for(api, call_id)
        check(len(cards) == 1, f"case A expected exactly 1 card, got {len(cards)}")
        card = cards[0]
        extra.update(
            card_id=card["id"],
            department=card.get("department"),
            status=card.get("status"),
            confirmation=card.get("confirmation_status"),
            summary=card.get("summary"),
        )
        check(card["category"] == "technical", f"case A category {card['category']}")
        check(card["department"] == "support", f"case A routed to {card['department']}, not support")
        check(card["status"] == "waiting_employee", f"case A status {card['status']}")
        check(card["confirmation_status"] == "confirmed", "case A card is not confirmed")
        devices = (card.get("facts", {}).get("devices") or {}).get("value", "").casefold()
        check("телефон" in devices and "ноутбук" in devices, f"case A devices fact: {devices!r}")
        check("payment_status" not in card.get("facts", {}), "case A payment became a verified primary fact")
        billing = [n for n in (card.get("secondary_needs") or []) if n.get("category") == "billing"]
        check(billing, "case A did not keep the payment claim as a secondary need")
        payment = (billing[0].get("facts") or {}).get("payment_status") or {}
        check(payment.get("source") == "client_report", f"case A payment source {payment.get('source')!r}")
        check(payment.get("value") == "зачислен", f"case A payment value {payment.get('value')!r}")
        check(card.get("open_questions"), "case A has no open question for the employee")
        check(card.get("customer") is None and card.get("contract") is None, "case A invented customer/contract data")
        check((card.get("handoff") or {}).get("status") == "ready", "case A handoff is not ready")

        connected = event(api, call_id, "handoff.connected", request_id=card["id"])
        trace.append(connected)
        check(connected["state"] == "handoff_connected", f"case A handoff state {connected['state']}")
        card = api.ok("GET", f"/v1/crm/requests/{card['id']}")
        check((card.get("handoff") or {}).get("status") == "connected", "case A handoff card not connected")

        card = employee_continue(
            api,
            card["id"],
            "Здравствуйте! Проверяю состояние линии. Горят ли индикаторы на роутере и на телефоне?",
        )
        extra["employee_status"] = card.get("status")
        session = api.ok("GET", f"/v1/calls/{call_id}")
        extra["decisions"] = session.get("decisions")
        check(not cards_for(api, call_id)[1:], "case A created an extra card for the already-clarified payment")
        extra["turn_ms"] = [t["_ms"] for t in trace]
        extra["total_ms"] = round((time.perf_counter() - start) * 1000, 1)
        extra["pass"] = True
        return record("A", "Деньги дошли (официальный)", call_id, trace, extra)
    except Exception as exc:  # noqa: BLE001 - report the actual failure
        extra["turn_ms"] = [t["_ms"] for t in trace]
        extra["total_ms"] = round((time.perf_counter() - start) * 1000, 1)
        extra["pass"] = False
        extra["error"] = str(exc)
        return record("A", "Деньги дошли (официальный)", call_id, trace, extra)


def case_b(api):
    call_id = "qa-official-b-" + uuid.uuid4().hex[:12]
    trace = []
    extra = {"card_id": None, "department": None, "status": None, "confirmation": None}
    start = time.perf_counter()
    try:
        started = event(api, call_id, "call.started")
        trace.append(started)
        check(started["state"] == "identify_intent", f"start state {started['state']}")

        turn1 = event(
            api,
            call_id,
            "speech.final",
            "Маме хочу провести интернет. А у меня дома он со вчерашнего дня пропадает",
        )
        trace.append(turn1)
        check(turn1["state"] == "choose_priority", f"case B turn 1 state {turn1['state']}")
        check("с какого" in turn1["text"].casefold(), f"case B did not ask priority: {turn1['text']}")

        turn2 = event(api, call_id, "speech.final", "С моего, у меня через час встреча")
        trace.append(turn2)
        check(turn2["state"] == "collect", f"case B turn 2 state {turn2['state']}")

        turn3 = event(api, call_id, "speech.final", "На телефоне и ноутбуке")
        trace.append(turn3)
        check(turn3["state"] == "confirm", f"case B turn 3 state {turn3['state']}")
        summary = turn3["text"].casefold()
        check("через час" in summary, f"case B summary lost urgency: {turn3['text']}")
        check(not cards_for(api, call_id), "case B created a card before consent")

        consent = event(api, call_id, "speech.final", "Да")
        trace.append(consent)
        check(consent["state"] in ("after_handoff", "handoff_ready"), f"case B consent state {consent['state']}")
        cards = cards_for(api, call_id)
        check(len(cards) == 1, f"case B expected exactly 1 card, got {len(cards)}")
        card = cards[0]
        extra.update(
            card_id=card["id"],
            department=card.get("department"),
            status=card.get("status"),
            confirmation=card.get("confirmation_status"),
            summary=card.get("summary"),
        )
        check(card["category"] == "technical", f"case B category {card['category']}")
        check(card["department"] == "support", f"case B routed to {card['department']}, not support")
        check(card["priority"] == "high", f"case B priority {card['priority']}")
        evidence = ((card.get("priority_evidence") or {}).get("text") or "").casefold()
        check("через час" in evidence, f"case B priority evidence: {evidence!r}")
        check(card["confirmation_status"] == "confirmed", "case B card is not confirmed")
        devices = (card.get("facts", {}).get("devices") or {}).get("value", "").casefold()
        check("телефон" in devices and "ноутбук" in devices, f"case B devices fact: {devices!r}")
        since = (card.get("facts", {}).get("since") or {}).get("value", "").casefold()
        check("вчера" in since, f"case B lost the 'since yesterday' fact: {since!r}")
        secondary = card.get("secondary_needs") or []
        connection = [n for n in secondary if n.get("category") == "connection"]
        check(connection, "case B lost the mother's connection need")
        check(connection[0].get("status") == "pending", f"case B connection need status {connection[0].get('status')}")
        check(card.get("customer") is None and card.get("contract") is None, "case B invented customer/contract data")
        check(card.get("address_check") is None, "case B mixed an address check into the client's own fault")
        check("address" not in (card.get("facts") or {}), "case B mixed an address fact into the technical card")

        decline = event(api, call_id, "speech.final", "Нет, спасибо")
        trace.append(decline)
        check(decline["state"] == "handoff_ready", f"case B decline state {decline['state']}")
        cards = cards_for(api, call_id)
        check(len(cards) == 1, f"case B created a second confirmed card: {len(cards)}")
        drafts = drafts_for(api, call_id)
        extra["drafts"] = [{"category": d.get("category"), "confirmation_status": d.get("confirmation_status")} for d in drafts]
        for draft in drafts:
            check(draft.get("category") == "connection", f"case B unexpected draft category {draft.get('category')}")
            check(draft.get("confirmation_status") == "unconfirmed", "case B draft is marked confirmed")

        connected = event(api, call_id, "handoff.connected", request_id=card["id"])
        trace.append(connected)
        check(connected["state"] == "handoff_connected", f"case B handoff state {connected['state']}")
        card = api.ok("GET", f"/v1/crm/requests/{card['id']}")
        check((card.get("handoff") or {}).get("status") == "connected", "case B handoff card not connected")

        card = employee_continue(
            api,
            card["id"],
            "Здравствуйте! Вижу, что связь пропадает со вчерашнего дня. Проверяю линию — роутер не трогайте, пожалуйста.",
        )
        extra["employee_status"] = card.get("status")
        session = api.ok("GET", f"/v1/calls/{call_id}")
        extra["decisions"] = session.get("decisions")
        extra["turn_ms"] = [t["_ms"] for t in trace]
        extra["total_ms"] = round((time.perf_counter() - start) * 1000, 1)
        extra["pass"] = True
        return record("B", "Две квартиры, один звонок (официальный)", call_id, trace, extra)
    except Exception as exc:  # noqa: BLE001 - report the actual failure
        extra["turn_ms"] = [t["_ms"] for t in trace]
        extra["total_ms"] = round((time.perf_counter() - start) * 1000, 1)
        extra["pass"] = False
        extra["error"] = str(exc)
        return record("B", "Две квартиры, один звонок (официальный)", call_id, trace, extra)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8100")
    parser.add_argument("--output", default="official-cases.json")
    args = parser.parse_args()
    api = Api(args.url)
    health = api.ok("GET", "/health")
    if health.get("data") != "synthetic_demo":
        raise SystemExit(f"refusing: health does not look like an isolated Core: {health}")

    case_a(api)
    case_b(api)
    passed = sum(1 for c in CASES if c.get("pass"))
    report = {
        "mode": "synthetic_text_http_real_ai",
        "live_sip": False,
        "url": args.url,
        "health": health,
        "passed": passed,
        "total": len(CASES),
        "disclaimer": "Synthetic text events against an isolated Core; not a live SIP call and not evidence of STT/TTS quality.",
        "cases": CASES,
    }
    Path(args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    for c in CASES:
        print(("PASS" if c.get("pass") else "FAIL"), c["id"], c["title"], c.get("error", ""))
    print(f"{passed}/{len(CASES)} official cases; report: {args.output}")
    return 0 if passed == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
