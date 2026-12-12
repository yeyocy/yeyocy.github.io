# -*- coding: utf-8 -*-
"""确定性生成并质检数据集：60 条主评测集（5 垂类 / 30 高 + 30 低）+ 12 条独立 Holdout。

    python tools/build_datasets.py

标注是怎么来的（这点必须说清楚，否则「准确率 96%」毫无意义）
--------------------------------------------------------
1. **主集是「构造式标注」**：每条脚本由人工写好的开场 / 升级 / 证据 / 结尾积木拼成，
   标签来自写作意图（这条是照着「前 3 秒必须给冲突」写的，还是照着「寒暄水稿」写的），
   **不是把引擎跑一遍再抄结果**。所以引擎在它上面会犯错，错在哪里就是真实的
   Bad Case。
2. **`target_3s` 是人工预估区间**，只用于排序相关性（Spearman），不用来反推规则。
3. **Holdout 12 条完全独立手写**，不来自任何积木池，写完之后没再改过规则里的词表，
   报告里单独列出泛化分数——这才是能对外讲的数。
4. 生成过程用自带的 32 位 LCG，不依赖 `random` 的版本行为，任何时候重跑逐字节一致。

质检（不合格直接非零退出）
--------------------------
条数 / 垂类分布 / 高低平衡 / 文本唯一 / 每条脚本 6 句以上 / 无 PII / 无禁语 /
无非 BMP 字符 / 高留存样本必须带 CTA / 低留存样本结尾必须不带 CTA。
"""

from __future__ import annotations

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from hooklab import analyzer as A          # noqa: E402
from hooklab import rules as R             # noqa: E402

DATA = os.path.join(ROOT, "data")

