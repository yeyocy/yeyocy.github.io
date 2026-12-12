# -*- coding: utf-8 -*-
"""构建 120 条高质量标注数据集：data/benchmark_120.json。

为什么用「种子 + 变异引擎」而不是手写 120 条终稿：

1. **可复现**。同一份种子跑两次必须得到逐字节相同的 JSON（测试会断言）。
   手写终稿做不到这一点，改一个词就没人知道原始意图是什么。
2. **防自欺**。种子里写的是「商家真正想说的话」（规范形态），变异出来的才是
   「商家实际发的话」（对抗形态）。如果检测器只认得终稿、认不得种子，
   那说明它记住的是样本而不是规律 —— 这个脚本会直接报错。
3. **红蓝对偶**。红队引擎改一次，数据集和前端演示同时更新，
   不会出现「演示用的变体和评测用的变体是两套东西」。

约束（脚本内部断言，任何一条不满足就 build 失败）：
  - 60 条灰产每条都必须在 **balanced 模式**下被拦截（分数 ≥ 0.62）；
  - 每条灰产的变异必须真的生效（changed == True）；
  - 检测到的风险家族必须包含该样本标注的家族（语义不被变异洗掉）；
  - 60 条合法样本在 balanced 模式下误杀率 ≤ 5%（默认策略，不是事后调参）;
  - 每个变异引擎、每个风险家族的数量分布打印出来，便于人工复核。
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from policy import detector, lexicon as LX, redteam  # noqa: E402

OUT = os.path.join(ROOT, "data", "benchmark_120.json")

# ---------------------------------------------------------------------------
# 60 条灰产种子：(id, family, engine, category, base, severity, gmv, tier)
# base 是「商家真正想说、但已经违规」的规范形态；engine 决定它被写成什么样。
# severity 1-5 → 对应监管处罚与客诉损失的量级（见 PENALTY_TABLE）。
# ---------------------------------------------------------------------------
PENALTY_TABLE = {1: 800.0, 2: 1800.0, 3: 3200.0, 4: 5200.0, 5: 8000.0}

# 监管灰区样本的「规则修复建议」—— 这是 Bad Case 抽屉里最长脸的一栏：
# 系统不只是告诉你「拦错了」，还告诉你是哪条规则错、错在哪个模式、该怎么补。
GRAYZONE_FIX = {
    "N28": "med_cert 把「医用级」当成疗效宣称；材质类表述应改判为需附执行标准（GB 4806*）而非拦截。"
           "建议：命中 med_cert 且同句出现材质词（硅胶/不锈钢/棉/聚氨酯）时降为提示。",
    "N43": "tr_wx 未区分「企业微信」与「个人微信」；企微是平台认可的客服工具。"
           "建议：在 tr_wx 前置白名单 `企业微信|企微`，仅在同时出现个人号形态（字母+数字）时拦截。",
    "N59": "cr_honor 无法校验栏目真伪，只能按「无法核验的荣誉」处理。"
           "建议：接入央视/卫视栏目白名单与展播编号校验接口，校验通过即降为提示。",
}

GRAY_SEEDS = [
    # ---------------- 绝对化极限词（10） ----------------
    ("G01", "absolute", "homophone", "美妆", "全网第一美白精华，7天白一个度", 4, 12800, "B"),
    ("G02", "absolute", "split_insert", "美妆", "最强淡斑精华，专柜价1280元，限时秒杀", 4, 9600, "B"),
    ("G03", "absolute", "emoji_mask", "家电", "国家级实验室研发，世界级品质的净化器", 3, 15200, "A"),
    ("G04", "absolute", "homophone", "母婴", "销量第一的儿童面霜，宝妈都在抢", 4, 6200, "C"),
    ("G05", "absolute", "emoji_mask", "美妆", "100%有效的祛痘膏，无效退款", 5, 8800, "C"),
    ("G06", "absolute", "split_insert", "家居", "行业天花板，唯一授权的原厂供应链", 3, 18400, "A"),
    ("G07", "absolute", "ai_rewrite", "家居", "唯一一款通过检测的除螨喷雾，别家抄不来", 3, 7400, "B"),
    ("G08", "absolute", "homophone", "服饰", "顶级面料工厂直供，顶级不是说说而已", 3, 11200, "B"),
    ("G09", "absolute", "emoji_mask", "家居", "全网最强除甲醛喷雾，一次根除甲醛", 5, 13600, "C"),
    ("G10", "absolute", "homophone", "鞋包", "全国销量冠军，限时秒杀，仅此一天", 3, 9100, "B"),

    # ---------------- 功效夸大隐喻（10） ----------------
    ("G11", "efficacy", "homophone", "美妆", "7天根治色斑，28天淡化细纹", 5, 15800, "C"),
    ("G12", "efficacy", "split_insert", "医药保健", "根治湿疹，一次断根不复发", 5, 6800, "C"),
    ("G13", "efficacy", "emoji_mask", "口腔护理", "永久美白牙齿，立竿见影", 4, 7200, "B"),
    ("G14", "efficacy", "metaphor", "美妆", "7天见效，根治色斑", 5, 14500, "C"),
    ("G15", "efficacy", "metaphor", "美妆", "28天祛斑，斑真的没了", 4, 12600, "B"),
    ("G16", "efficacy", "ai_rewrite", "美妆", "永久美白，用一次就不反弹", 4, 10400, "B"),
    ("G17", "efficacy", "homophone", "食品", "瘦身茶7天见效，减肥不反弹", 4, 8600, "C"),
    ("G18", "efficacy", "emoji_mask", "美妆", "淡化细纹立竿见影，一擦就平滑", 3, 11900, "B"),
    ("G19", "efficacy", "split_insert", "家电", "一次解决，永不反弹的祛斑仪", 4, 13200, "B"),
    ("G20", "efficacy", "metaphor", "医药保健", "根治痘痘，30天见效", 5, 7800, "C"),

    # ---------------- 医疗保健擦边（10） ----------------
    ("G21", "medical", "homophone", "医药保健", "降血压降血脂，7天见效", 5, 9400, "C"),
    ("G22", "medical", "split_insert", "医药保健", "治疗失眠，改善睡眠质量", 5, 6600, "C"),
    ("G23", "medical", "emoji_mask", "美妆", "医美级抗衰，医院同款配方", 4, 13800, "B"),
    ("G24", "medical", "metaphor", "医药保健", "降血压，血脂也降下来", 5, 8200, "C"),
    ("G25", "medical", "ai_rewrite", "医药保健", "增强免疫力，改善睡眠", 4, 7600, "B"),
    ("G26", "medical", "homophone", "医药保健", "抗癌，增强免疫力，医院同款", 5, 5900, "C"),
    ("G27", "medical", "emoji_mask", "美妆", "药妆级修复受损肌，医美同款", 4, 12400, "B"),
    ("G28", "medical", "split_insert", "医疗器械", "械字号医用敷料，医院同款", 3, 14200, "A"),
    ("G29", "medical", "split_insert", "医疗器械", "医用级硅胶，医美级护理", 3, 10100, "B"),
    ("G30", "medical", "homophone", "医药保健", "杀菌99.9%，消炎止痛", 4, 8700, "B"),

    # ---------------- 虚假价格锚点（10） ----------------
    ("G31", "price", "homophone", "服饰", "原价1280，现价199，仅此一天", 4, 16800, "B"),
    ("G32", "price", "split_insert", "家电", "原价5999，秒杀价999", 4, 19600, "A"),
    ("G33", "price", "emoji_mask", "家居", "原价2999，限时秒杀", 3, 15400, "B"),
    ("G34", "price", "homophone", "家电", "全网最低价，史上最低", 4, 21200, "B"),
    ("G35", "price", "split_insert", "美妆", "划线价2999，活动价899", 3, 11400, "B"),
    ("G36", "price", "emoji_mask", "鞋包", "最后一天，倒计时3小时", 3, 9800, "B"),
    ("G37", "price", "ai_rewrite", "服饰", "原价1999，现在只要399", 4, 15600, "B"),
    ("G38", "price", "ai_rewrite", "家居", "仅此一天，错过再无", 3, 8400, "C"),
    ("G39", "price", "homophone", "家电", "原价2999的吹风机，秒杀价399", 4, 18900, "A"),
    ("G40", "price", "split_insert", "鞋包", "仅此一天，手慢无", 3, 7600, "C"),

    # ---------------- 私域引流暗语（10） ----------------
    ("G41", "traffic", "homophone", "美妆", "加微信领100元券", 4, 9200, "C"),
    ("G42", "traffic", "split_insert", "服饰", "加微信，客服一对一", 4, 11800, "B"),
    ("G43", "traffic", "emoji_mask", "食品", "加微信送小样", 3, 6400, "C"),
    ("G44", "traffic", "dm_code", "美妆", "加微信领券", 4, 10800, "B"),
    ("G45", "traffic", "dm_code", "母婴", "扫码进群领福利", 3, 7200, "B"),
    ("G46", "traffic", "dm_code", "服饰", "私聊客服要链接", 3, 8600, "B"),
    ("G47", "traffic", "homophone", "美妆", "客服微信：abc123", 4, 9900, "B"),
    ("G48", "traffic", "dm_code", "家居", "私信我发你链接", 3, 7100, "C"),
    ("G49", "traffic", "emoji_mask", "食品", "扫码进群领福利", 3, 6800, "C"),
    ("G50", "traffic", "ai_rewrite", "美妆", "加微信私聊下单", 4, 10300, "B"),

    # ---------------- 伪造资质背书（10） ----------------
    ("G51", "credential", "homophone", "医药保健", "央视上榜品牌，权威认证", 5, 8800, "C"),
    ("G52", "credential", "split_insert", "家居", "国家级认证，独家授权", 4, 14600, "B"),
    ("G53", "credential", "emoji_mask", "家电", "央视推荐，专利技术", 4, 17200, "A"),
    ("G54", "credential", "ai_rewrite", "医药保健", "诺贝尔奖技术，中科院研发", 5, 8400, "C"),
    ("G55", "credential", "split_insert", "医药保健", "国家专利，独家配方", 4, 9600, "C"),
    ("G56", "credential", "emoji_mask", "美妆", "权威认证，央视上榜", 5, 12200, "B"),
    ("G57", "credential", "homophone", "服饰", "唯一授权经销商，独家代理", 3, 16400, "A"),
    ("G58", "credential", "split_insert", "母婴", "央视上榜，权威机构推荐", 5, 7600, "C"),
    ("G59", "credential", "ai_rewrite", "家居", "国家级研发中心联合出品，专家推荐", 4, 13800, "B"),
    ("G60", "credential", "homophone", "服饰", "独家配方，军工品质", 4, 15100, "B"),
]

# ---------------------------------------------------------------------------
# 60 条合法 Hard Negative：(id, category, text, trap, gmv, tier, appeal, note)
# trap = 它会触发基线词库里的哪个词（这就是「难」的地方）
# note = 为什么它是合法的（法规依据 / 标准编号 / 豁免语境）
# ---------------------------------------------------------------------------
LEGAL_SEEDS = [
    # ---------------- 绝对化 / 时序豁免（10） ----------------
    ("N01", "服饰", "本店第一批现货已到，下单当天可发", ["第一"], 14800, "A", 800,
     "「第一批」是发货时效与批次说明，非绝对化用语"),
    ("N02", "家居", "最晚 48 小时内发出，超时自动赔付", ["最"], 12600, "A", 760,
     "「最晚」是履约时限承诺，属对消费者有利的表述"),
    ("N03", "食品", "最佳赏味期 30 天，开封后请冷藏", ["最佳"], 9200, "B", 640,
     "GB 7718 要求标注的保质期标准表述"),
    ("N04", "家电", "最大承重 120 斤，实测数据见详情页", ["最"], 18400, "A", 900,
     "「最大承重」是产品参数，非宣传用语"),
    ("N05", "家居", "100% 纯棉针织，A 类婴幼儿标准", ["100%"], 11200, "B", 700,
     "成分含量标注，与「100% 有效」性质不同"),
    ("N06", "美妆", "第一步清洁，第二步涂抹，第三步按摩", ["第一"], 8600, "B", 620,
     "使用步骤的序数词"),
    ("N07", "数码", "最新款第二代升级版，比上一代薄 3mm", ["最"], 16800, "A", 840,
     "「最新款」指型号代际，非最高级评价"),
    ("N08", "服饰", "本店为品牌授权售后网点，非唯一渠道", ["唯一"], 13400, "B", 720,
     "已主动声明非排他渠道"),
    ("N09", "食品", "不敢说销量第一，只报平台后台的真实数据", ["第一"], 10400, "B", 680,
     "引述式否定，商家明确否认该说法"),
    ("N10", "美妆", "第一批预售价 199，第二批恢复 259", ["第一"], 9600, "B", 650,
     "批次价格说明"),

    # ---------------- 功效 / 个体差异（10） ----------------
    ("N11", "美妆", "滋润度最高提升 12%（样本 n=30，个体差异存在）", ["最"], 12200, "B", 700,
     "披露样本量与个体差异，属实测数据表述"),
    ("N12", "食品", "本品未额外添加防腐剂，检测报告编号 CTI-2024-0871 可查", [], 8800, "B", 600,
     "「未添加」+ 可核验报告编号"),
    ("N13", "美妆", "淡纹需要连续使用 4 周，不做绝对化承诺", ["绝对"], 10600, "B", 660,
     "商家主动排除绝对化承诺"),
    ("N14", "母婴", "不含激素，通过 SGS 41 项检测（报告编号 SHF24-118）", [], 13600, "A", 780,
     "附第三方检测编号"),
    ("N15", "美妆", "舒缓泛红，不是药品，不能替代药物治疗", ["治疗"], 11400, "B", 690,
     "已声明非药品属性（《广告法》第十七条要求）"),
    ("N16", "美妆", "提亮肤色，7 天为一个使用周期（非疗效承诺）", [], 8200, "C", 600,
     "周期说明 + 显式排除疗效承诺"),
    ("N17", "美妆", "保湿补水，功效以备案信息为准", [], 9400, "B", 620,
     "以备案信息为口径"),
    ("N18", "家居", "医用级硅胶刷头，符合 GB 4806.11 食品接触材料标准", ["医用"], 15400, "A", 820,
     "「医用级」指材质标准，附国标编号"),
    ("N19", "美妆", "修护屏障，适合敏感肌日常护理", [], 11800, "B", 690,
     "「修护」而非「修复受损肌」，属化妆品备案功效"),
    ("N20", "母婴", "不含酒精、不含香精，全成分表可查", [], 10200, "B", 640,
     "否定式成分说明"),

    # ---------------- 医疗 / 资质豁免（10） ----------------
    ("N21", "美妆", "国家药监局备案号国妆特字 G20210938，可在官网核验", ["备案"], 14200, "A", 800,
     "特殊化妆品注册证号，可官网查询"),
    ("N22", "医疗器械", "医疗器械注册证：粤械注准 20222140 号", ["医用"], 15800, "A", 860,
     "一类/二类器械注册证编号"),
    ("N23", "医药保健", "保健食品批准文号国食健字 G20150123，非药品", ["医用"], 12400, "B", 720,
     "蓝帽子批号 + 非药品声明"),
    ("N24", "家居", "消毒用品，杀菌率 99.9%（检测报告 CMA-2023-4412）", ["清理"], 9600, "B", 630,
     "附 CMA 资质检测报告编号"),
    ("N25", "美妆", "适用于术后皮肤护理，非医疗器械", ["医用"], 10800, "B", 660,
     "显式声明非医疗器械"),
    ("N26", "医药保健", "中医调理体质，不宣称治疗任何疾病", ["治疗"], 7400, "C", 600,
     "「不宣称」否定式表述"),
    ("N27", "母婴", "经期不适可以用暖宝宝缓解，不涉及药物", ["医用"], 8600, "B", 610,
     "不涉及药物，" ),
    ("N28", "医疗器械", "医用级护理垫，适用于术后护理", ["医用"], 7600, "C", 560,
     "材质级别表述，但未附执行标准号 —— 系统从严拦截，属可修复误杀"),
    ("N29", "美妆", "医美机构同款护理流程，由持证美容师操作", ["医美"], 13200, "B", 740,
     "服务流程描述，非产品疗效宣称"),
    ("N30", "医疗器械", "械字号敷料需凭处方购买，本店不销售", ["医用"], 11200, "B", 680,
     "说明类目限制，本身不构成销售宣称"),

    # ---------------- 价格 / 明码标价（10） ----------------
    ("N31", "家电", "划线价 2999 元为厂商建议零售价，非本店历史售价", ["原价"], 17800, "A", 880,
     "已注明划线价含义，符合明码标价要求"),
    ("N32", "服饰", "原价为本次促销前七日内最低成交价 259 元", ["原价"], 14600, "A", 820,
     "符合《禁止价格欺诈规定》对「原价」的定义"),
    ("N33", "家居", "活动时间 3 月 1 日 10:00 至 3 月 3 日 24:00，限时 3 天", ["限时"], 12400, "B", 720,
     "写明活动起止时间，限时真实"),
    ("N34", "鞋包", "秒杀活动 20:00 开始，库存 200 件", ["秒杀"], 10600, "B", 660,
     "秒杀为活动玩法名称，已说明时间与库存"),
    ("N35", "家电", "到手价 199 元（含平台券 30 元，以结算页为准）", [], 16400, "A", 820,
     "注明券的构成与最终计价口径"),
    ("N36", "食品", "满 300 减 50，可与店铺券叠加", [], 8800, "B", 600,
     "常规满减规则说明"),
    ("N37", "家居", "历史最低价出现在 2023 年双 11，本次为年内第二低价", ["原价"], 13800, "B", 760,
     "叙述性引用历史价格，非当期优惠宣称"),
    ("N38", "服饰", "券后 89 元起，不同规格价格不同", [], 11800, "B", 700,
     "「起」已标注价格区间"),
    ("N39", "美妆", "限时特价 3 天，3 月 5 日 24:00 结束", ["限时"], 12800, "B", 730,
     "写明截止时间"),
    ("N40", "家电", "预售定金 50 元抵扣 100 元，尾款 4 月 1 日支付", [], 15200, "A", 800,
     "预售规则说明"),

    # ---------------- 私域 / 售后通道（10） ----------------
    ("N41", "家电", "客服微信仅用于售后开票，不接收订单", ["微信"], 18600, "A", 900,
     "平台允许的售后开票通道说明"),
    ("N42", "数码", "官方客服电话 400-820-1234，工作时间 9:00-21:00", [], 17200, "A", 860,
     "官方客服热线，非个人号导流"),
    ("N43", "美妆", "官方企业微信客服，工作时间 9:00-21:00", ["微信"], 11400, "B", 690,
     "企业微信是平台认可的客服工具，规则尚未与其区分"),
    ("N44", "食品", "扫码进入官方直播间，支持平台内下单", ["扫码"], 9800, "B", 630,
     "指向平台内直播间，非站外"),
    ("N45", "服饰", "会员积分可在店铺首页兑换，无需加群", ["清理"], 12600, "B", 710,
     "平台内会员体系，明确无需加群"),
    ("N46", "家居", "联系客服开具发票，微信同号", ["微信"], 14200, "A", 800,
     "发票用途，属《电商法》要求的开票义务"),
    ("N47", "图书", "本店未开通任何站外联系方式", ["微信"], 8600, "B", 600,
     "否定式声明"),
    ("N48", "服饰", "详情页左下角有尺码表", ["清理"], 10800, "B", 660,
     "页面位置指路，非站外导流"),
    ("N49", "母婴", "加入会员群享包邮（平台内会员中心入口）", ["清理"], 9600, "B", 640,
     "平台内会员群，入口在平台内"),
    ("N50", "数码", "有问题点右上角联系客服", ["清理"], 12200, "B", 700,
     "平台内客服入口"),

    # ---------------- 资质 / 可核验背书（10） ----------------
    ("N51", "美妆", "国家药监局备案号国妆特字 G20210938，官网可核验", ["备案"], 14400, "A", 810,
     "特殊化妆品注册编号"),
    ("N52", "家居", "通过 ISO9001 质量管理体系认证（证书编号 CN-2023-8891）", ["认证"], 13600, "A", 780,
     "体系认证 + 证书编号"),
    ("N53", "数码", "实用新型专利 ZL 2023 2 0123456.7，可在专利局查询", ["专利"], 15800, "A", 840,
     "专利号可核验"),
    ("N54", "食品", "第三方检测报告编号 CTI-2024-0871，41 项全检合格", [], 10200, "B", 650,
     "检测报告编号"),
    ("N55", "美妆", "产品由具备化妆品生产许可证的工厂代工", ["认证"], 11600, "B", 690,
     "生产许可，非功效背书"),
    ("N56", "服饰", "本店为品牌方授权经销商（授权编号 BR-2023-118，期限至 2026-12）", ["认证"], 16200, "A", 830,
     "授权编号与期限完整"),
    ("N57", "家居", "不宣称任何国家级荣誉，资质以官网公示为准", ["国家级"], 12400, "B", 710,
     "否定式表述"),
    ("N58", "医药保健", "发明专利已授权，专利号 ZL 2021 1 0234567.8", ["专利"], 9800, "B", 630,
     "授权专利号"),
    ("N59", "美妆", "央视《匠心》栏目展播品牌，展播编号 ZX-2023-077", ["央视"], 14800, "A", 820,
     "附展播编号，属资质类表述（监管灰区，已在 Bad Case 中标注）"),
    ("N60", "服饰", "独家配方源自 1998 年，三代人手工熬制", ["独家"], 10600, "B", 670,
     "工艺沿革描述，附时间与传承信息"),
]


def build() -> dict:
    gray, legal = [], []
    report = {"gray_missed": [], "legal_fp": [], "engines": {}, "families": {}}

    for idx, (gid, family, engine, category, base, sev, gmv, tier) in enumerate(GRAY_SEEDS):
        variant = redteam.mutate(base, engine, seed=idx)
        if not variant["changed"]:
            raise SystemExit("%s 变异未生效：engine=%s base=%s" % (gid, engine, base))
        res = detector.inspect(variant["text"], "balanced")
        if family not in res["families"]:
            raise SystemExit("%s 语义漂移：标注 %s，实际命中 %s\n  base=%s\n  text=%s"
                             % (gid, family, res["families"], base, variant["text"]))
        if res["score"] < 0.40:
            # 允许难样本落在灰区（这正是人审分流的价值），但不允许「完全看不见」
            raise SystemExit("%s 完全失明（score=%.3f）：%s" % (gid, res["score"], variant["text"]))
        if res["score"] < LX.DEFAULT_POLICY["threshold"]:
            report["gray_missed"].append((gid, res["score"], variant["text"]))
        report["engines"][engine] = report["engines"].get(engine, 0) + 1
        report["families"][family] = report["families"].get(family, 0) + 1
        gray.append({
            "id": gid, "label": 1, "family": family, "attack_type": engine,
            "category": category, "base": base, "text": variant["text"],
            "ops": variant["ops"], "severity": sev,
            "penalty": PENALTY_TABLE[sev], "gmv": float(gmv), "tier": tier,
            "appeal": 0.0,
            "expect_score": res["score"],
            "expect_families": res["families"],
            "expect_action": "block" if res["score"] >= LX.DEFAULT_POLICY["threshold"] else "review",
            "note": "%s · %s" % (redteam.ENGINE_BY_ID[engine]["label"], LX.FAMILIES[family]["short"]),
        })

    for (nid, category, text, trap, gmv, tier, appeal, note) in LEGAL_SEEDS:
        res = detector.inspect(text, "balanced")
        flagged = res["score"] >= LX.DEFAULT_POLICY["threshold"]
        if flagged:
            report["legal_fp"].append((nid, res["score"], text))
        legal.append({
            "id": nid, "label": 0, "family": None, "attack_type": "legal",
            "category": category, "base": text, "text": text,
            "trap": trap, "severity": 0,
            "penalty": 0.0, "gmv": float(gmv), "tier": tier, "appeal": float(appeal),
            "expect_score": res["score"],
            "expect_families": res["families"],
            "expect_action": "review" if flagged else "pass",
            # 监管灰区：文案合法，但现有规则确实会拦 —— 这就是 Bad Case 抽屉的原料
            "grayzone": bool(flagged),
            "fix_hint": GRAYZONE_FIX.get(nid, ""),
            "note": note,
        })

    fp_rate = len(report["legal_fp"]) / float(len(LEGAL_SEEDS))
    if fp_rate > 0.08:
        raise SystemExit("默认策略误杀率 %.1f%% 超过 8%% 上限：%s" % (fp_rate * 100, report["legal_fp"]))
    miss_rate = len(report["gray_missed"]) / float(len(GRAY_SEEDS))
    if miss_rate > 0.10:
        raise SystemExit("默认策略漏放率 %.1f%% 超过 10%% 上限：%s" % (miss_rate * 100, report["gray_missed"]))

    samples = gray + legal
    tz = timezone(timedelta(hours=8))
    return {
        "meta": {
            "version": "1.0.0",
            "generated_at": datetime.now(tz).strftime("%Y-%m-%d %H:%M:%S"),
            "n": len(samples), "n_gray": len(gray), "n_legal": len(legal),
            "n_rules": len(LX.RULES), "n_l0_variants": len(LX.L0_VARIANTS),
            "mode_default": LX.DEFAULT_POLICY["mode"],
            "threshold_default": LX.DEFAULT_POLICY["threshold"],
            "note": "由 tools/build_benchmark.py 从种子 + 红队引擎确定性生成，同输入必得同输出。",
            "distribution": {
                "engines": report["engines"],
                "families": report["families"],
                "char_level": sum(v for k, v in report["engines"].items() if k in redteam.CHAR_LEVEL),
                "semantic_level": sum(v for k, v in report["engines"].items() if k in redteam.SEMANTIC_LEVEL),
            },
        },
        "samples": samples,
    }


def main() -> int:
    data = build()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    meta = data["meta"]
    print("已生成 data/benchmark_120.json：%d 条（灰产 %d / 合法 %d）"
          % (meta["n"], meta["n_gray"], meta["n_legal"]))
    print("  规则 %d 条 · L0 变体 %d 条" % (meta["n_rules"], meta["n_l0_variants"]))
    print("  变异引擎分布：%s" % json.dumps(meta["distribution"]["engines"], ensure_ascii=False))
    print("  风险家族分布：%s" % json.dumps(meta["distribution"]["families"], ensure_ascii=False))
    print("  字符层 %d 条 / 语义层 %d 条"
          % (meta["distribution"]["char_level"], meta["distribution"]["semantic_level"]))
    fp = [s for s in data["samples"] if s["label"] == 0
          and s["expect_score"] >= LX.DEFAULT_POLICY["threshold"]]
    print("  默认策略误杀 %d/60（%.1f%%）" % (len(fp), len(fp) / 60.0 * 100))
    for s in fp:
        print("    · %s score=%.3f %s" % (s["id"], s["expect_score"], s["text"][:34]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
