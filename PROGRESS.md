# PROGRESS — SkyNet Signal integrated demo

**Last updated:** 2026-11-28 19:35 (Europe/Moscow, UTC+3)
**Working directory for integration assets:** `/home/kate/skynet-signal`
**Rule of record:** P0 complete. P1 (voice speed + STT quality) and P2 (three
diagnostic guides) are implemented, regression-tested, committed and merged to
`main` (Core `ee1ce08`, AI `029383b`, Voice `dd4bf3b`; all pushed). One manual
live SIP call
on the final P1 build succeeded (18:08, card created). The first live P2 call
(18:28) escalated to a card with `diagnostics` (§11); a second call (18:44) proved
that full-duplex on laptop speakers cuts the agent with its own echo, so the demo
profile is back to half-duplex. The resolved P2 branch is still synthetic-only.
Text/API, browser and synthetic-audio evidence below is labelled by type.

## 1. Repository inventory (actual, not assumed)

| Module | Branch | HEAD | Working tree |
|---|---|---|---|
| Core | `main` | `ee1ce08 feat: P2 diagnostic guides with expanded step answers` | clean; pushed |
| AI | `main` | `029383b feat: P2 guide lookup, speed-up slot and JEV timeout cap` | clean; pushed |
| Voice | `main` | `dd4bf3b voice: align half-duplex diagnostics and expanded step answers` | clean; pushed |
| CRM | `integration/core-api` | `75b1f5d feat: integrate CRM operator and supervisor with Core API` | clean; committed locally, not pushed |

Core P1/P2 edits are described in §9 and §10. AI changes are the P0 provider
guard, P1 compose defaults, and P2 guide data/selection plus `/v1/guide`. Voice
P1/P2 are in `dd4bf3b`. The three feature branches were fast-forwarded into
`main` and pushed; CRM remains local.

## 2. P0 checklist

| ID | Status | Evidence |
|---|---|---|
| P0-01 Inventory / backup | **PASS** | HEADs above; SQLite backup at `/home/kate/.local/state/skynet-backups/core-20261128-155003.sqlite3`, 102,400 bytes, `PRAGMA integrity_check = ok`; backup dir mode 700 |
| P0-02 CRM restart | **PASS** | Exactly one `serve_crm.py` server; run by `start.sh` with PID file and log; `/v1/crm/stats`, `/v1/crm/requests`, `/v1/rules`, `/manager.html`, `/js/core-api.js` return 200 |
| P0-03 Operator read | **PASS** | Playwright 27/27 checks: 3 real UUID cards, exact counters, search, status/department filter, context, sources, no demo names, composer available at 1440×1024 |
| P0-04 Operator writes | **PASS** | Playwright/API 28/28: take in work, employee turn, reload persistence, duplicate `event_id` idempotency, callback note, successful resolve, invalid terminal transition rejected, closed-card menu |
| P0-05 Manager read | **PASS** | Playwright 38/38: 3 real cards, real stats, UUID search, department/status filters, reset, board scroll, CSV, case modal with AI/client/employee history, reviewed card prioritised as “Проблема” |
| P0-06 Reviews / rules | **PASS** | Two real reviews on card `42384b2b…`; rule draft `549ddfd3…`; isolated proof 7/7; live activation, new synthetic call `qa-rule-proof-0b5c3ca0` asked “Когда началась проблема?”, then `retire` with real reason; history UI 7/7; no active rules remain |
| P0-07 Proxy / UI resilience | **PASS** | Proxy negative suite 17/17: unknown path 404, wrong Host/Origin 403, wrong content type 415, empty/oversized body 413, bad query 400, traversal/static escape/directory listing 404, PUT 501, valid static/API 200, upstream timeout 502 in ~7 s, upstream unavailable 502 |
| P0-08 Regression | **PASS** | Core 54/54; AI 54/54 from the rebuilt image; Voice 19/19 with `SKYNET_VOICE_HALF_DUPLEX=0` |
| P0-09 Official case A | **PASS (synthetic text HTTP; live SIP not run)** | 2/2 official text cases passed on an isolated Core with the real AI endpoint; A card `61f368fe…` in disposable DB: technical/support, confirmed, phone+laptop, payment only as client report, handoff connected, employee continued in_progress |
| P0-10 Official case B | **PASS (synthetic text HTTP; live SIP not run)** | B card `ce20a991…`: technical/support, high priority, “через час” evidence, phone+laptop, “со вчерашнего дня”, mother’s connection kept as pending secondary need/unconfirmed draft, no address/contract mixing, one confirmed card |
| P0-11 Unified start/status/stop | **PASS** | `start.sh` / `status.sh` / `stop.sh`; full stop→start cycle preserved 3 cards, reviews, retired rule, Core DB and 604.7 MB model volume; duplicate start did not launch a second CRM |
| P0-12 Docs / commits | **PASS** | `README.md`, `DEMO.md`, `QA_REPORT.md`, `LIMITATIONS.md`; CRM README updated for live Core integration; CRM commit `75b1f5d` on `integration/core-api` after `git diff --check`, syntax checks and staged-content review; not pushed |

## 3. Actual test runs (fresh, this session)

