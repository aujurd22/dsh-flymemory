#!/usr/bin/env python3
"""Retrieval-only comparison of the store's channels and (optionally) embedders.

Builds the same per-question stores the answer benchmark uses, then scores
retrieval against the benchmark's gold answer_session_ids. No LLM reader or
judge is involved, so this is cheap enough to run for every candidate embedder.

Usage:
  python scripts/eval_retrieval.py --sample 30 --out reports/retrieval_current.json
  FLYMEMORY_MODEL=ibm-granite/granite-embedding-97m-multilingual-r2 \\
      HF_HUB_OFFLINE=0 python scripts/eval_retrieval.py --sample 30 --out reports/retrieval_granite.json
"""
import argparse
import datetime
import json
import os
import random
import re
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "python"))

from flymemory.v3 import SmartMemory, _embed, split_chunks  # noqa: E402


def parse_date(text):
    match = re.match(r"(\d{4})/(\d{2})/(\d{2})", text or "")
    if not match:
        return time.time()
    year, month, day = (int(part) for part in match.groups())
    return datetime.datetime(year, month, day).timestamp()


def build_store(record):
    memory = SmartMemory(n_bits=4096, decay_tau=2592000.0)
    id_to_session = {}
    for index, (date_text, session) in enumerate(zip(record.get("haystack_dates", []),
                                                     record.get("haystack_sessions", []))):
        stamp = parse_date(date_text)
        for turn in session:
            role = turn.get("role") or "user"
            content = (turn.get("content") or "").strip()
            if not content:
                continue
            for chunk in split_chunks(f"[{date_text}] {role}: {content}"):
                result = memory.remember(text=chunk, source="import", timestamp=stamp)
                mid = result.get("memory_id")
                if mid is not None:
                    id_to_session[mid] = index
    return memory, id_to_session


def first_hit_rank(ordered_indices, memory, id_to_session, gold_sessions):
    for rank, idx in enumerate(ordered_indices, 1):
        mid = memory.memories[int(idx)].memory_id
        if id_to_session.get(mid) in gold_sessions:
            return rank
    return None


def subset_sessions(record, max_sessions):
    """Keep the gold sessions plus a few distractors so retrieval is not trivial."""
    sessions = record.get("haystack_sessions", [])
    if not max_sessions or len(sessions) <= max_sessions:
        return record
    ids = record.get("haystack_session_ids", [])
    gold = set(record.get("answer_session_ids", []))
    gold_indices = [i for i, sid in enumerate(ids) if sid in gold]
    other_indices = [i for i in range(len(sessions)) if i not in set(gold_indices)]
    rng = random.Random(str(record.get("question_id", "")))
    rng.shuffle(other_indices)
    chosen = gold_indices + other_indices[:max(0, max_sessions - len(gold_indices))]
    chosen = sorted(set(chosen))
    subset = dict(record)
    subset["haystack_sessions"] = [sessions[i] for i in chosen]
    subset["haystack_dates"] = [record.get("haystack_dates", [])[i] for i in chosen]
    subset["haystack_session_ids"] = [ids[i] for i in chosen]
    return subset


def evaluate_question(record, question, topk=20):
    memory, id_to_session = build_store(record)
    gold = set(record.get("haystack_session_ids", []))
    gold_indices = {i for i, sid in enumerate(record.get("haystack_session_ids", []))
                    if sid in set(record.get("answer_session_ids", []))}

    # Engine's normal hybrid ranking (dense + lexical, RRF k=60)
    hits = memory.recall(question, top_k=topk)
    rrf_rank = None
    for rank, (entry, _sim, _eff) in enumerate(hits, 1):
        if id_to_session.get(entry.memory_id) in gold_indices:
            rrf_rank = rank
            break

    # Individual channels, mirroring SmartMemory.recall's main path.
    q_texts = split_chunks(question) or [question]
    Q = np.stack([_embed(qt) for qt in q_texts])
    qn = Q / (np.linalg.norm(Q, axis=1, keepdims=True) + 1e-8)
    M = memory._emb_matrix()
    mn = M / (np.linalg.norm(M, axis=1, keepdims=True) + 1e-8)
    sim_vec = (qn @ mn.T).max(axis=0)
    lex_vec = memory._lex_scores(q_texts)
    active = [i for i, m in enumerate(memory.memories) if m.superseded_by is None]
    dense_order = sorted(active, key=lambda i: -float(sim_vec[i]))[:topk]
    lex_order = sorted([i for i in active if lex_vec[i] > 0],
                       key=lambda i: -float(lex_vec[i]))[:topk]
    return {
        "rrf": rrf_rank,
        "dense": first_hit_rank(dense_order, memory, id_to_session, gold_indices),
        "lexical": first_hit_rank(lex_order, memory, id_to_session, gold_indices),
        "gold_sessions": len(gold_indices),
        "entries": len(memory.memories),
    }


def metrics(rows, name, k=5):
    ranks = [r[name] for r in rows if r.get(name) is not None]
    hit = [r for r in rows if r.get(name) is not None and r[name] <= k]
    mrr = sum(1.0 / r[name] for r in rows if r.get(name) is not None) / max(1, len(rows))
    return {"recall@k": len(hit) / max(1, len(rows)), "mrr": mrr, "n": len(rows)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default=os.environ.get(
        "LME_DATA", r"D:\djr82\flymemory\data_longmemeval\longmemeval_oracle.json"))
    parser.add_argument("--sample", type=int, default=30)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--topk", type=int, default=20)
    parser.add_argument("--max-sessions", type=int, default=0,
                        help="if set, keep gold sessions + distractors up to this many")
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    records = json.load(open(args.data, encoding="utf-8"))
    random.Random(args.seed).shuffle(records)
    records = records[:max(1, args.sample)]
    rows = []
    started = time.time()
    for i, record in enumerate(records, 1):
        record = subset_sessions(record, args.max_sessions)
        row = evaluate_question(record, record["question"], topk=args.topk)
        row["question_id"] = record.get("question_id")
        row["question_type"] = record.get("question_type")
        rows.append(row)
        print(f"[{i}/{len(records)}] {record.get('question_type')}: rrf={row['rrf']} "
              f"dense={row['dense']} lex={row['lexical']}", flush=True)

    result = {
        "model": os.environ.get("FLYMEMORY_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"),
        "sample": len(rows), "seed": args.seed, "topk": args.topk,
        "elapsed_s": round(time.time() - started, 1),
        "channels": {name: metrics(rows, name) for name in ("rrf", "dense", "lexical")},
        "rrf@20": sum(1 for r in rows if r.get("rrf") is not None and r["rrf"] <= args.topk) / max(1, len(rows)),
        "rows": rows,
    }
    print("\n=== summary ===")
    print(json.dumps(result["channels"], indent=2, ensure_ascii=False))
    print("rrf@topk:", result["rrf@20"], "elapsed:", result["elapsed_s"], "s")
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        json.dump(result, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
