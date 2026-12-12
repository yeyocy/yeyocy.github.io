"""DAG 执行引擎：静态校验 + 拓扑执行 + 轨迹记录。

两个设计要点：

1. **先校验，再执行。**
   契约检查（每个 Skill 声明的输入是否都能拿到）在跑之前完成。
   这样错误信息是「步骤 match_rules 缺少输入 doc_type」，而不是运行到一半
   抛一个 KeyError —— 后者对使用者毫无意义。

2. **失败要可解释、可隔离。**
   某一步失败，下游标记为 skipped 而不是全部崩掉；标了 optional 的步骤
   失败只记录、不阻塞。法律场景里「某一步跑不了」很常见（没配 API key、
   某类文档解析失败），流程应该降级而不是中断。
"""

from __future__ import annotations

import time

from .spec import Execution, Registry, Step, StepRun, Workflow


# ---------------------------------------------------------------- 拓扑


def _topo_order(wf: Workflow) -> list[str] | None:
    """Kahn 拓扑排序；有环返回 None。"""
    ids = [s.id for s in wf.steps]
    indeg = {i: 0 for i in ids}
    edges: dict[str, list[str]] = {i: [] for i in ids}

    for s in wf.steps:
        for n in s.needs:
            if n in edges:
                edges[n].append(s.id)
                indeg[s.id] += 1

    queue = [i for i in ids if indeg[i] == 0]
    order: list[str] = []
    while queue:
        cur = queue.pop(0)
        order.append(cur)
        for nxt in edges[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)

    return order if len(order) == len(ids) else None


def _upstream_closure(step: Step, by_id: dict[str, Step]) -> set[str]:
    """某步骤的全部上游（传递闭包）。"""
    seen: set[str] = set()
    stack = list(step.needs)
    while stack:
        cur = stack.pop()
        if cur in seen or cur not in by_id:
            continue
        seen.add(cur)
        stack.extend(by_id[cur].needs)
    return seen


# ---------------------------------------------------------------- 校验


def validate(wf: Workflow, reg: Registry) -> list[str]:
    """静态校验。返回错误列表，空表示可以执行。"""
    errors: list[str] = []
    ids = [s.id for s in wf.steps]

    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        errors.append(f"步骤 id 重复：{', '.join(sorted(dup))}")

    id_set = set(ids)
    for s in wf.steps:
        spec = reg.get(s.skill)
        if spec is None:
            errors.append(f"步骤「{s.id}」引用了未注册的 Skill：{s.skill}")
        for n in s.needs:
            if n not in id_set:
                errors.append(f"步骤「{s.id}」依赖的步骤「{n}」不存在")

    if errors:
        return errors

    order = _topo_order(wf)
    if order is None:
        return ["工作流存在循环依赖，无法确定执行顺序"]

    # 契约检查：按执行顺序累积可用键，逐步核对每个 Skill 的输入
    available = set(wf.seed)
    by_id = {s.id: s for s in wf.steps}
    for sid in order:
        s = by_id[sid]
        spec = reg.get(s.skill)
        missing = [k for k in spec.inputs if k not in available]
        if missing:
            errors.append(
                f"步骤「{s.id}」（{spec.title}）缺少输入：{', '.join(missing)}；"
                f"该步骤之前可用的键为：{', '.join(sorted(available)) or '（空）'}"
            )
        available |= set(spec.outputs)

    return errors


# ---------------------------------------------------------------- 执行


def run(wf: Workflow, reg: Registry, seed: dict) -> Execution:
    t0 = time.perf_counter()

    errors = validate(wf, reg)
    if errors:
        return Execution(
            workflow=wf.id, title=wf.title, status="failed",
            ms=(time.perf_counter() - t0) * 1000, steps=[],
            context=dict(seed), error="；".join(errors),
        )

    missing_seed = [k for k in wf.seed if k not in seed]
    if missing_seed:
        return Execution(
            workflow=wf.id, title=wf.title, status="failed",
            ms=(time.perf_counter() - t0) * 1000, steps=[],
            context=dict(seed),
            error=f"缺少工作流输入：{', '.join(missing_seed)}",
        )

    order = _topo_order(wf) or []
    by_id = {s.id: s for s in wf.steps}
    context: dict = dict(seed)
    runs: list[StepRun] = []
    failed: set[str] = set()

    for sid in order:
        s = by_id[sid]
        spec = reg.get(s.skill)
        assert spec is not None

        blocked = sorted(_upstream_closure(s, by_id) & failed)
        if blocked:
            runs.append(StepRun(
                id=sid, skill=s.skill, title=spec.title, status="skipped", ms=0.0,
                error=f"上游失败：{', '.join(blocked)}",
            ))
            failed.add(sid)
            continue

        args = {k: context.get(k) for k in spec.inputs}
        args.update(s.params)
        t = time.perf_counter()

        try:
            out = spec.fn(args) or {}
            if not isinstance(out, dict):
                raise TypeError(f"Skill 返回值必须是 dict，实际是 {type(out).__name__}")
            absent = [k for k in spec.outputs if k not in out]
            if absent:
                raise KeyError(f"Skill 未产出声明的输出：{', '.join(absent)}")

            ms = (time.perf_counter() - t) * 1000
            context.update(out)
            runs.append(StepRun(
                id=sid, skill=s.skill, title=spec.title, status="ok", ms=ms,
                outputs={k: out[k] for k in spec.outputs},
            ))
        except Exception as exc:  # noqa: BLE001 — 引擎要兜住任何异常
            ms = (time.perf_counter() - t) * 1000
            msg = f"{type(exc).__name__}: {exc}"
            if s.optional:
                runs.append(StepRun(
                    id=sid, skill=s.skill, title=spec.title, status="skipped",
                    ms=ms, error=msg, note="可选步骤，失败已跳过",
                ))
            else:
                runs.append(StepRun(
                    id=sid, skill=s.skill, title=spec.title, status="failed",
                    ms=ms, error=msg,
                ))
                failed.add(sid)

    total = (time.perf_counter() - t0) * 1000
    return Execution(
        workflow=wf.id, title=wf.title,
        status="failed" if failed else "ok",
        ms=total, steps=runs, context=context,
    )