| Suite | Command / environment | Result |
|---|---|---|
| AI unittest | `docker run --rm --entrypoint python skynet-ai-v01-ai -m unittest discover -s tests -v` from the rebuilt image `40d430d94cca` | **54/54 OK** in 5.36 s |
| Core unittest | tests+qa copied into the running Core container; `PYTHONPATH=/app:/tmp python -m unittest discover -s tests -v` | **54/54 OK** in 45.49 s |
| Voice unittest | `docker exec -e SKYNET_VOICE_HALF_DUPLEX=0 … python -m unittest test_skynet_voice -v` | **19/19 OK** in 0.33 s |
| Operator browser read | Playwright, 1440×1024, live CRM/Core | **27/27 PASS** |
| Manager browser read | Playwright, live CRM/Core | **38/38 PASS** |
| Official A/B text acceptance | `qa/official-cases.py` against disposable Core `127.0.0.1:8100`, real AI (`mode=jev`, confidence 0.92–0.94) | **2/2 PASS**; report `qa/official-cases-20261128-160836.json` |
| Start/stop/start | `stop.sh` then `start.sh`, no active PBX channels | **PASS**; 3 cards and retired rule still present; health summary all green |
| Post-commit CRM smoke | Playwright after `75b1f5d`: `/` and `/manager.html` | **PASS**; operator 3 rows/9 status rows/6 dept rows, manager 3 cards/9 stages, no console/page errors |
| Final healthcheck | `~/skynet-signal/status.sh` after docs and commit | **PASS**; all checks passed, 0 warnings, cards=3 |
| P2 AI unittest | rebuilt image, repo mounted, `python -m unittest discover -s tests` | **67/67 OK** in 3.9 s |
| P2 Core unittest | working tree, `.venv/bin/python -m unittest discover -s tests` | **68/68 OK** |
| P2 Voice unittest | rebuilt image, repo mounted, `SKYNET_VAD=off python -m unittest` | **44/44 OK** in 0.24 s |
| P2 RAG endpoints | live AI on `127.0.0.1:8001`, `/v1/knowledge` + `/v1/search` | **PASS**; 14 docs, `14 × 2 812`, SHA-256 match, probe top-1 correct, negative control `guide=null` |
| P2 diagnostic text acceptance | `qa/diagnostic-cases.py` against isolated Core `:8100`, real AI `/v1/guide` | **3/3 PASS**; report `qa/diagnostic-cases-20261128-1837.json` |

Earlier in the same session (before the final restart): operator writes 28/28, manager read 38/38, proxy negative 17/17, isolated rule proof 7/7, rule-history UI 7/7. Those checks are not re-counted as fresh runs above.

**Important:** the official A/B and P2 diagnostic runs are **synthetic text HTTP**, not live SIP calls and not evidence of STT/TTS quality. Both used a disposable Core database on port 8100 and the real AI HTTP endpoint. Their cards are **not** in the demo database.

## 4. Official cases — concrete evidence

Report: `/home/kate/skynet-signal/qa/official-cases-20261128-160836.json`

- **A — “Деньги дошли”**: calls `qa-official-a-478b0c85048b`, card `61f368fe-f575-43f9-9b72-dbd48023a442`.
  - State path: `identify_intent → collect → confirm → handoff_ready`; then `handoff.connected`.
  - Card: `technical` / `support` / `waiting_employee` → employee set `in_progress`; `confirmation_status=confirmed`.
  - Facts: symptom “нет доступа в интернет”, devices “телефон, ноутбук”.
  - Payment: secondary need `billing`, value “зачислен”, `source=client_report`; it was not turned into a verified primary fact and no extra billing card was created.
  - Open question: “Проверить состояние линии и уточнить характер сбоя.”
  - Employee turn persisted once despite a duplicate `event_id` retry.
- **B — “Две квартиры, один звонок”**: calls `qa-official-b-987a2a544e8b`, card `ce20a991-4919-4c07-a168-8bdefbc8bae3`.
  - State path: `identify_intent → choose_priority → collect → confirm → after_handoff → handoff_ready`; then `handoff.connected`.
  - Card: `technical` / `support`, `priority=high`, `priority_evidence` = “С моего, у меня через час встреча”.
  - Facts: unstable connection, since yesterday, goal/urgency through one hour, phone+laptop.
  - Secondary need: `connection`, status `pending`; an unconfirmed `connection` draft exists; exactly one confirmed card was created.
  - `customer`, `contract`, `address_check` are null; no address/contract was mixed into the client’s technical issue.
  - Employee turn persisted once despite a duplicate `event_id` retry.
- **Known UX gap found during exploration:** after consent, an explicit phrase such as “про подключение маме потом” was not understood as a deferral; Core started asking for the connection address. The acceptance flow used the supported explicit decline “Нет, спасибо”, which correctly reached `handoff_ready` while keeping the connection need pending. This is documented in `LIMITATIONS.md`; it is not hidden as a pass.

## 5. Unified start / stop / restart

Commands (from any directory):

```bash
~/skynet-signal/start.sh
~/skynet-signal/status.sh
~/skynet-signal/stop.sh
```

