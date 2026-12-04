"""生成示例案件数据。日期按「今天」相对推算，保证任何时候跑都有临期告警。"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from firm.models import Case, Party      # noqa: E402
from firm.store import save              # noqa: E402

T = date.today()


def d(offset: int) -> str:
    return (T + timedelta(days=offset)).isoformat()


CASES = [
    Case(
        id="C2026-001",
        title="违法解除劳动合同赔偿金纠纷",
        procedure="劳动仲裁",
        stage="开庭",
        court="北京市海淀区劳动人事争议仲裁委员会",
        case_no="京海劳人仲字〔2026〕第 1234 号",
        client=Party("王某", "申请人", "138****1234", note="北京市海淀区某小区"),
        opposing=Party("北京某某科技有限公司", "被申请人", note="北京市海淀区中关村大街 1 号"),
        consult_date=d(-40), accept_date=d(-35), file_date=d(-20),
        hearing_date=d(6),
        amount=249712.65, fee=15000, fee_mode="固定收费", source="线上咨询",
        note="公司以「严重违纪」解除，但聊天记录显示系协商优化，材料存在矛盾。",
    ),
    Case(
        id="C2026-002",
        title="买卖合同货款纠纷",
        procedure="民一",
        stage="举证",
        court="北京市朝阳区人民法院",
        case_no="（2026）京 0105 民初 5678 号",
        client=Party("李某", "原告", "139****5678"),
        opposing=Party("北京某某贸易有限公司", "被告"),
        consult_date=d(-60), accept_date=d(-50), file_date=d(-28),
        amount=380000, fee=28000, fee_mode="固定收费", source="转介绍",
        note="被告已提出质量异议，需补充验收单。",
    ),
    Case(
        id="C2026-003",
        title="未签书面劳动合同二倍工资纠纷",
        procedure="劳动仲裁",
        stage="判决",
        court="北京市朝阳区劳动人事争议仲裁委员会",
        case_no="京朝劳人仲字〔2026〕第 4321 号",
        client=Party("赵某", "申请人", "137****4321"),
        opposing=Party("北京某某文化传媒有限公司", "被申请人"),
        consult_date=d(-120), accept_date=d(-110), file_date=d(-95),
        judgment_date=d(-2),
        amount=88000, fee=8000, fee_mode="固定收费", source="老客户",
        note="裁决支持 6 个月，考虑是否起诉争取剩余部分。",
    ),
    Case(
        id="C2026-004",
        title="交通事故人身损害赔偿",
        procedure="民一",
        stage="判决",
        court="北京市丰台区人民法院",
        case_no="（2026）京 0106 民初 9012 号",
        client=Party("孙某", "原告", "136****9012"),
        opposing=Party("某某保险股份有限公司北京分公司", "被告"),
        consult_date=d(-150), accept_date=d(-140), file_date=d(-120),
        judgment_date=d(-5),
        amount=156000, fee=12000, fee_mode="风险代理", source="公开渠道",
        note="一审判决支持 12 万，当事人希望上诉争取误工费差额。",
    ),
    Case(
        id="C2026-005",
        title="房屋租赁合同纠纷（已结案）",
        procedure="民一",
        stage="结案",
        court="北京市西城区人民法院",
        client=Party("周某", "原告"),
        opposing=Party("某某房地产经纪有限公司", "被告"),
        consult_date=d(-200), accept_date=d(-190), file_date=d(-170),
        amount=42000, fee=6000, fee_mode="固定收费", source="律所分配",
        archived=True,
    ),
]

if __name__ == "__main__":
    save(CASES)
    print(f"已写入 {len(CASES)} 个案件 → data/cases.json")
    print(f"基准日期：{T}")
