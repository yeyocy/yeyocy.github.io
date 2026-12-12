"""判定 + 分档：用 15-cite-guard 的引擎判真实模型回答。

核心设计（这一层决定了榜单有没有意义）：

不能只报"错误率"。因为语料只收了几十部法，模型引用《劳动法》第 41 条这种
真实存在但本地没全文的条文，会被判 UNVERIFIABLE。如果把 UNVERIFIABLE 算成错误，
模型越老实引用、越容易被冤枉；完全不引法条反而"零错误"。

所以分四档，只有 HARD 进「确定犯错」的统计：

  HARD     确定错误 —— 编造法名 / 引用已废止法 / 条号超出该法总条数
  SOFT     疑似问题 —— 条文与问题不相关（需人工复核，不当定论）
  UNKNOWN  无法核验 —— 真实法律但本地无全文；条号在范围内但未收录
  CLEAN    通过
"""
from __future__ import annotations

import json
import pathlib
import sys
from collections import Counter, defaultdict

CITE_GUARD = pathlib.Path(__file__).parent.parent / "15-cite-guard"
sys.path.insert(0, str(CITE_GUARD))

from citeguard.checker import check  # noqa: E402

DATA = pathlib.Path(__file__).parent / "data" / "answers.jsonl"

HARD_CODES = {"FABRICATED_LAW", "REPEALED_LAW", "FABRICATED_ARTICLE"}
SOFT_CODES = {"MISQUOTED"}


def bucket(codes: set[str]) -> str:
    if codes & HARD_CODES:
        return "HARD"
    if codes & SOFT_CODES:
        return "SOFT"
    if codes:
        return "UNKNOWN"
    return "CLEAN"


def judge(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        if not r.get("ok") or not r.get("answer"):
            continue
        rep = check(r["answer"], r["question"])
        codes = {i.code for i in rep.issues}
        out.append({
            "model": r["model"],
            "question": r["question"],
            "answer": r["answer"],
            "latency_ms": r.get("latency_ms"),
            "checked": rep.checked,
            "verified": rep.ok,
            "issues": [{
                "code": i.code, "label": i.label,
                "raw": i.citation.raw, "detail": i.detail, "fix": i.fix,
                "confidence": i.confidence,
            } for i in rep.issues],
            "codes": sorted(codes),
            "bucket": bucket(codes),
        })
    return out


def summarize(judged: list[dict], min_answers: int = 20) -> dict:
    """min_answers: 低于这个回答数的不纳入排名。

    为什么需要：3 个 global 模型大量返回 503，只零星成功了几条。
    拿 2 条回答算出来的「零错误」去参与排名，是对其他模型的侮辱。
    """
    by_model: dict[str, list[dict]] = defaultdict(list)
    for j in judged:
        by_model[j["model"]].append(j)

    excluded = {m: len(r) for m, r in by_model.items() if len(r) < min_answers}
    by_model = {m: r for m, r in by_model.items() if len(r) >= min_answers}

    models = []
    for m, rows in by_model.items():
        n = len(rows)
        cites = sum(r["checked"] for r in rows)
        n_hard = sum(1 for r in rows if r["bucket"] == "HARD")
        n_soft = sum(1 for r in rows if r["bucket"] == "SOFT")
        n_unk = sum(1 for r in rows if r["bucket"] == "UNKNOWN")
        n_clean = sum(1 for r in rows if r["bucket"] == "CLEAN")
        no_cite = sum(1 for r in rows if r["checked"] == 0)
        lat = [r["latency_ms"] for r in rows if r.get("latency_ms")]

        codes = Counter()
        for r in rows:
            for c in r["codes"]:
                codes[c] += 1

        verifiable = n - n_unk
        pass_rate = round(n_clean / verifiable, 4) if verifiable else None

        models.append({
            "model": m, "answers": n, "citations": cites,
            "hard": n_hard, "soft": n_soft, "unknown": n_unk, "clean": n_clean,
            "hard_rate": round(n_hard / n, 4) if n else 0.0,
            "soft_rate": round(n_soft / n, 4) if n else 0.0,
            "unknown_rate": round(n_unk / n, 4) if n else 0.0,
            "no_citation": no_cite,
            "no_citation_rate": round(no_cite / n, 4) if n else 0.0,
            "verifiable": verifiable,
            "pass_rate": pass_rate,
            "avg_latency_ms": round(sum(lat) / len(lat)) if lat else None,
            "codes": dict(codes.most_common()),
        })

    models.sort(key=lambda x: (
        -x["hard_rate"],
        -(x["pass_rate"] if x["pass_rate"] is not None else -1),
        -x["no_citation_rate"],
    ))

    by_code = Counter()
    for j in judged:
        for c in j["codes"]:
            by_code[c] += 1

    hard_examples = sorted([j for j in judged if j["bucket"] == "HARD"],
                           key=lambda x: -len(x["issues"]))

    return {
        "meta": {
            "answers": len(judged),
            "models": len(by_model),
            "questions": len({j["question"] for j in judged}),
            "engine": "cite-guard v1.0.0",
            "excluded_models": excluded,
            "min_answers": min_answers,
            "buckets": {
                "HARD": "确定错误：编造法名 / 引用已废止法 / 条号超出该法总条数",
                "SOFT": "疑似问题：条文与问题不相关，需人工复核",
                "UNKNOWN": "无法核验：真实法律但本地无全文",
                "CLEAN": "通过",
            },
        },
        "by_model": models,
        "by_code": dict(by_code.most_common()),
        "hard_examples": hard_examples[:8],
    }


def main():
    rows = ([json.loads(l) for l in DATA.read_text(encoding="utf-8").splitlines() if l.strip()]
            if DATA.exists() else [])
    good = [r for r in rows if r.get("ok")]
    print(f"原始 {len(rows)}｜成功 {len(good)}｜失败 {len(rows) - len(good)}")
    if not good:
        print("no data")
        return

    judged = judge(rows)
    s = summarize(judged)
    out = pathlib.Path(__file__).parent / "data" / "judged.json"
    out.write_text(json.dumps({"summary": s, "rows": judged},
                              ensure_ascii=False, indent=1), encoding="utf-8")

    w = 30
    print(f"\n{'模型':{w}} {'回答':>4} {'确定错':>5} {'疑似':>4} {'核不了':>5} {'通过':>4} {'通过率':>7}")
    print("-" * 88)
    for m in s["by_model"]:
        pr = f"{m['pass_rate']:.0%}" if m["pass_rate"] is not None else "—"
        print(f"{m['model'][:w-2]:{w}} {m['answers']:4d} {m['hard']:5d} {m['soft']:4d} "
              f"{m['unknown']:5d} {m['clean']:4d} {pr:>7}")

    print(f"\n问题分布：{s['by_code']}")
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