- `start.sh` checks dependencies, paths and env-file presence without printing values, starts Core/AI with `--no-build`, waits for health, starts Voice+PBX in half-duplex by default, starts or adopts exactly one CRM server, and runs `status.sh --quiet`.
- `stop.sh` signals only the CRM PID recorded in `~/.local/state/skynet-signal/crm.pid` after checking its `cwd` and command line, then `docker compose stop`s Voice/PBX and Core/AI. It never uses `down -v`; named volumes are kept. It does not touch `skynet-sip-client` or foreign containers.
- Restart proof: before stop, 3 cards (`3b691ac6…` billing/waiting, `31e519f1…` support/resolved, `42384b2b…` support/in_progress) and retired rule `549ddfd3…`; after stop volumes remained (`core.sqlite3` 110,592 bytes, model volume 604.7 MB); after start the same cards, both reviews and the retired rule were present, all health checks green. A second `start.sh` adopted PID 603332 instead of starting a duplicate.

## 6. Current live demo state (not altered for metrics)

- `/v1/crm/stats` after the P2 live calls (18:57 MSK):
  total **13**, `waiting_employee=11`, `in_progress=1`, `resolved=1`,
  `billing=2`, `support=11`, successful=1, unsuccessful=0. Live cards:
  `4114dec7-c899-4c2f-95c1-7c7ecd2d04e1` (18:28) and
  `c61601ca-89fd-4c97-a4ea-e4c7da548101` (18:51,
  `guide_internet_one_device`, `outcome=unresolved`, `answers=no/no/no`). The
  18:50 call `5cf80ac4-690c-4151-9273-c028656ad03f` resolved after step 1 and
  created no card. The original P0 cards `3b691ac6…`, `31e519f1…`, `42384b2b…`
  and `62cf63a6…` are still present; no existing card was edited or deleted.
- Rule `549ddfd3-c175-49c6-9276-3e42492b66ec`: `retired`, with `test_evidence`
  and `retire_reason`; no active rules.
- AI, Core and Voice images were rebuilt for P2. Voice health is green with
  `STT device=cuda compute=int8_float16 model=/models/large-v3-turbo`
  (~1.1 GB VRAM); AI health is `status=ok`, `jev_provider=openrouter`,
  `llm_provider=openrouter`, `llm_verified=false`. `/v1/guide` is local-only and
  read-only; it returns `{"guide": null}` when no guide matches.
- Live stack: Core/AI/Voice/PBX healthy; CRM on `127.0.0.1:8080`; PBX SIP on
  `127.0.0.1:15060/udp`; Baresip `skynet-sip-client` registered 200 OK on the
  training PBX. No ports opened externally.

## 7. Blockers / honest gaps

1. **Live P2 diagnostics: escalation and the resolved branch are proven; the
   expanded-answer fix is not.** The 18:28 call reached a card with
   `diagnostics`; 18:50 resolved after step 1 with no card; 18:51 created the
   13th card (see §11). The 18:52 router call exposed an ignored `goal`; that
   fix is covered by AI/Core tests and the live AI slot extractor, but needs one
   more live call to see the goal in the confirmation and card.
2. **Barge-in is not usable on this hardware.** The 18:44 live call in
   `SKYNET_VOICE_HALF_DUPLEX=0` produced four false `speech.interrupted` events:
   laptop speakers are heard by the built-in mic, there is no AEC, and Silero
   scores the echo above 0.7. The demo profile is back to half-duplex. Full-duplex
   needs a headset or PulseAudio echo cancellation, and must be re-tested live.
3. **STT is still noisy on some phrases.** `small` lost a negation on the 18:28
   call (“роутер не работает” → “роутер работает”). `large-v3-turbo` is now the
   live model, and the 18:50–18:53 calls transcribed short “Да”/“Нет” correctly,
   but no live call has yet tested a long expanded answer. Do not claim reliable
   recognition; existing transcripts stay unedited.
4. **Diagnostic selection is heuristic.** AI uses keywords + TF-IDF; an unusual
   phrase can pick another guide or none. Core rejects unknown/non-synthetic IDs
   and falls back to the normal dialog. A 1.5 s AI timeout is fail-open, so the
   caller gets no guide rather than a broken turn.
5. **No authentication/RBAC.** `CORE_AUTH_ENABLED=0` and the CRM role switch is
   UI only. Loopback-only demo.
6. **Core serialises AI calls under one lock.** Acceptable for one demo call; not
   a pilot concurrency claim.
7. **CRM custom Unconfirmed/deferral handling is limited** (see the case B UX gap
   above).
8. **No manual ticket creation or file upload.** UI buttons are disabled/marked;
   no fake localStorage business data.

## 8. Next step

1. **P0/P1/P2 complete, regression-tested and merged to `main`** (SHAs in §1).
   Working trees are clean; P2 docs are updated.
2. **Run one manual live call for expanded answers** following `DEMO.md` §5:
   “мощнее” → devices → at “Получилось?” say “роутер перезагрузил, стало лучше,
   но видео ещё тормозит”. Resolved/unresolved branches were already exercised
   live 18:28–19:00; record the new result in `QA_REPORT.md` §14.5.4 instead of
   presenting the replay as live.