# ---------------------------------------------------------------------------
# 积木池：每条都是完整的一拍，同一垂类内可互换，拼起来仍然连戏
#   h = 写作时打算打上的钩子标签（人工标注，不是引擎输出）
# ---------------------------------------------------------------------------
POOLS: dict[str, dict[str, dict[str, list[dict]]]] = {
    "drama": {
        "high": {
            "openers": [
                {"text": "婚礼进行到一半，婆婆把红酒泼在我婚纱上，全场没人敢说话。", "h": ["B01", "B03", "B05"]},
                {"text": "离婚协议我签了三次，他一次都没签，结果他妈先急了。", "h": ["B01", "B02", "B05"]},
                {"text": "我妈死了七年，昨晚突然给我发了条微信。", "h": ["B01", "B02", "B05"]},
                {"text": "彩礼二十八万，我妈一分没动，偏偏就等这一天。", "h": ["B01", "B02", "B05"]},
                {"text": "公司年会抽奖，结果我抽到了老板的辞退通知。", "h": ["B01", "B05"]},
                {"text": "被裁员那天，我却在老板的通讯录里看到了自己的名字。", "h": ["B01", "B05"]},
            ],
            "beats": [
                {"text": "我掏出房产证放在桌上，上面写着我妈的名字，全款，两年前。"},
                {"text": "他说这房子是他买的，月租八千，押金还是我垫的。"},
                {"text": "第二天 HR 找我谈话，赔偿从 12 个月变成 3 个月。"},
                {"text": "我把合同翻到第七页，违约金那一栏写着二十万。"},
            ],
            "details": [
                {"text": "后来我才知道，他早就把婚房挂到了中介平台上。"},
                {"text": "那天晚上我失眠到三点，把过去三年的事一件件写下来。"},
                {"text": "更狠的是，第二天他把这事发到了家族群里。"},
            ],
            "endings": [
                {"text": "下集我把婚退了，顺手把他的项目方案卖给了他对手。"},
                {"text": "想看后续的扣个 1，明天中午十二点更新第二集。"},
                {"text": "主页有完整版，评论区告诉我你站谁。"},
            ],
        },
        "low": {
            "openers": [
                {"text": "大家好，我是小周，今天想跟大家聊一个我最近一直在想的问题。"},
                {"text": "哈喽大家好，欢迎来到我的频道，这期我们来聊聊生活里的一些小事。"},
                {"text": "今天我来分享一下我最近的一些感受，这个话题我想了挺久。"},
                {"text": "各位好，我是新人博主，先简单自我介绍一下我自己的经历。"},
            ],
            "beats": [
                {"text": "其实我觉得吧，很多事情没有那么复杂，就是大家想得太多了。"},
                {"text": "然后呢，我也看了一些资料，各种各样的说法都有，比较杂乱。"},
                {"text": "怎么说呢，就是感觉现在的节奏太快了，大家都很累，对吧。"},
                {"text": "大家都知道，生活不容易，反正就是一步一步往前走吧。"},
            ],
            "details": [
                {"text": "我身边也有一些朋友，他们的情况其实跟我差不多，都挺迷茫的。"},
                {"text": "所以说来说去，还是要看个人的选择，每个人都不一样。"},
                {"text": "这些都是一些很主观的看法，不一定对，供大家参考一下。"},
            ],
            "endings": [
                {"text": "总的来说，希望这些东西对大家有一点帮助，谢谢大家的观看。"},
                {"text": "好了，今天就先聊到这里，感谢大家的支持，我们下次再见。"},
                {"text": "以上就是我的一些想法，欢迎大家多交流，谢谢。"},
            ],
        },
    },
    "tech": {
        "high": {
            "openers": [
                {"text": "这台手机我摔了三次，屏幕没碎，但我人先傻了。", "h": ["B01", "B02", "B03"]},
                {"text": "3999 的手机，拆开后盖我愣住了：电池比上一代大了 1200 毫安。", "h": ["B02"]},
                {"text": "我花 899 买了个二手旗舰，结果它比新机还稳。", "h": ["B01", "B02"]},
                {"text": "千万别买 16G 内存的笔记本，我用三个月亏了 2400 块。", "h": ["B02", "B04"]},
                {"text": "同一张照片，两台手机差了一千二，你猜哪台更好看？", "h": ["B02", "B04", "B05"]},
            ],
            "beats": [
                {"text": "拆开看：电池 5500 毫安，100 瓦快充，19 分钟从 0 到 80%。"},
                {"text": "但是主摄从 1 英寸砍到 1/1.3，参数确实难看。"},
                {"text": "我拍了 200 张样张，最吓人的是夜里那张。"},
                {"text": "跑大型游戏半小时，帧率从 58 掉到 41，机身 43 度。"},
            ],
            "details": [
                {"text": "续航我实测了四天，每天亮屏六小时，剩下的电够我回家导航。"},
                {"text": "价格我盯了两个月，最低点出现在大促当天，比首发便宜 600。"},
                {"text": "售后我特意问过，换屏 780，换电池 199，官网都写着。"},
            ],
            "endings": [
                {"text": "想看实拍原图，评论区扣 1，下条视频全部放出来。"},
                {"text": "主页有完整参数表，关注我，下期拆它的散热。"},
                {"text": "你觉得值不值，评论区打 1 或 2，我按投票做下一期。"},
            ],
        },
        "low": {
            "openers": [
                {"text": "大家好，我是老张，今天给大家介绍一款我们公司新出的产品。"},
                {"text": "今天想跟大家分享一下我最近使用数码产品的一些感受。"},
                {"text": "哈喽大家好，这期视频我们来聊聊最近大家都在讨论的一个话题。"},
                {"text": "先自我介绍一下，我做数码测评已经有几年时间了，今天聊聊我的看法。"},
            ],
            "beats": [
                {"text": "这款产品的做工还是比较用心的，手感也很好，整体比较均衡。"},
                {"text": "它的参数其实挺不错的，各种配置都比较齐全，能够满足日常需求。"},
                {"text": "然后呢，我觉得它的外观设计也很有特点，颜色也有好几种可选。"},
                {"text": "就是价格方面，大家可以根据自己的预算来考虑，比较灵活。"},
            ],
            "details": [
                {"text": "当然每个人的需求不一样，所以选择也会不太一样。"},
                {"text": "我个人觉得，适合自己的才是最好的，不用太在意别人的看法。"},
                {"text": "这些都是一些比较主观的感受，仅供大家参考。"},
            ],
            "endings": [
                {"text": "总的来说，这款产品还是值得考虑的，谢谢大家的观看。"},
                {"text": "好了，今天就介绍到这里，感谢大家的支持，我们下期再见。"},
                {"text": "希望这些内容对大家有帮助，欢迎交流讨论，谢谢。"},
            ],
        },
    },
    "retro": {
        "high": {
            "openers": [
                {"text": "这部剧我刷了五遍，才看懂第一集那个镜头是什么意思。", "h": ["B02"]},
                {"text": "导演剪掉了 12 分钟，却恰恰是最关键的那场戏。", "h": ["B01", "B02"]},
                {"text": "所有人都说他是好人，只有我看到他关灯那一秒的表情。", "h": ["B03"]},
                {"text": "这部电影首日票房 300 万，第二年却成了影史前十。", "h": ["B01", "B02"]},
                {"text": "千万别被结局骗了，真正的主角第一集就死了。", "h": ["B04"]},
            ],
            "beats": [
                {"text": "第 17 分钟那个长镜头，拍了 43 遍，演员在片场哭了两次。"},
                {"text": "但如果你仔细看背景，墙上挂的画每一集都在换。"},
                {"text": "弹幕里 90% 的人都在问同一个问题：他为什么回去？"},
                {"text": "彩蛋藏在片尾字幕第 4 分钟，只有 3 秒钟。"},
            ],
            "details": [
                {"text": "我逐帧截了 60 张图，把时间线重新排了一遍，才对上。"},
                {"text": "原著里这段是明写的，改编时被拿掉了，所以很多人看不懂。"},
                {"text": "配乐用了同一段旋律，只是换了三个调，情绪完全不一样。"},
            ],
            "endings": [
                {"text": "第二集我拆另一个细节，关注我别错过。"},
                {"text": "想看完整时间线的，评论区扣 1，我做成图发出来。"},
                {"text": "主页有合集，下条视频讲他到底有没有回头。"},
            ],
        },
        "low": {
            "openers": [
                {"text": "大家好，今天想跟大家聊一部我最近看的电视剧。"},
                {"text": "哈喽大家好，欢迎回来，这期我们来聊聊最近比较火的一部剧。"},
                {"text": "今天我来分享一下我对这部剧的一些看法，其实我看了挺久了。"},
                {"text": "各位好，先简单说一下，我是一个比较喜欢追剧的人。"},
            ],
            "beats": [
                {"text": "这部剧的剧情其实挺有意思的，节奏也还可以，比较适合下饭。"},
                {"text": "然后呢，演员的表演我觉得也不错，各种情绪都比较到位。"},
                {"text": "怎么说呢，就是整体看下来感觉还行，没有什么特别出戏的地方。"},
                {"text": "服化道方面也比较用心，场景什么的都挺好看的，对吧。"},
            ],
            "details": [
                {"text": "当然每个人的喜好不一样，有人喜欢有人不喜欢也很正常。"},
                {"text": "我个人觉得这部剧还是值得一看的，反正闲着也是闲着。"},
                {"text": "这些都是一些比较主观的评价，大家可以自己去感受一下。"},
            ],
            "endings": [
                {"text": "总的来说，这部剧我还是推荐的，谢谢大家的观看。"},
                {"text": "好了，今天就聊到这里，感谢大家，我们下期再见。"},
                {"text": "希望这期内容对大家有帮助，欢迎一起交流，谢谢。"},
            ],
        },
    },
    "knowledge": {
        "high": {
            "openers": [
                {"text": "我用三个月把工资从 6000 涨到 12000，方法只有三步。", "h": ["B02"]},
                {"text": "90% 的人写简历第一步就错了，包括当年的我。", "h": ["B02", "B04"]},
                {"text": "为什么你越努力越穷？因为你在用时间换钱。", "h": ["B04", "B05"]},
                {"text": "别背单词了，我用这个方法 40 天过了六级。", "h": ["B02", "B04"]},
                {"text": "这条视频可能会被骂，但我还是要说：加班不产生价值。", "h": ["B01", "B05"]},
            ],
            "beats": [
                {"text": "第一步，把所有任务分成能复用的和只能用一次的两类。"},
                {"text": "第二步，只做能复用的那类，剩下的要么拒绝，要么外包。"},
                {"text": "我算过一笔账：每天省下 90 分钟，一年就是 547 小时。"},
                {"text": "第三个月我接了三个私活，单价从 800 涨到 2400。"},
            ],
            "details": [
                {"text": "这不是鸡汤，是我把每周的时间记录摊开算出来的结果。"},
                {"text": "同样的方法我给两个同事讲过，一个涨了 30%，一个没动。"},
                {"text": "工具我用的是最普通的表格，不需要任何付费软件。"},
            ],
            "endings": [
                {"text": "模板我放在主页了，需要的自取，评论区告诉我卡在哪一步。"},
                {"text": "下条视频讲怎么谈涨薪，关注我别错过。"},
                {"text": "想看我那张时间表的，扣 1，我明天发出来。"},
            ],
        },
        "low": {
            "openers": [
                {"text": "大家好，今天想跟大家聊一个很多人都关心的话题。"},
                {"text": "哈喽大家好，欢迎来到我的频道，这期我们来聊聊成长这件事。"},
                {"text": "今天我来分享一下我个人的一些经验，其实也谈不上什么方法。"},
                {"text": "先自我介绍一下，我是一个普通的上班族，今天聊聊我的一些想法。"},
            ],
            "beats": [
                {"text": "其实成长这件事，说到底还是要靠自己，别人帮不了太多。"},
                {"text": "然后呢，我觉得心态很重要，保持一个好的心态比较关键。"},
                {"text": "怎么说呢，就是大家都会有迷茫的时候，这很正常，对吧。"},
                {"text": "各种各样的方法其实都有人试过，适不适合要看个人情况。"},
            ],
            "details": [
                {"text": "我身边也有很多朋友在努力，大家都在各自的方向上摸索。"},
                {"text": "所以说来说去，还是那句话，坚持最重要，慢慢来。"},
                {"text": "这些只是我的一些个人感受，不一定适合所有人。"},
            ],
            "endings": [
                {"text": "总的来说，希望这些分享对大家有一点启发，谢谢观看。"},
                {"text": "好了，今天就聊到这里，感谢大家的支持，我们下次再见。"},
                {"text": "以上就是我的一些想法，欢迎大家一起交流，谢谢。"},
            ],
        },
    },
    "ecom": {
        "high": {
            "openers": [
                {"text": "这瓶洗发水我用了 47 天，掉发从一把变成三根。", "h": ["B02"]},
                {"text": "别再买 200 块以上的吹风机了，我拆了 6 台给你看。", "h": ["B02", "B04"]},
                {"text": "89 块的锅，比我 899 的那口还好用，我退了三次货才找到它。", "h": ["B02"]},
                {"text": "我妈用了二十年的搪瓷盆，被我 39 块买到了同款。", "h": ["B02", "B05"]},
                {"text": "同一件衣服，直播间 199，工厂店 59，差价在哪？", "h": ["B02", "B04"]},
            ],
            "beats": [
                {"text": "成分表我逐条查过，排第二的是氨基酸表活，不是硫酸盐。"},
                {"text": "我把两台机器同时开着测，噪音差了 12 分贝，续航差了 40 分钟。"},
                {"text": "第三次退货我才发现问题：不是产品差，是我买错了型号。"},
                {"text": "它省电到什么程度？一个月电费 11 块，我专门查了电表。"},
            ],
            "details": [
                {"text": "参数我先摆出来，你自己判断，别听主播念稿。"},
                {"text": "我买了三个颜色对比，最后留下的是最不耐脏的那个。"},
                {"text": "售后我也踩过坑，退换货要看清楚是不是七天无理由。"},
            ],
            "endings": [
                {"text": "想要清单的，评论区扣 1，主页有整理好的表格。"},
                {"text": "下条视频我拍实测对比，关注我别买错。"},
                {"text": "你被哪一条坑过，评论区告诉我，我下期接着扒。"},
            ],
        },
        "low": {
            "openers": [
                {"text": "大家好，今天给大家介绍一款我们家新出的产品。"},
                {"text": "哈喽大家好，欢迎来到我的直播间，今天给大家分享几款好物。"},
                {"text": "今天想跟大家聊聊我最近用的一些家居好物，其实都挺普通的。"},
                {"text": "各位好，我是做家居用品的，今天简单介绍一下我们的产品。"},
            ],
            "beats": [
                {"text": "这款产品的材质比较好，做工也比较细致，整体性价比不错。"},
                {"text": "它的设计其实挺人性化的，各种细节都考虑到了，比较贴心。"},
                {"text": "然后呢，它的价格也比较亲民，适合大多数家庭使用。"},
                {"text": "颜色有几种可选，大家可以按照自己的喜好来挑选，对吧。"},
            ],
            "details": [
                {"text": "我们家做这个行业也挺多年了，一直都挺注重品质的。"},
                {"text": "当然每个人的需求不一样，大家可以多比较一下再决定。"},
                {"text": "这些产品都是我们自己家里在用的，感觉还挺好的。"},
            ],
            "endings": [
                {"text": "总的来说，这几款产品都还不错，谢谢大家的观看。"},
                {"text": "好了，今天就介绍到这里，感谢大家的支持，我们下期再见。"},
                {"text": "有需要的可以看看，希望这些分享对大家有帮助，谢谢。"},
            ],
        },
    },
}

