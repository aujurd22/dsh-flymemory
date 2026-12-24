# dsh-flymemory

English | [中文](README.zh.md)

[![npm](https://img.shields.io/npm/v/dsh-flymemory)](https://www.npmjs.com/package/dsh-flymemory)
[![Listed on dsh-plugin.org](https://dsh-plugin.org/badges/listed.svg)](https://dsh-plugin.org/plugins/aujurd22/dsh-flymemory)

Long-term memory for [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) —
the kind that also remembers **what changed**.

You know the feeling. New session, and you explain the project again: what it is, what
we decided, what we tried, what broke. Ten minutes later the model confidently hands you
a plan you abandoned three weeks ago, because that plan is still in its memory and
nothing in the store knows it stopped being true.

That last part is what this plugin is about. Most memory tools solve "remember more".
This one also solves "stop believing the old version".

## Try it

Three ways in, same plugin:

```bash
npm i dsh-flymemory          # command line, always the newest version
```

- **Inside DSH**: sidebar → Plugins → Market → search `flymemory` → install.
  (The market index syncs once a day, so a release from today may still show
  yesterday's number; `npm i dsh-flymemory@latest` gets it immediately.)
- **Web**: the listing on [dsh-plugin.org](https://dsh-plugin.org/plugins/aujurd22/dsh-flymemory)
  and [awesome-dsh-plugin.com](https://awesome-dsh-plugin.com/p/aujurd22/dsh-flymemory/).

Then check it:

```bash
dsh-flymemory status         # is it running, where is the library, what is in it
```

And in DSH just ask something you discussed in another session. If it answers with
context you didn't give it, it's working.

Two things happen on install:

- the first start takes **~10–13 seconds** (the embedding model loads); after that the
  service stays up and answers in milliseconds;
- the very first install also downloads a **915 MB** multilingual embedding model, once.

Everything stays on your machine: one library file and one ledger, both under
`$DSH_HOME/flymemory-data`. Nothing is sent anywhere.

## What it actually does

| | what you get |
|---|---|
| **Remembers across sessions and clients** | ZCode, Qoder and DSH can share one library; each entry is tagged with the client that wrote it, so the recall can say who told whom |
| **Knows what's out of date** | when a fact changes, the old entry is *retired*, not deleted: it keeps `valid_from`/`valid_to` and the entry that replaced it, and stops showing up in normal recall |
| **Answers "why did I think that back then"** | the retired entry is still there with its dates, so the history is inspectable instead of overwritten |
| **Recalls history with updates** | a hit that replaced older states returns them together as one evidence unit (`[lifecycle: ...]`), inside the same character budget |
| **Keeps the per-turn cost small** | each turn injects a bounded index (≤1.2 KB) of pointers; the model pulls the full text only for what it needs |
| **Avoids redundant hits** | hits are selected by complementary relevance: a near-duplicate of one already chosen is penalised, so repeated memories do not crowd out distinct evidence |
| **Shows what got used** | `usegate.jsonl` records every injected pointer, whether it was expanded, recalled again, or superseded — you can finally see whether the memory is doing anything |
| **Trust-aware updates** | user-captured entries (U) cannot be silently rewritten, superseded, or lose a `state_key` to assistant/model notes (A); tool/auto/import are T |
| **Refuses untraceable literals** | dream distillation and component extraction drop URLs, paths, IPs, ports, versions, error codes and backticked identifiers absent from their cited source; merges carry a preservation certificate |
| **Keeps numeric evidence intact** | sentence chunking preserves thousands separators (`1,800` stays one number), and `flymemory_recall_block` searches a top-50 candidate pool before packing the budget |
| **Cleans up after itself** | daily pass: merge duplicates with the model, retire stale state, fold groups, shrink the file; a merge must preserve numbers, dates, URLs and paths |

## v2.0: state timeline + quarantine

v2.0 adds the two mechanisms that the local synthetic memory study showed matter most once a fact is updated more than once:

- **Versioned state timeline sidecar** — `flymemory_state_resolve(state_key, mode, at_time, min_trust)` resolves `current` (latest version), `initial` (earliest), `at_time` (version valid at a timestamp/date), or `history` (full typed chain). `flymemory_timeline_stats` reports keys, versions, trust split, overlaps and gaps. The timeline is a rebuildable projection of existing entries (`state_key`/`state_value`/`valid_from`/`valid_to`/`source`); the pickle format is unchanged and the original 23 tools keep their behaviour. Use `min_trust=U/T/A` to exclude lower-trust versions.
- **Quarantine for unverified writes** — `flymemory_candidate_add` puts low-confidence/candidate memories in an append-only JSONL sidecar; `flymemory_candidate_list` / `flymemory_candidate_drop` inspect or discard them; `flymemory_candidate_promote` moves a reviewed candidate into the main library as `source=auto` (trust T) with the original candidate id retained in the audit. Quarantined entries are not recalled until promoted; credentials are rejected before either path.

**Real LoCoMo10 MCP pilot (2026-12-24):** on the exact same seed42 stratified 100 QA as the external check, the v2.0 default raw path (ingest sessions via `flymemory_remember`, retrieve via `flymemory_recall_block`, same `deepseek-v4.1-flash` reader and LoCoMo judge) scored **34/100 = 34.0%** (Wilson 95% [25.5%, 43.7%]; 0 judge errors, 0 empty retrievals). This is far below the old research harness's 62% on the same questions; sampled contexts show `recall_block` packed ~22 fragmented short turns (2.4k chars) without coherent session/neighbour contexts. Standard LoCoMo supplies no structured `state_key`, so this exercises the default raw-memory path, not the new timeline resolvers. Mechanism E2E passes 48/48, but default raw retrieval is not yet competitive on real LoCoMo; report in lab workspace `locomo_v2_mcp/LOCOMO_V2_MCP_REPORT.md`.

**v2.1 recovery (2026-12-24):** same seed42 LoCoMo100, with backdated original timestamps + `force_new`, per-turn dated/speaker text, corrected `recall_block` local neighbors (raw top hits ±2 chunks in their session batch), top_k 100 and context profile 14k/900 chars/parent0.30/neighbor0.12. Retrieval-only with the old answer protocol reached **56/100 = 56.0%** (up from 34%); generic answer protocol v3.1 reached **59/100**; a multi-candidate (v2/v3/v3.1/v3.2) verifier/selector reached **63/100 = 63.0%**, Wilson 95% [53.2%, 71.8%] (repeat: +1 question over 62%, CIs overlap; not a robust claim of superiority). The 63% uses an evaluation-layer verifier with several reader calls, not a free/automatic single-call gain; pure retrieval repair has not yet reached the old 62%. Full report: `locomo_v2_mcp/V21_RECOVERY_REPORT.md` in lab workspace.

**v2.2 fresh-holdout validation (2026-12-24):** from the 1,886 LoCoMo QA not used in any tuning, a new stratified holdout100 (seed777) was frozen and run through the real MCP service. The v2.1 fine100 profile scored 50%; complex v3.1/v3.2 protocols 45/51%; multi-candidate verifier 53% — the earlier 63% was optimistic. Aligning the plugin's default context with a compact **parity format** (fine top50 with original-date labels → 3 session parents first 1500 chars → raw top2 hits ±2 neighbors, character budget scaled) plus `source=import` history replay raised the fresh holdout to **60/100 = 60.0%**, Wilson [50.2%, 69.1%], versus the old research harness **57%** on the same fresh holdout (paired old-only 5 / new-only 8; +3, not statistically significant). The effective improvement is context organization, not extra verifier calls. Default is now `parity_format=True, top_k=50`; the unvalidated v2.1 prompt additions were reverted. Full report: `locomo_v2_mcp/V22_HOLDOUT_REPORT.md` in lab workspace.

**v2.2 full LoCoMo10 (2026-12-24):** all **1,986** QA (10 conversations, no sampling, v2.2 default MCP parity context, 8 workers, 0 judge/harness errors) → **1246/1986 = 62.74%**, Wilson 95% **[60.59%, 64.84%]**. By category: Cat1 multi-hop 31.2% (88/282), Cat2 temporal 69.8% (224/321), Cat3 open-domain 36.5% (35/96), Cat4 single-hop 73.0% (614/841), Cat5 adversarial 63.9% (285/446). Conversations ranged 57.7%–70.5%. Failure attribution: 244 of 579 non-Cat5 errors were false abstentions (42%), although gold keywords were present in context for many; Cat5 abstention was correct 256/259 but non-abstaining answers only 29/187. Priority fixes: evidence-span-grounded answer/abstain protocol (reduce false abstentions without loosening adversarial checks), multi-hop/counting aggregation, adaptive retrieval for low top_sim (<0.45 accuracy 52.5% vs >=0.75 75.2%). Full report: `locomo_v22_mcp_full/FULL1986_REPORT.md` in lab workspace.

**v2.2 LongMemEval-S full500 (2026-12-25):** same500 questions, same reader/judge/answer protocol, v2.2 default parity context — **370/500 = 74.00%**, Wilson [69.98%, 77.65%], 0 errors, versus old research harness v4 **377/500 = 75.40%** (old-only27, new-only20, both350; exact McNemar p≈0.382, not significant). By type, v2.2 improved single-session-user 70/70 (+2) and temporal-reasoning 90/133 (+2), while preference (11/30), assistant (48/56), knowledge-update (68/78), multi-session (83/133) were each 2–3 lower. LongMemEval is statistically tied/1.4pp lower; LoCoMo fresh holdout was 60% vs old57%. Full report: `full500_v22/FULL500_V22_REPORT.md` in lab workspace.

**v2.3 semantic advice gate + advice protocol (2026-12-25):** a one-word semantic intent gate (not keyword matching; excludes factual questions like "What did X suggest?") routed 32/500 LongMemEval questions to the extract-user-context→generate-suggestions protocol. Results on full benchmarks: LongMemEval-S full500 **385/500 = 77.00%**, Wilson [73.11%, 80.47%] (base370, old research377; paired new-only34/old-only26, p≈0.366); preference **11/30 → 25/30**; gate TP29/30, FP3/470. LoCoMo full1986 **1249/1986 = 62.89%** (base1246; gate fired17, fixed3, regressed0). `EXTRACT_PROTOCOL` now begins with the semantic request-type gate and strengthened advice branch. Caveat: benchmark used a separate one-word LLM gate + advice protocol (no errors); the plugin prompt integrates the gate as the model's own semantic judgment, so 77.0% is the protocol result, not proof every default single-pass call reaches it. Report: `full500_v22/V23_ADVICE_REPORT.md` in lab workspace.

Why: in the synthetic memory lab, append-only attention over repeated updates dropped to ~60% current-value accuracy, while a gated current slot plus a separate initial/history layer reached 100%; at intermediate at-time queries only a full version chain + time index reached 100%, and trust-gated updates stayed at 100% even when 90% of later writes were untrusted (un-gated last-write-wins fell to 42%). These are synthetic mechanism validations, not a claim about real-world benchmark accuracy; the external LoCoMo check below remains the calibration reference.

## The three things you'll use most

```bash
dsh-flymemory doctor     # why isn't it working (python, model, port, library) in one screen
dsh-flymemory ledger     # what got injected last session, and what was actually used
dsh-flymemory wiki       # the library as a readable "current truth" page
```

And when you want it to think about itself:

```bash
dsh-flymemory dream --window 90          # distill the last 90 minutes into durable notes
dsh-flymemory dream --reorganize         # the daily macro pass (see below)
dsh-flymemory dream --components-apply   # derive components + groups sidecar (raw store untouched)
dsh-flymemory organize --apply           # retire stale states, collapse exact duplicates
dsh-flymemory vacuum --older-than 30     # physically shrink the file
```

## Why not just a note table with cosine search

A note table stores text and finds similar text. That covers half the job. The other
half is knowing which of those notes is still true.

| | note table + cosine | dsh-flymemory |
|---|---|---|
| a fact changed | old and new both come back | the old one is retired and hidden from recall |
| the same thing said twice | piles up | length-tiered dedup merges or strengthens |
| "what is X *now*" | you write the query | `state_key` keeps the current value plus its chain of previous values |
| age | everything looks equally fresh | power-law decay weights by retention |
| where it came from | lost | `source` and `app:<name>` on every entry |
| did it help | unknown | the usage ledger |

## Waking up once a day

A per-window pass can't see that two topics are the same thing. A whole-store rewrite
can, but it risks drift. The daily pass sits in between: it reads a bounded digest
(8 topic buckets × 12 entries), asks the model for at most three durable conclusions
plus redundant pairs, and writes them as **one** playbook entry — yesterday's playbook
is retired into it, so there is always exactly one current macro view.

On Windows it's a scheduled task at 04:30; elsewhere, a cron line:

```
30 4 * * *  dsh-flymemory dream --reorganize --reorganize-apply
```

## How well it works

Short version: on a public long-memory benchmark (LongMemEval oracle, 120 questions,
same reader and judge for every arm), this plugin's protocol scored **69.2%** where
plain retrieval scored 50.8%, using about a third of the tokens that pasting the whole
history costs. Against a widely used memory library it's a **tie** (58.3% vs 56.7%).

**LongMemEval-S pilot, 2026-12-23** (38 deduplicated questions from two stratified
20-question seeds, same `deepseek-v4.1-flash` reader/judge path as MemKernel's public
harness): the baseline FlyMemory read protocol scored **29/38 = 76.3%**; after fixing
thousands-separator chunking, widening fine-hit coverage (top 50 / ~5.95k chars),
adding ±2-chunk neighborhood context, and dated-update/arithmetic answer rules it
scored **33/38 = 86.8%** (no-memory 9/38 = 23.7%). This is a small pilot, not directly
comparable to MemKernel's 500-question result; the optimized read also costs more
(~3.7k vs ~2.5k prompt tokens per question across extract, answer and judge calls).
Five errors remain: two counting/aggregation cases, two temporal cases, and one
historical-state query. Raw rows and analysis: `lme_memkernel_eval/RESULTS.md` in the lab
workspace.

**Full-500 follow-up (same protocol, 2026-12-23):** all 500 LongMemEval-S questions completed:
**377/500 = 75.40%** (Wilson 95% [71.44%, 78.97%]; macro 5-ability 76.94%). Breakdown:
single-session-user 97.1%, single-session-assistant 91.1%, knowledge-update 89.7%,
multi-session 64.7%, temporal-reasoning 66.2%, preference 46.7%, abstention 80.0%.
Average cost was ~3,752 prompt + 148 completion tokens per question across extract/answer/judge calls.
MemKernel's self-reported fixed-128KB full-500 result is 67.80%; this is a same-dataset/same-reader/judge
comparison of our larger-context protocol, **not** a same-byte-budget comparison.

**Routed protocol v5 research (2026-12-23):** routing advice, temporal, and factual questions to different answer protocols raised the combined full-500 score to **409/500 = 81.80%** (Wilson 95% [78.18%, 84.94%]; 496/500 measured plus 4 baseline-PASS assumptions). Components: preference-mode prompt took preference 14/30 → 26/30 (router TP 30, FP 0); temporal event/date-table prompt took temporal 88/133 → 105/133, and on 39 extra non-temporal questions matched by the temporal router 30 → 33; an independent abstention verifier gate raised abs 24/30 → 29/30 while keeping 60/60 non-abs controls unchanged. The full routed result includes a separate verifier call beyond the default plugin prompt. `EXTRACT_PROTOCOL` now includes the advice, near-match abstention, and temporal-table guidance.

**External check — LoCoMo10 (frozen v5, 2026-12-23):** on a stratified 100-QA sample (same `deepseek-v4.1-flash` reader and MemKernel LoCoMo judge prompts), baseline v4 scored **62/100 = 62.0%** and routed v5 scored **61/100 = 61.0%** (0 gains, 1 regression: a Cat5 adversarial question misrouted to the preference path). The LongMemEval-S routed gain did **not** transfer to LoCoMo; treat 81.8% as an in-sample result. LongMemEval-V2 small was not run (different UI-trajectory harness/evaluators).

Things it is *not*: smarter than the model, better than reading everything when the
history is short, or good at guessing your preferences. The full numbers, the protocols
and the negative results are in [docs/COMPARISON.md](docs/COMPARISON.md) — including
one we falsified ourselves ("few but dense" notes do not work for raw conversation).

## Honest limits

- **One writer at a time.** The service serialises writes; two processes pointed at the
  same file will fight, and the second one now writes a `*.conflict-<time>` copy instead
  of silently clobbering.
- **Preferences are weak.** The benchmark says so; don't expect a profile feature.
- **Heavier than a pure-JS plugin.** Python plus a 915 MB model, versus a SQLite file.
  If you want zero dependencies, there are simpler options.
- **Recall is top-k.** An entry that is semantically distant won't come back; that's
  retrieval, not a bug we can wish away.

## Requirements

- DeepSeek Harness (this is a bundle plugin)
- Python 3.10+ with `torch` and `sentence-transformers` (the CLI finds it for you and
  `doctor` tells you if it can't)
- Node 20+

## Configuration

Set in your profile's `cordis.patch.yml`, or leave the defaults:

| key | default | what it does |
|---|---|---|
| `port` | `8791` | where the memory service listens |
| `libraryPath` | under the data dir | which library to use (point several clients at one) |
| `workingContextChars` | `1200` | size of the pointer index injected each turn |
| `workingContextRefreshMs` | `45000` | how often that index refreshes |
| `recallProtocol` | `true` | the "pull what you need" prompt section |
| `answerProtocol` | `true` | the "extract facts, then compute" section |
| `checkpointContract` | `true` | fold compaction summaries back into memory |

## Tools the model can call

29 MCP tools. The ones that matter most:

`flymemory_recall_block` (budgeted read), `flymemory_recall` (ranked search),
`flymemory_remember`, `flymemory_supersede` (retire a fact), `flymemory_state_lookup`,
`flymemory_wiki` (current-truth page), `flymemory_organize` (housekeeping),
`flymemory_vacuum` (shrink), `flymemory_redact` (scrub a secret, keep the audit),
`flymemory_digest`, `flymemory_clusters`.
`flymemory_state_resolve` (current/initial/at-time/history timeline), `flymemory_timeline_stats`,
`flymemory_candidate_add/list/drop/promote` (quarantine + review).

## Data layout

```
$DSH_HOME/flymemory-data/
  flymemory_v3.pkl                the library (single file; format unchanged in v2.0)
  flymemory_v3.candidates.jsonl   append-only quarantine events (new in v2.0)
  usegate.jsonl                   injection → use ledger
  dream.json                      optional free-endpoint keys for `dream` (local only)
```

## License

MIT. The engine lives in [aujurd22/flymemory](https://github.com/aujurd22/flymemory); this
package vendors it under `python/flymemory/` and wires it into the harness.