3. `JEV_TIMEOUT=1.2` is applied (§9.4). Optional AEC/headset still needs a
   decision; without it the demo stays half-duplex.
4. Keep `~/skynet-signal/status.sh` green and the demo DB honest until the
   defense; re-run it after any restart or code change.

## 9. P1 — voice speed and STT quality (merged to main)

Goal from the review: the agent answers too slowly and mis-hears the caller.

### 9.1 Changes

| Area | Change | Why |
|---|---|---|
| Core | `JEV_ACCEPT` (defaults to `JEV_HIGH`; integration profile `0.60`) | 0.70–0.85 JEV turns used to wait for a second cloud LLM round; now accepted directly |
| Core | `core/config.py` validates `0 <= ACCEPT <= 1` | fail fast on a bad env value |
| AI compose | `JEV_ACCEPT: ${JEV_ACCEPT:-0.60}` | keeps the demo fast without changing ordinary deployments |
| Voice STT | peak normalisation (≤ +12 dB), drop `no_speech_prob` segments, drop known Whisper hallucinations | quiet handset lost word endings; line noise produced “СПОКОЙНАЯ МУЗЫКА” |
| Voice STT | hotwords for support vocabulary; deterministic fixes for known non-words (`платёшь→платёж`, `аплата→оплата`, `ноутбукс→ноутбук`, `ноутбукте→ноутбуке`) | domain words were mangled even on clean audio; only non-words are rewritten |
| Voice STT | Whisper on the RTX 2060 (CUDA `int8_float16`) with automatic CPU fallback (`SKYNET_STT_DEVICE=auto`) and a startup warm-up | CPU small cost 1.1–1.4 s per turn |
| Voice VAD | Silero VAD (bundled ONNX) gates speech; endpoint after 400 ms below 0.35; RMS remains the fallback | RMS alone could not separate line noise from quiet speech |
| Voice transport | 200 ms listen guard after TTS (`SKYNET_LISTEN_GUARD_MS`) | half-duplex tail from the speaker |
| Voice dialogue | “оба устройства” → “обоих устройствах”; short category confirmations; no duplicated open question | confirmations were 104–136 chars; the long billing question was read twice |
| Voice transport | `SKYNET_END_OF_TURN_MS` (1200), `SKYNET_OPEN_QUESTION_END_MS` (1660) | tune the pause without editing code; defaults equal the old 60/83 frames |
| Voice logs | `AUDIO rms/peak`, `STT seconds/words`, `VAD mode/probabilities` | verify mic level, gate and recognition on a real call |
| Host mic | 30% → 60% (`-31.37` → `-13.31 dB`), unmuted | 70% amplified line noise; 60% keeps peaks below clipping |
| Host GPU | `nvidia-container-toolkit` 1.20.1 from the Arch archive, `nvidia` Docker runtime, `gpus: all` for Voice | the dGPU was idle; Docker could not see it |

### 9.2 Measurements and evidence

- Fast-path unit proof: with `JEV_ACCEPT=0.60`, a synthetic 0.75 JEV result is
  accepted after **one** AI call; with the default it calls `jev` then `llm`.
- Core 54/54 with `JEV_ACCEPT=0.60`; Voice 37/37 in the rebuilt image with
  `SKYNET_VOICE_HALF_DUPLEX=0`.
- Rebuilt Core + Voice images, restarted via `start.sh`; `status.sh` all green,
  0 warnings, half-duplex, volumes preserved.
- Live manual SIP call with VAD (before the GPU/hotword build): 4 turns reached
  `handoff`. Captures 2.68/0.74/1.82/1.16 s, STT 1.31/1.10/1.36/1.22 s, Core
  0.49/**3.57**/0.38/0.02 s, TTS 0.43/0.35/0.36/0.09 s. The 3.57 s turn was a
  `Jev fallback: timeout` (see below), not STT.
- Live manual SIP call on the GPU build (17:50 MSK, call `44b4cee4…`): two
  replies, STT **0.34 s** and **0.08 s** (CPU was 1.10–1.36 s), Core 0.51 s and
  2.26 s. It stopped at confirmation because Whisper heard “Да” as **“и да”**.
- Third call (17:53 MSK, call `3c46b3f3…`): same speed (STT 0.34/0.08 s, Core
  0.46/0.33 s), but “Да” came back as Latin **“done.”**, so Core reverted to
  “Что поправить?”. Fixed in Voice: consent built from consent words + particles
  and blocked by negation; a confirmation answer with no Cyrillic is never sent
  to Core — Voice re-states the same summary locally (up to two times, also on
  “повторите/ещё раз/не поняла”); the “перескажу ещё раз” promise is replaced
  by the honest “обращение пока не создаю. Что нужно изменить?”.