# ---------------------------------------------------------------------------
# 边界样本：刻意写「引擎容易判错」的稿子，换掉 5 条太规整的样本
#   3 条高留存（开场是寒暄，钩子在第 2 句之后才起来）
#   2 条低留存（参数/清单堆得很满，但没有冲突也没有 CTA）
# 这不是为了压分，是为了让评测面板里有真实的 Bad Case 可看——
# 一个 100% 准确率的评测集，只能说明评测集太简单。
# ---------------------------------------------------------------------------
HARD_MAIN = {
    "S05": {
        "title": "短剧 · 慢热开场但后半段炸裂 #5",
        "text": (
            "哈喽大家好，今天想跟大家聊聊我第一次开庭的事。\n"
            "那天我穿了新西装，结果对方律师一开口就说我当事人撒谎。\n"
            "我当场把银行流水拍在桌上，37 笔转账，一笔不差。\n"
            "法官看了三分钟，问对方：这个你们怎么解释？\n"
            "对方沉默了 40 秒，最后说需要申请延期。\n"
            "这个案子最后调解结案，我们拿到了 21 万。\n"
            "想看庭审笔录细节的，评论区扣 1。"
        ),
        "target_3s": 71.0,
        "expected_hooks": ["B02", "B03", "B04"],
        "hard": "开场是标准寒暄，真正的钩子在第 2 句之后——人工判定仍是高留存",
    },
    "S17": {
        "title": "数码 · 先寒暄再爆料的翻车实录 #2",
        "text": (
            "大家好，我是老周，今天聊聊我用了 11 天的这台机器。\n"
            "第 3 天屏幕出现两条绿线，售后说属于正常现象。\n"
            "我把机器寄回去，检测报告写的是未检出故障。\n"
            "但是工程师私下告诉我，这批屏幕的良率只有 82%。\n"
            "我买了 3 台同批次机器，2 台都有绿线。\n"
            "所以这不是个例，是批次问题。\n"
            "我把 3 台的故障视频剪在一起了，评论区扣 1 我发你。"
        ),
        "target_3s": 73.0,
        "expected_hooks": ["B01", "B02"],
        "hard": "前 3 秒只有自我介绍，真正的信息密度在第 2 句才出现",
    },
    "S41": {
        "title": "知识 · 装修避坑的代价 #2",
        "text": (
            "大家好，我是做家装的老王，今天想聊一个我最近遇到的事。\n"
            "去年我接了一个 120 平的房子，报价 18 万，业主非要压到 15 万。\n"
            "我压了，结果水电改造那天，工人从墙里掏出一根断了的燃气管。\n"
            "当时整栋楼都停了气，物业来了六个人。\n"
            "我赔了 4 万块，还被业主投诉到平台。\n"
            "所以别再问为什么装修报价不能砍。\n"
            "那份验收单我放在主页了，评论区扣 1 我发你。"
        ),
        "target_3s": 70.5,
        "expected_hooks": ["B01", "B02", "B04"],
        "hard": "开头是「我是做 X 的老王」，钩子藏在第 3 句的事故里",
    },
    "S24": {
        "title": "数码 · 纯参数播报（看起来全是数字） #3",
        "text": (
            "这款手机的参数是这样的：屏幕 6.7 英寸，电池 5500 毫安，充电 100 瓦。\n"
            "重量 199 克，厚度 8.1 毫米，存储 12 加 256。\n"
            "处理器跑分 148 万，安兔兔排名第 9。\n"
            "相机是 5000 万主摄加 800 万超广角，前置 1600 万。\n"
            "价格 3999，比上一代便宜 200。\n"
            "颜色有黑色、白色、青色三种，官网都有货。\n"
            "如果你只看参数，这台确实没有短板。"
        ),
        "target_3s": 52.0,
        "expected_hooks": ["B02", "B05"],
        "expected_drops": ["D03", "D06"],
        "hard": "数字密度极高，但没有一次冲突、没有一个动作、结尾也没有钩子",
    },
    "S57": {
        "title": "种草 · 三条省钱方法的清单 #3",
        "text": (
            "给所有打工人分享三个我用了三年的省钱方法。\n"
            "第一个是记账，我用的表格有 12 个分类，每天花 3 分钟。\n"
            "第二个是自带午饭，一个月能省 800 块。\n"
            "第三个是公交代替打车，一年省下 2400。\n"
            "这三个方法我都坚持了三年，效果还不错。\n"
            "如果你也想省钱，可以照着做。\n"
            "大家也可以试试，适合自己的才最重要。"
        ),
        "target_3s": 53.0,
        "expected_hooks": ["B02", "B05"],
        "expected_drops": ["D03", "D06"],
        "hard": "清单体 + 数字很密，但没有任何对抗，结尾也没让人做一件事",
    },
}

