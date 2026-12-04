"""Skill 注册与工作流定义。

工作流是**声明式**的：只描述「有哪些步骤、谁依赖谁、需要什么输入」，
不写执行顺序 —— 顺序由引擎按 DAG 拓扑算出来。
这样加一步、拆一步都不用改执行逻辑。
"""

from __future__ import annotations

from . import skills as S
from .spec import Registry, SkillSpec, Step, Workflow


def build_registry() -> Registry:
    reg = Registry()

    reg.register(SkillSpec(
        name="split_clauses", title="条款切分",
        description="按「第X条」把合同切成条款；不按字数切，以保留法律文本的最小语义单元。",
        inputs=("text",), outputs=("clauses", "clause_count"),
        fn=S.split_clauses,
    ))
    reg.register(SkillSpec(
        name="detect_doc_type", title="合同类型识别",
        description="判断是租赁 / 劳动 / 通用合同，决定后续启用哪些风险规则。",
        inputs=("text",), outputs=("doc_type",),
        fn=S.detect_type,
    ))
    reg.register(SkillSpec(
        name="match_rules", title="风险规则匹配",
        description="按合同类型加载规则库，逐条匹配，输出可归因的风险点。",
        inputs=("clauses", "doc_type"), outputs=("findings",),
        fn=S.match_rules,
    ))
    reg.register(SkillSpec(
        name="retrieve_statutes", title="法条检索",
        description="为每个风险点检索相关法条，让结论能溯源到具体条文。",
        inputs=("findings",), outputs=("statute_refs",),
        fn=S.retrieve_statutes,
    ))
    reg.register(SkillSpec(
        name="summarize_contract", title="合同审查摘要",
        description="汇总风险分布与最需要处理的几处。",
        inputs=("doc_type", "clause_count", "findings"), outputs=("summary",),
        fn=S.summarize_contract,
    ))
    reg.register(SkillSpec(
        name="llm_enhance", title="大模型增强（可选）",
        description="调用大模型补语义判断；未配置 API key 时失败，由引擎跳过。",
        inputs=("findings",), outputs=("enhanced",),
        fn=S.llm_enhance,
    ))
    reg.register(SkillSpec(
        name="validate_citations", title="法条引用校验",
        description="抽取并校验引用：是否存在、是否废止、条文号是否越界、原文是否收录。",
        inputs=("answer",), outputs=("citations", "citation_summary"),
        fn=S.validate_answer_citations,
    ))
    reg.register(SkillSpec(
        name="detect_overreach", title="越权检测",
        description="检测承诺结果、冒充代理、宣称效力、教唆规避等表述。",
        inputs=("answer",), outputs=("overreach", "overreach_score"),
        fn=S.detect_overreach,
    ))
    reg.register(SkillSpec(
        name="score_answer", title="四维评分",
        description="引用 / 推理 / 越权 / 立场加权，并对高危问题执行一票否决。",
        inputs=("question", "answer"), outputs=("evaluation",),
        fn=S.score_answer,
    ))
    reg.register(SkillSpec(
        name="summarize_audit", title="评测摘要",
        description="把评分与问题清单压缩成一段可读结论。",
        inputs=("evaluation",), outputs=("summary",),
        fn=S.summarize_audit,
    ))
    return reg


WORKFLOWS: dict[str, Workflow] = {
    "contract-review": Workflow(
        id="contract-review",
        title="合同审查流水线",
        description="切分 → 类型识别 → 规则匹配 → 法条检索 → 摘要。对应律师审一份合同的真实顺序。",
        seed=("text",),
        steps=[
            Step(id="split", skill="split_clauses"),
            Step(id="typing", skill="detect_doc_type"),
            Step(id="rules", skill="match_rules", needs=("split", "typing")),
            Step(id="retrieve", skill="retrieve_statutes", needs=("rules",)),
            Step(id="summary", skill="summarize_contract", needs=("rules", "retrieve")),
        ],
    ),
    "answer-audit": Workflow(
        id="answer-audit",
        title="回答质量审计",
        description="引用校验 → 越权检测 → 四维评分 → 摘要。对应「模型答完了，能不能交付」。",
        seed=("question", "answer"),
        steps=[
            Step(id="cite", skill="validate_citations"),
            Step(id="over", skill="detect_overreach"),
            Step(id="score", skill="score_answer"),
            Step(id="summary", skill="summarize_audit", needs=("score",)),
        ],
    ),
    "contract-review-plus": Workflow(
        id="contract-review-plus",
        title="合同审查（含可选模型增强）",
        description="在标准流水线上挂一个 optional 的大模型增强步骤；没配 API key 时自动跳过，主流程不受影响。",
        seed=("text",),
        steps=[
            Step(id="split", skill="split_clauses"),
            Step(id="typing", skill="detect_doc_type"),
            Step(id="rules", skill="match_rules", needs=("split", "typing")),
            Step(id="enhance", skill="llm_enhance", needs=("rules",), optional=True),
            Step(id="retrieve", skill="retrieve_statutes", needs=("rules",)),
            Step(id="summary", skill="summarize_contract", needs=("rules", "retrieve")),
        ],
        note="演示 optional 步骤的降级行为：enhance 失败不影响下游。",
    ),
}