- Fourth call (18:00 MSK, 23 s, build with the consent fix but before the
  empty-capture re-ask): first reply STT **0.36 s** (5 words), Core 0.50 s,
  then three confirmation captures of 1.20/0.64/0.72 s with STT 0.01/0.01/0.07 s
  and **`words=0` in all three** — the call ended on “Я вас не слышу…”. The
  recurring `peak=32124` even without words is the line transient, not mic
  clipping. Synthetic check: “Да” alone transcribes fine (0.29 s), but cropped
  to ≤200 ms gives no segments, and mixing it with the tail of the prompt gives
  “и сдаст” / “листу, да” / “и ста” — the same damage as “и да” and “done.”.
  Short consent is masked by our own TTS tail (no AEC); the rebuilt 37/37 build
  re-states the summary on an empty capture instead of staying silent.
- Fifth call (18:08 MSK, 18 s, build with the verdict + empty-capture re-ask,
  37/37): first reply STT **0.36 s** (4 words), Core 0.51 s; «Да» capture 1.10 s,
  STT **0.08 s**, Core 0.03 s, `state=handoff_ready`. Card created at 18:08:39:
  technical/support/normal, `confirmation_status=confirmed`,
  `waiting_employee`. `status.sh`: cards 10 → 11, support 8 → 9, 0 warnings.
  First live end-to-end success after the fixes; the peak stayed 32124, again
  showing the line transient rather than mic clipping.
- JEV latency audit from the AI log: 11 `Jev fallback: timeout` events, 10 of
  them in one 16:05–16:07 burst, plus one at 16:38. A timeout costs the full
  `JEV_TIMEOUT=2.8 s` and then local policy decides; normal Core turns are
  0.38–0.49 s. This is the only remaining multi-second pause seen live.
- GPU STT (RTX 2060, `int8_float16`, on AC): `encode` 0.006 s, full `transcribe`
  **0.10–0.20 s** on the same synthetic clips that took 1.9–2.3 s on CPU. On
  battery (3%, GPU P8 at 300 MHz) the same run was 0.85–1.3 s — the laptop must
  be on mains for the demo.
- Hotword/correction A/B, synthetic 20 clips (5 phrases × clean/15/10/7 dB),
  GPU: **21/132 word errors (15.9%) baseline → 9/132 (6.8%)** with hotwords and
  non-word fixes. CPU run: 22 → 14 raw, 18 → 12 with fixes. Single runs, no WER
  claim; the noise is synthetic, not real callers.
- Synthetic A/B (real AI, isolated DB): 2/2, Core 375–566 ms per turn; report
  `qa/official-cases-20261128-p1fast.json`.
- Playwright smoke on the live CRM: 7/7, board/list counts match Core
  (`cards=10` at the time of writing), no console errors.
- Whisper thread benchmark on synthetic 8 kHz audio (model warmed per config):
  2/4/6/8 threads = 3.21/2.78/3.49/3.96 s per phrase → kept 4. Beam 5 stayed:
  after warm-up it was equal or slightly faster than beam 1 on three phrases
  (10 dB SNR: 1.77 vs 1.83 s; 15 dB SNR: 2.02 vs 2.17 s), same text.
- STT SNR bench (five synthetic TTS phrases resampled to 8 kHz, beam 5): every
  phrase came back **non-empty** at clean/20/15/10/7 dB. Word errors grow with
  noise: «платёж» → «платёшь» already at clean, «Ленина» → «Лемина» at 10 dB,
  «Со меня» / «ноутбукте» at 7 dB. At 10 dB 3 of 5 phrases had a word-level
  error, at 7 dB 2 of 5. Empty transcripts did not occur in this run; 5 dB was
  not tested. This is synthetic audio, not a claim about real callers.

### 9.3 Not proven yet

- No live SIP call on the final consent/local-reask build: the 17:53 call
  confirmed speed but “Да” came back as “done.”, which is now handled locally.
  One more short call is needed to see a card actually created.
- Short answers remain the weak spot: Whisper produced a particle (“и да”) and
  Latin junk (“done.”) for the same one-word reply. Consent parsing is tolerant
  and Latin junk is re-asked, but a genuine “нет” written in Cyrillic still
  reaches Core's “Что поправить?” branch; its wording is a separate change on
  `main`.
- GPU speed depends on mains power. On battery at 3% the dGPU sat at 300 MHz of
  2100 and the gain shrank to ~2×. Keep the charger connected for the demo.
- The threshold change is a deliberate speed/accuracy trade-off; see
  `LIMITATIONS.md` §1.7. Revert with `JEV_ACCEPT=0.90`.
- `JEV_TIMEOUT` was lowered from 2.8 s to 1.2 s with approval (§9.4); AI was
  recreated and reports `JEV_TIMEOUT=1.2`.
- Changes are committed on `main` (`ee1ce08`/`029383b`/`dd4bf3b`) and pushed.

### 9.4 Decision — cap `JEV_TIMEOUT` (applied)

`JEV_TIMEOUT` was 2.8 s in `/home/kate/skynet-ai-v01/.env`, so a provider stall
turned one turn into ~3.5 s (2.8 s wait + local policy). The cap was lowered to
1.2 s with user approval on 2026-11-28, bounding the worst case at ~1.9 s: the
answer that misses the cap would have been discarded anyway, because a timeout
already falls back to local policy. Risk: a correct JEV answer arriving between
1.2 and 2.8 s would no longer be used; such an answer has not been observed
(normal turns are 0.38–0.49 s). AI was recreated and `printenv JEV_TIMEOUT`
reports `1.2`; deployed replays measured 467 ms and 389 ms per turn. Rollback:
set `JEV_TIMEOUT=2.8` and restart AI.