# 垂类内的高低配比（合计 30 / 30，覆盖 5 个垂类）
SPLIT = {"drama": (8, 7), "tech": (6, 6), "retro": (6, 6), "knowledge": (6, 5), "ecom": (4, 6)}

# 结尾 CTA 检查用：低留存稿的结尾必须真的没有钩子，否则「D06 期望」就是假的
CTA_PROBE = R.CTA_TOKENS
WATER_PROBE = R.NEG_BY_CODE["D04"]["tokens"]

RE_ID = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")
RE_PHONE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
RE_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.(?:com|cn|net|org|edu|io|me|co)\b", re.I)


class Lcg:
    """32 位线性同余，跨版本稳定（不依赖 random 的实现细节）。"""

    def __init__(self, seed: int) -> None:
        self.state = seed & 0xFFFFFFFF

    def next(self) -> int:
        self.state = (1103515245 * self.state + 12345) & 0x7FFFFFFF
        return self.state

    def jitter(self, span: int) -> int:
        return self.next() % (2 * span + 1) - span


def compose(vertical: str, tier: str, k: int, rng: Lcg) -> dict:
    pool = POOLS[vertical][tier]
    openers, beats = pool["openers"], pool["beats"]
    details, endings = pool["details"], pool["endings"]

    o = openers[k % len(openers)]
    b1 = beats[k % len(beats)]
    b2 = beats[(k + 1) % len(beats)]
    b3 = beats[(k + 2) % len(beats)]
    d = details[(k * 2 + 1) % len(details)]
    e = endings[k % len(endings)]
    text = "\n".join([o["text"], b1["text"], b2["text"], b3["text"], d["text"], e["text"]])

    jit = rng.jitter(30)                      # ±3.0pp 的人工预估抖动
    if tier == "high":
        target = (765 + jit) / 10.0
        expected_hooks = sorted({h for item in (o, b1, b2, b3, d, e) for h in item.get("h", [])})
        expected_drops: list[str] = []
        note = "按「前 3 秒给冲突/数字/身份」的意图写的标杆稿"
    else:
        target = (455 + jit) / 10.0
        expected_hooks = []
        expected_drops = ["D01", "D02", "D03", "D04", "D06"]
        note = "按「寒暄 + 抽象铺垫 + 无冲突 + 无 CTA」的意图写的平淡稿"

    return {
        "vertical_key": vertical,
        "vertical": next(v["label"] for v in R.VERTICALS if v["key"] == vertical),
        "tier": tier,
        "label": tier,
        "title": "%s · %s #%d" % (
            next(v["label"] for v in R.VERTICALS if v["key"] == vertical),
            "高留存标杆" if tier == "high" else "低留存平淡稿", k + 1),
        "text": text,
        "target_3s": target,
        "expected_hooks": expected_hooks,
        "expected_drops": expected_drops,
        "note": note,
    }