## 10. P2 — diagnostic guides (merged to main)

Goal: the agent handles a more complex dialog — consults the AI knowledge base,
walks the caller through at most three basic internet checks, and either closes
the issue or hands it to support with structured evidence.

### 10.1 Scope and contract

- Three synthetic educational guides: internet on one device, internet on all
  devices/router, slow Wi-Fi. Maximum **3 steps**, maximum 300 characters per
  step. They are marked `kind=guide`, `synthetic=true`, `approved=false` and are
  **not** SkyNet policy.
- Core owns the dialog and keeps its own allowlist (`core/guides.py`,
  `GUIDE_IDS`). It never speaks an unknown ID or a non-synthetic guide, even if
  AI returns one.
- AI selects a guide from its TF-IDF knowledge base through a read-only
  `POST /v1/guide`; no cloud call and no write to the knowledge base. Timeout is
  1.5 s and failure is fail-open: the normal dialog continues without a guide.
- Each step is asked as “do X → получилось?”. “Да/помогло/получилось” resolves
  the issue, sets it to `clarified` and ends the call **without a card**.
  “Нет/не помогло” advances; after the last step Core asks for confirmation with
  the note “Удалённая диагностика не помогла.”
- A failed diagnostic card keeps the existing `recommendation` and
  `open_questions` blocks and adds `diagnostics`:
  `guide_id`, `title`, `outcome`, `steps`, `answers`.
- Natural phrases are accepted: “Секунду, проверяю” is a wait request, not an
  answer; “Помогло, спасибо” is a yes; “Помогло, но снова пропало” stays open and
  is re-asked.

### 10.2 Changes

| Area | Change | Why |
|---|---|---|
| AI data | 3 guide documents in `data/knowledge.json` (14 total), all `synthetic` | educational content, no policy claim |
| AI selection | guide rules in `retrieval.py`, slow-symptom extraction in `slots.py` | one device / all devices / slow Wi-Fi are distinguishable |
| AI API | `POST /v1/guide`, models and `Service.guide` | read-only, local, 1.5 s Core timeout |
| Core | new `core/guides.py` allowlist and step bounds | Core stays the dialog owner and cannot be steered to arbitrary text |
| Core | `HTTPAI.guide`, `MockAI.guide`, `troubleshoot` state, resolved/unresolved flow, `diagnostics` card block | guide flow without changing the existing API contract |
| Core | tolerant `wait_request` and `troubleshoot_answer` | human phrasing must not be treated as an unclear answer |
| Voice | `troubleshoot_result_text`, failure note, `troubleshoot` in open-question states, 60/120 s idle windows, tolerant wait matcher | step rendering and enough time for a caller to walk to the router |
| Deploy | Core, AI and Voice images rebuilt; containers recreated without `down -v`; health green, `STT device=cuda` | the live stack must run the final P2 code, not an older image |

### 10.3 Evidence

- Unit suites: AI **57/57**, Core **58/58**, Voice **41/41**.
- Direct `/v1/guide` checks: one device → `guide_internet_one_device`;
  phone+laptop → `guide_internet_all_devices`; slow video → `guide_slow_wifi`;
  “как оплатить интернет” → `null`.
- Synthetic text E2E: `qa/diagnostic-cases.py`, report
  `qa/diagnostic-cases-20261128-1837.json`, **3/3 PASS** against an isolated Core
  on `127.0.0.1:8100` with the real AI endpoint and a disposable database.

| Case | `call_id` | guide | outcome | answers | card |
|---|---|---|---|---|---|
| A: step helped | `qa-diag-a-2187447fcb08` | `guide_internet_one_device` | `resolved` | `['yes']` | none |
| B: 3 steps failed | `qa-diag-b-c42b521e5308` | `guide_internet_all_devices` | `unresolved` | `['no','no','no']` | `116875bf-9310-4f7f-b25b-164321da2166` |
| C: slow Wi-Fi, step 2 helped | `qa-diag-c-bc22c9b2f878` | `guide_slow_wifi` | `resolved` | `['no','yes']` | none |

- Case A also checks the wait phrase: “Секунду, проверяю” → “Конечно, я подожду…”,
  state and step number unchanged, no answer recorded.
- Case B card: `technical` / `support` / `waiting_employee`,
  `confirmation_status=confirmed`, `recommendation` and `open_questions` intact,
  `diagnostics.guide_id=guide_internet_all_devices`, `outcome=unresolved`, three
  steps and `no/no/no`. The card was created only after “Да”.
- Text E2E speed: first turn 294–376 ms including AI analysis and guide
  selection; later steps 1.6–2.4 ms because Core speaks them locally. This is not
  a live-channel latency measurement.

### 10.4 Defects found and fixed

The first acceptance run was 2/3. Both failures were product gaps, not test
artefacts:

1. “Секунду, проверяю” was not recognised as a wait request; Core re-asked
   “получилось или нет?”. Added a tolerant matcher in Core and Voice;
   “минуту назад всё работало” is still not treated as waiting.