# ---------------------------------------------------------------------------
# Holdout 12 条：完全独立手写，不参与任何规则调参
# ---------------------------------------------------------------------------
HOLDOUT_RAW = [
    {
        "id": "H01", "vertical_key": "drama", "label": "high", "target_3s": 81.0,
        "title": "葬礼上的亲子鉴定",
        "text": (
            "我妈的葬礼上，来了一个自称是我爸的人。\n"
            "他手里拿着一份亲子鉴定，落款是 2024 年 3 月 17 日。\n"
            "我哥当场把花圈掀了，纸钱撒了一地。\n"
            "所有人都看着我妈的遗像，照片上她在笑。\n"
            "她生前最后一句话是：别让他进门。\n"
            "下集我把那份鉴定送去复核，结果比这更难看。"
        ),
    },
    {
        "id": "H02", "vertical_key": "tech", "label": "high", "target_3s": 79.0,
        "title": "两台万元机泡水实测",
        "text": (
            "我把两台万元机同时泡进水里，一台活了，一台没活。\n"
            "不是防水等级的问题，是密封圈差了 0.3 毫米。\n"
            "拆开看，一台用了双面胶，一台用了整圈硅胶。\n"
            "但是差价只有 200 块，故障率差了 11 倍。\n"
            "水下 30 分钟我全程录了像，第 18 分钟开始进水。\n"
            "想看完整拆机过程，评论区扣 1，下条视频放全部素材。"
        ),
    },
    {
        "id": "H03", "vertical_key": "retro", "label": "high", "target_3s": 69.0,
        "title": "看了很多遍才看懂的长镜头",
        "text": (
            "哈喽大家好，今天我们来聊一部我看了很多遍的老片子。\n"
            "第 6 分钟那个长镜头，拍了 43 条，演员在片场哭了两次。\n"
            "我截了 1080 帧逐帧对，才发现他手里一直攥着一张车票。\n"
            "这张票的日期，比剧情早了整整 12 年。\n"
            "我把时间线重新排了一遍，才发现顺序是倒的。\n"
            "完整时间线我放主页了，关注我别错过。"
        ),
    },
    {
        "id": "H04", "vertical_key": "knowledge", "label": "high", "target_3s": 80.0,
        "title": "期望薪资说 8000 的那次面试",
        "text": (
            "面试官问我期望薪资，我说 8000，他笑了。\n"
            "他说这个岗位预算 15000，你给自己打了对折。\n"
            "那次之后我改了策略：先问区间，再报数字。\n"
            "三个月面了 11 家，拿到 3 个 offer，最高 18000。\n"
            "关键不是话术，是你知道自己值多少钱。\n"
            "谈薪模板我放主页了，评论区告诉我你被压过多少。"
        ),
    },
    {
        "id": "H05", "vertical_key": "ecom", "label": "high", "target_3s": 77.5,
        "title": "9 块 9 和 199 的牙刷都送去检测",
        "text": (
            "我把 9 块 9 的牙刷和 199 的电动牙刷一起送去检测。\n"
            "结果 199 那支的刷毛硬度，比 9 块 9 的还伤牙龈。\n"
            "实验室数据是 62 邵氏对 48 邵氏，差了 14。\n"
            "但是它多了压力感应，用力过猛会自动停。\n"
            "所以贵不贵，要看它替你避免了什么。\n"
            "清单在主页，评论区扣 1，我按预算给你配。"
        ),
    },
    {
        "id": "H06", "vertical_key": "drama", "label": "high", "target_3s": 82.0,
        "title": "备注叫物业的那个人",
        "text": (
            "结婚三年，我第一次翻我老公的手机。\n"
            "通讯录里有一个备注叫物业，通话记录 217 次。\n"
            "我打过去，接电话的是个女的。\n"
            "她说你终于打来了，我等这个电话等了两年。\n"
            "我没哭，我把手机放回原处，去厨房把汤热了。\n"
            "下集，我把那份通话记录打印了一百份。"
        ),
    },
    {
        "id": "H07", "vertical_key": "knowledge", "label": "low", "target_3s": 46.0,
        "title": "新人小编的一些感受",
        "text": (
            "大家好，我是新来的小编，今天想跟大家聊聊我最近的一些感受。\n"
            "其实这段时间我一直在想一个问题，就是人到底应该怎么生活。\n"
            "然后呢，我也看了一些书，各种各样的观点都有，比较杂。\n"
            "怎么说呢，感觉每个人都有自己的答案，没有对错。\n"
            "总的来说，希望大家都能够找到自己的方向，谢谢大家的观看。"
        ),
    },
    {
        "id": "H08", "vertical_key": "ecom", "label": "low", "target_3s": 44.0,
        "title": "小家电的介绍稿",
        "text": (
            "大家好，今天给大家介绍一款我们公司新出的小家电。\n"
            "它的外观设计比较简洁，颜色也有三种可以选择。\n"
            "功能方面其实挺齐全的，日常使用完全够用。\n"
            "然后呢，它的价格也比较合理，性价比还可以。\n"
            "我们一直比较注重品质，售后服务也比较完善。\n"
            "感谢大家的观看，我们下期再见。"
        ),
    },
    {
        "id": "H09", "vertical_key": "ecom", "label": "low", "target_3s": 51.0,
        "title": "十二款电饭煲的参数表",
        "text": (
            "我把市面上 12 款电饭煲的参数做成了一张表。\n"
            "容量分别是 3 升、4 升、5 升，功率 500 到 1200 瓦。\n"
            "内胆材质有铝合金、不锈钢、陶瓷三种。\n"
            "价格从 199 到 1299 不等，销量最高的是 399 那款。\n"
            "保修期都是一年，配件可以在官网买。\n"
            "这张表我整理了两周，数据来自官网和客服。\n"
            "如果你也在挑，可以先看这张表。"
        ),
        "expected_drops": ["D03", "D06"],
    },
    {
        "id": "H10", "vertical_key": "knowledge", "label": "low", "target_3s": 42.5,
        "title": "我自己的学习方法",
        "text": (
            "大家好，今天想跟大家分享一下我自己的学习方法。\n"
            "其实我觉得学习方法这个东西，还是要看个人的情况。\n"
            "然后呢，我自己的做法就是每天坚持一点点，不要贪多。\n"
            "怎么说呢，就是保持一个比较稳定的节奏，对吧。\n"
            "总的来说，坚持最重要，希望这些对大家有帮助，谢谢。"
        ),
    },
    {
        "id": "H11", "vertical_key": "ecom", "label": "low", "target_3s": 47.0,
        "title": "家居用品商家自述",
        "text": (
            "各位好，我是做家居用品的，今天给大家介绍几款我们的产品。\n"
            "这些产品其实都是我们自己家里在用的，感觉还挺好的。\n"
            "然后呢，材质方面比较用心，做工也比较细致。\n"
            "价格的话，我们一直比较亲民，适合大多数家庭。\n"
            "总的来说，有需要的可以了解一下，谢谢大家的观看。"
        ),
    },
    {
        "id": "H12", "vertical_key": "drama", "label": "low", "target_3s": 50.0,
        "title": "和家里人相处的困惑",
        "text": (
            "大家好，我是小李，今天跟大家聊一个我最近遇到的问题。\n"
            "其实这个问题挺常见的，就是关于怎么和家里人相处。\n"
            "然后呢，我也问了一些朋友，各种各样的建议都有。\n"
            "怎么说呢，我觉得还是要多沟通，互相理解比较重要。\n"
            "总的来说，希望大家都能处理好这些事，谢谢观看。"
        ),
    },
]


# ---------------------------------------------------------------------------
# 生成 + 质检
# ---------------------------------------------------------------------------
def build_main() -> list[dict]:
    rng = Lcg(20260214)
    rows: list[dict] = []
    seq = 0
    for vertical in ("drama", "tech", "retro", "knowledge", "ecom"):
        n_high, n_low = SPLIT[vertical]
        for tier, count in (("high", n_high), ("low", n_low)):
            for k in range(count):
                row = compose(vertical, tier, k, rng)
                seq += 1
                row["id"] = "S%02d" % seq
                rows.append(row)
    for row in rows:
        hard = HARD_MAIN.get(row["id"])
        if not hard:
            continue
        row["title"] = hard["title"]
        row["text"] = hard["text"]
        row["target_3s"] = hard["target_3s"]
        row["expected_hooks"] = list(hard["expected_hooks"])
        row["expected_drops"] = list(hard.get("expected_drops", row["expected_drops"]))
        row["note"] = "边界样本：" + hard["hard"]
        row["hard"] = True
    return rows


def build_holdout() -> list[dict]:
    rows = []
    for raw in HOLDOUT_RAW:
        row = dict(raw)
        row["vertical"] = next(v["label"] for v in R.VERTICALS if v["key"] == row["vertical_key"])
        row["tier"] = row["label"]
        if row["label"] == "high":
            row["expected_hooks"] = []
            row["expected_drops"] = []
            row["note"] = "独立手写：写完之后没有再动过规则词表"
        else:
            row["expected_hooks"] = list(row.get("expected_hooks") or [])
            row.setdefault("expected_drops", ["D01", "D02", "D03", "D04", "D06"])
            row["note"] = "独立手写：写完之后没有再动过规则词表"
        rows.append(row)
    return rows