2. “Помогло, спасибо” was treated as unclear because Core compared the whole
   string. Added marker-based parsing with protection for “помогло, но снова
   пропало”: that remains open and is re-asked.

After the fixes: E2E **3/3**, Core **58/58**, Voice **41/41**.

### 10.5 Not proven yet

- **At the time of the text E2E there was no live SIP diagnostic call.** Since
  then the live calls in §11 / §14.5–14.5.2 covered escalation, the resolved
  branch and the ignored-goal defect; long expanded answers and the goal fix are
  still not proven live.
- Guide selection is heuristic. An unusual phrase can choose another guide or
  none; Core rejects an unknown/non-synthetic ID and falls back to the normal
  dialog. No semantic accuracy claim is made.
- Diagnostics do not check the line, billing or equipment. `resolved` means the
  caller said it helped, not a confirmed service recovery.
- Natural answers and the wait path are unit/text-tested only; a short “Да” can
  still be masked by the TTS tail (no AEC).
- Changes are committed on `main` and pushed; the demo DB and runtime are
  unchanged by the merge.

## 11. P2 live calls and audio fixes (2026-11-28 18:28–18:53)

The first live P2 call ran through Baresip (`sip:700@127.0.0.1:15060`) in the
half-duplex profile, mic 60%. It escalated correctly and created card
`4114dec7-c899-4c2f-95c1-7c7ecd2d04e1` (`guide_internet_all_devices`), but the
recognition and the guide flow exposed four defects the synthetic run could not:

1. **Mic clipping.** Every capture had `peak=32124` and `hot` up to 6186 of
   ~32 000 samples at 60%. Frames with more than half the samples railed count as
   silence, so a loud sentence ended after ~0.9 s and a short “Да” arrived as
   `words=0`.
2. **Tight windows.** Open questions ended after a 900 ms pause and a turn was
   capped at 8 s, so a full explanation was cut; Core saw 4–7 words.
3. **Guide collapsed on step 1.** Two `unclear` answers ended the guide; the
   card listed 3 steps but only `step 1` twice. Steps 2 and 3 were never offered.
4. **`small` loses meaning.** “роутер не работает” was recognised as “роутер
   работает”; “вай-фай включён” as “Wi-Fi в ключах”.

Fixes applied (no data deleted, no card edited):

| Area | Change |
| --- | --- |
| Host mic | 60% → 45% (−21 dB); clipping gone in arithmetic, to be confirmed by `hot=0` on the next call |
| Voice timing | `SKYNET_OPEN_QUESTION_END_MS=1600`, `SKYNET_MAX_UTTERANCE_MS=16000` in `voice.env`; the cap is now passed by compose |
| Core guide | unclear is re-asked once, recorded, and the guide moves to the next step; one result per step (`record_step`) |
| Voice barge-in | `SKYNET_BARGEIN_MIN_MS=350`, `SKYNET_BARGEIN_VAD=0.7`; lead buffer grows to keep the whole interrupting phrase |
| Voice profile | `SKYNET_VOICE_HALF_DUPLEX=1` in `voice.env` after the 18:44 call (full-duplex on speakers cut the agent); `start.sh` reads the mode from that file so a plain restart keeps it |
| STT | `SKYNET_WHISPER_MODEL=/models/large-v3-turbo` (1.62 GB in the models volume, loaded on the GPU) |

Tests after the changes: Core **59/59**, Voice **44/44** (the barge-in test
asserts the 350 ms guard; three new tests cover echo fragments). `status.sh`:
all green, 0 warnings, `cards=12`.

Second live call (`8460ee15-e030-466f-b45b-c26b93da0f7a`, 18:44, full-duplex,
mic 45%, turbo) proved the profile was wrong for this hardware: Core received
four `speech.interrupted` events although the caller did not interrupt. The
agent's 8.24 s step prompt was cut after ~2 s; the captured echo was transcribed
as its own tail (“подключение.”, “отключайтесь.”, “или нет.”, “загрузитель.”) and
Core accepted it as answers. The guide walked all three steps, but the call
ended before confirmation and no card was created (DB stayed at 12). Fixes:
profile back to half-duplex, `repeated_prompt` now compares word stems and
accepts short fragments (real “не помогло”/“нет”/“да” still pass), and the log
has an explicit `BARGE-IN` line. AEC or a headset is still required for
full-duplex.

Synthetic model check (same five phrases, Silero TTS @ 8 kHz, one GPU;
`qa/stt-model-comparison-20261128.txt`): turbo restored all negations that
`small` dropped (“роутер не работает”, “не работает интернет”), but still wrote
“Помогло” as “Помогу” in the gratitude phrase. This is TTS, not a live call.

Two more live calls after the half-duplex switch (turbo, mic 45%):

- 18:50:56 `5cf80ac4-690c-4151-9273-c028656ad03f` — “не работает интернет на
  ноутбуке” → one-device guide → step 1 → “Да” → `outcome=resolved`, call ended,
  no card. First live evidence for the resolved branch.