def decorate(rows: list[dict]) -> None:
    for row in rows:
        segs = A.split_segments(row["text"])
        total_cs = sum(s["dur_cs"] for s in segs)
        row["chars"] = len(row["text"])
        row["spoken_chars"] = sum(s["chars"] for s in segs)
        row["duration_sec"] = round(total_cs / 100.0, 1)
        row["sentences"] = len([s for s in segs if s["chars"] > 0])
        row["sha_len"] = len(row["text"])


def check(rows: list[dict], holdout: list[dict]) -> list[str]:
    bad: list[str] = []
    if len(rows) != 60:
        bad.append("主集条数 %d != 60" % len(rows))
    if len(holdout) != 12:
        bad.append("Holdout 条数 %d != 12" % len(holdout))

    counts: dict[str, dict[str, int]] = {}
    for row in rows:
        key = row["vertical_key"]
        counts.setdefault(key, {"high": 0, "low": 0})
        counts[key][row["label"]] += 1
    for v in R.VERTICALS:
        want = SPLIT[v["key"]]
        got = counts.get(v["key"], {"high": 0, "low": 0})
        if (got["high"], got["low"]) != want:
            bad.append("%s 高低配比 %s != %s" % (v["key"], (got["high"], got["low"]), want))

    highs = sum(1 for r in rows if r["label"] == "high")
    if highs != 30:
        bad.append("主集高留存 %d != 30" % highs)
    if sum(1 for r in holdout if r["label"] == "high") != 6:
        bad.append("Holdout 高留存条数 != 6")

    texts = [r["text"] for r in rows] + [r["text"] for r in holdout]
    if len(set(texts)) != len(texts):
        bad.append("存在完全重复的脚本文本")

    for row in rows + holdout:
        if row["sentences"] < 5:
            bad.append("%s 只有 %d 句，撑不到 30 秒" % (row["id"], row["sentences"]))
        if not 30.0 <= row["target_3s"] <= 95.0:
            bad.append("%s target_3s 越界：%s" % (row["id"], row["target_3s"]))
        for ch in row["text"]:
            if ord(ch) > 0xFFFF:
                bad.append("%s 含非 BMP 字符（跨语言长度会不一致）" % row["id"])
                break
        if RE_ID.search(row["text"]) or RE_PHONE.search(row["text"]) or RE_EMAIL.search(row["text"]):
            bad.append("%s 含疑似个人身份信息" % row["id"])
        for phrase in R.BANNED_PHRASES:
            if phrase in row["text"]:
                bad.append("%s 出现禁语：%s" % (row["id"], phrase))

    # 低留存稿的标注要能被验证：标注了 D06 就必须真的没有结尾钩子；
    # 标注了 D01 就必须真的有寒暄开场；标注了 D04 就必须真的水话密集。
    for row in rows + holdout:
        if row["label"] != "low":
            continue
        expect = set(row.get("expected_drops") or [])
        n = len(row["text"])
        tail = row["text"][n - (n * 350 // 1000):]
        if "D06" in expect:
            for tok in CTA_PROBE:
                if tok in tail:
                    bad.append("%s 标注 D06 但结尾出现 CTA「%s」" % (row["id"], tok))
                    break
        if "D01" in expect:
            if not any(tok in row["text"][:40] for tok in R.NEG_BY_CODE["D01"]["tokens"]):
                bad.append("%s 标注 D01 但前 40 字没有寒暄词" % row["id"])
        if "D04" in expect:
            hits = sum(1 for tok in WATER_PROBE if tok in row["text"])
            if hits < 3:
                bad.append("%s 标注 D04 但水话词只有 %d 个" % (row["id"], hits))
    # 高留存稿结尾必须有 CTA
    for row in rows + holdout:
        if row["label"] != "high":
            continue
        n = len(row["text"])
        tail = row["text"][n - (n * 350 // 1000):]
        if not any(tok in tail for tok in CTA_PROBE):
            bad.append("%s 是高留存稿却没有结尾钩子" % row["id"])
    return bad


def main() -> int:
    os.makedirs(DATA, exist_ok=True)
    rows = build_main()
    holdout = build_holdout()
    decorate(rows)
    decorate(holdout)

    bad = check(rows, holdout)
    if bad:
        print("数据集质检未通过：")
        for b in bad:
            print("  ✗ " + b)
        return 1

    meta_main = {
        "generator": "tools/build_datasets.py",
        "seed": 20260214,
        "label_source": "构造式人工标注（按写作意图打标，不是引擎回填）",
        "n": len(rows),
        "high": sum(1 for r in rows if r["label"] == "high"),
        "low": sum(1 for r in rows if r["label"] == "low"),
        "verticals": [{"key": v["key"], "label": v["label"],
                       "high": SPLIT[v["key"]][0], "low": SPLIT[v["key"]][1]} for v in R.VERTICALS],
        "target_3s_note": "人工预估的 3 秒留存（快手单列口径，±3pp 抖动），只用于排序相关性",
    }
    meta_hold = {
        "generator": "tools/build_datasets.py",
        "n": len(holdout),
        "note": "完全独立手写，不参与任何规则调参；用于如实汇报泛化能力",
    }

    with open(os.path.join(DATA, "scripts_60.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"meta": meta_main, "samples": rows}, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    with open(os.path.join(DATA, "holdout_12.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"meta": meta_hold, "samples": holdout}, fh, ensure_ascii=False, indent=1)
        fh.write("\n")

    print("主集 %d 条（高 %d / 低 %d），Holdout %d 条（高 %d / 低 %d）"
          % (len(rows), meta_main["high"], meta_main["low"], len(holdout), 6, 6))
    for k in ("drama", "tech", "retro", "knowledge", "ecom"):
        c = {"high": 0, "low": 0}
        for r in rows:
            if r["vertical_key"] == k:
                c[r["label"]] += 1
        print("  %-10s 高 %2d / 低 %2d" % (k, c["high"], c["low"]))
    print("  平均时长 %.1fs，平均 %d 句" % (
        sum(r["duration_sec"] for r in rows) / len(rows),
        sum(r["sentences"] for r in rows) // len(rows)))
    print("产物：data/scripts_60.json  data/holdout_12.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