- 18:51:31 `51e87b66-6857-4fca-8b96-430aa708de58` — “не работает интернет на
  телефоне” → three “Нет” → confirmation → “Да” → card
  `c61601ca-89fd-4c97-a4ea-e4c7da548101` (`technical`/`support`,
  `guide_internet_one_device`, `outcome=unresolved`, `answers=no/no/no`).
  DB 12 → 13.

The 18:52:32 call `e1199234-a293-473b-ac4b-7680213f79b6` exposed a product
defect: the agent repeated “Что именно нужно выяснить по оборудованию?” verbatim
after the caller explained “нужен роутер мощнее, потому что интернет медленный”.
AI treated “медленный” as a separate `technical` issue, so the pending `goal`
branch (`not intents`) was skipped; `equipment.goal` stayed empty and Core
re-asked. `negation.py` also read “мне надо/мне нужен” as “не надо” because the
`не` had no word boundary. No card was created (DB stayed 13).

Fixes: AI fills a pending `goal` from a substantive answer and treats a soft
speed complaint (“медленно, потому что…”) as the reason, not a second issue,
while a hard fault (“постоянно пропадает”) still opens `technical`; `\b` before
`не` keeps “мне надо купить роутер” a request; Core rephrases a repeated `goal`
question instead of repeating it. Tests: AI **62/62**, Core **62/62**, Voice
**44/44**. AI/Core images were rebuilt and recreated; `status.sh` all green,
0 warnings, `cards=13`.

The 19:00:19 call `d19085a7-211c-4f6a-bce7-0d5d68b69ba1` exposed a second
comprehension defect: “хочу интернет сделать более мощным” fell through the
slots, JEV said `other`, the cloud LLM said `commercial`, and Core asked
“Расскажите, пожалуйста, суть предложения.” No card was created. Fix: a
`speed_up` slot needs an upgrade word plus a request cue (and excludes
router/equipment talk), producing `technical` with `symptom=низкая скорость` and
`goal=сделать интернет быстрее`; Core acknowledges it and asks which devices are
affected before the slow-Wi-Fi guide. Verified through the deployed AI and a
Core replay of the exact phrase, not a new live call. Tests: AI **65/65**,
Core **63/63**, Voice **44/44**; images rebuilt, `cards=13`.

Identity is still `unverified` by default and the model has no operator role;
equipment appears only from a verified demo contract snapshot or the caller’s
own words. The 19:00 call carried no caller phone, so neither was known.

Expanded answers to “Получилось?” are now handled instead of re-asked. Core
classifies `yes` / `no` / `partial`: “роутер перезагрузил, интернет появился”
is a yes; “скорость такая же” is a no; “стало лучше, но видео ещё тормозит” is
partial. A partial result advances to the next step without closing the issue,
and a partial result on the last step escalates with “Диагностика помогла
частично.” A truly unclear answer gets an open “что изменилось” question rather
than a verbatim yes/no re-ask. Voice still passes contrast/expanded replies to
Core unchanged. Verified through the deployed Core on port 8000 with the same
AI service (replay, not a live call): expanded yes → `ended`, no card,
`outcome=resolved`; partial → step 2 with acknowledgement; last-step partial →
confirm with the partial note. Tests: Core **68/68**, AI **65/65**, Voice
**44/44**; Core image rebuilt and recreated without `down -v`; `status.sh` all
green, `cards=13`.

With the same approval, `JEV_TIMEOUT` was lowered from 2.8 s to 1.2 s (see
§9.4). AI was recreated; `printenv JEV_TIMEOUT` reports `1.2`. Deployed replays
after the change took 467 ms and 389 ms per turn and still produced the expected
“мощнее” → devices → guide flow.

Still unproven: the 18:52 and 19:00 fixes need live re-tests; expanded answers
are verified through a deployed replay but not yet on a live call; barge-in on
speakers (no headset) is untested.

The RAG surface is now inspectable instead of asserted. AI exposes read-only
`GET /v1/knowledge` (documents, kind/category stats, SHA-256, index shape) and
`POST /v1/search` (top-4 with scores plus the selected guide, `null` when the
query is not diagnostic). Both require the service token and never call an
external backend; tests grew to **67/67**. The corpus is 14 documents (11 684
bytes), hash `310613b9…0bb2` matches the file on the host and the bytes loaded
in the container, and the TF-IDF matrix is `14 × 2 812`. Three live probes:
“нет интернета на телефоне” → `guide_internet_one_device` 0.3635,
“медленно грузит видео” → `guide_slow_wifi` 0.4512, “какие способы оплаты” →
`payment_methods` 0.6154 with `guide=null`. Four of 13 CRM cards carry
`knowledge_refs` or `diagnostics.guide_id`.

`~/skynet-signal/rag` adds a loopback-only visual panel on 8090: live corpus
stats, host/container hash comparison, top-4 search, the three probes, the
pipeline from corpus to CRM card, the Core allowlist and expandable document
rows. The token stays server-side. This is a local lexical RAG (JSON + TF-IDF
in memory), not an external vector database, and the panel does not prove answer
quality. AI commit `690a572` is on `main`; docs were updated with the endpoints,
the 67-test count and panel instructions.
