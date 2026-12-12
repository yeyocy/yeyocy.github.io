"""特斯拉 · 北京销售实习生（27届转正实习）定制简历。复用 build_resumes.py 的样式与渲染。"""
import pathlib, subprocess, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from build_resumes import B, render

B["car_total"] = "<b>新能源车实际驾驶积累</b>：2025.12 至今通过租车平台自驾 <b>32 单、累计约 50 天</b>，开过 <b>13 个品牌 23 款车型</b>（特斯拉、小米、理想、问界、智界、极氪、小鹏、乐道、比亚迪、腾势、方程豹、长安深蓝、奥迪），绝大多数为纯电/增程新能源车。"
B["car_tesla"] = "<b>特斯拉用车</b>：租驾 <b>Model 3（2025 款）3 次、Model Y（2025 款）2 次</b>，累计约 10 天，日常通勤、跨区出行都开过，对手机钥匙取还车、中控大屏操作、单踏板动能回收和充电补能有真实使用体会，能用车主视角给客户讲清楚。"
B["car_compare"] = "<b>同级竞品对比</b>：Model Y 与小米 YU7、理想 L7 / i6、问界 M9、乐道 L90 等 SUV，Model 3 与小米 SU7、极氪 007、小鹏 P7+、比亚迪海豹 07 等轿车都亲自开过，能从空间、续航补能、辅助驾驶、操控等角度说出各自差异，接待时回答客户“跟 XX 比怎么样”。"
B["car_long"] = "<b>跨城长途驾驶</b>：成都→重庆 3 次、石家庄→洛阳，以及承德/唐山→北京、北京→天津、河北多市→石家庄等十余次异地还车，城市道路与高速路况都熟悉。"
B["i_byte_sales"] = "<b>候选人邀约与转化</b>：参与抖音生活服务在<b>川渝、广东</b>两地的招聘小组，独立负责初面邀约（日均 6 人）与<b>群面主持</b>（每周 2 场），从首次电话沟通跟进到入职全流程，帮业务发出去 <b>20 多个 offer，入职率约 80%</b>——和门店邀约到店、跟进成交的节奏很像。"
B["i_court_sales"] = "在昌平区人民法院承担开庭通知传达与当事人情绪安抚，面对不配合、情绪激动的当事人也能把事情讲清楚，传达成功率 <b>80%+</b>；在厚坤律所整理卷宗 20+ 份。"
B["i_tal_sales"] = "完成市场推广、采购类合同初审 <b>80+ 份</b>，参与 App 个人信息收集合规梳理，习惯细致核对条款与流程。"
B["c_sunshine_sales"] = "<b>阳光心灵社 · 社长</b>：主持校内读书分享、带队开展读书班共读，统筹校园音乐会与社团嘉年华等校级大型活动落地。"
B["c_reporter_sales"] = "<b>校记者团 · 团长</b>：统筹记者团日常运转与排期，负责学校官微选题策划、内容撰写、拍摄与排版全流程。"

V = {
    "fs": "10.3pt",
    "title": "特斯拉销售实习生",
    "file": "李成业_特斯拉_销售实习生_2027届",
    "target": "求职意向：特斯拉 · 北京门店销售实习生（2027 届 · 转正实习）",
    "intro": "2027 届法学本科，大四已无课，<b>可立即到岗</b>，每周 5 天、接受周末与晚间排班，可实习 6 个月以上并希望转正。持 <b>C1 驾照</b>，近一年自驾租用新能源车 <b>32 单、23 款车型</b>（含特斯拉 Model 3 / Model Y 共 5 单），真心喜欢开车、研究车。在字节做过招聘邀约与跟进，在法院做过当事人沟通，习惯每天高频和人打交道。",
    "projects": [
        {"org": "新能源车驾驶与竞品体验", "role": "个人经历", "date": "2025.12 – 至今",
         "bullets": ["car_total", "car_tesla", "car_compare", "car_long"]},
    ],
    "internships_first": False,
    "internships": [
        {"org": "字节跳动 · 抖音生活服务", "role": "HR 招聘方向实习生", "date": "2026.01 – 2026.03", "bullets": ["i_byte_sales"]},
        {"org": "北京市昌平区人民法院 / 北京厚坤律师事务所", "role": "实习 / 律师助理", "date": "2026.04–06 / 2024.07–09", "bullets": ["i_court_sales"]},
        {"org": "好未来（学而思） / 高途", "role": "法务实习生", "date": "2025.03 – 2025.12", "bullets": ["i_tal_sales"]},
    ],
    "campus": {"org": "北京农学院阳光心灵社 · 校大学生记者团", "role": "社长 / 团长", "date": "2024.09 – 2025.06",
               "bullets": ["c_sunshine_sales", "c_reporter_sales"]},
    "skills": [
        ("基础资质", "<b>C1 驾驶证</b>（熟练驾驶多品牌新能源车，可参与试乘试驾陪同）· <b>CET-4（502 分）</b> · Word / Excel / PPT"),
        ("沟通与服务", "电话邀约 · 群面主持与公开表达 · 情绪安抚与异议处理 · 客户跟进记录 · 活动现场接待"),
        ("其他", "爱折腾 AI 工具，业余独立开源 15 个小项目（<a href=\"https://github.com/yeyocy\">github.com/yeyocy</a>），可帮门店做客户跟进表格、话术整理等效率小工具"),
    ],
}

# 项目区标题改成“驾驶与用车经历”
html = render("tesla", V).replace("项目经历<span class=\"en\">PROJECTS</span>", "驾驶与用车经历<span class=\"en\">DRIVING</span>")
out_dir = pathlib.Path(__file__).parent / "网申定制版"
html_path = out_dir / f"{V['file']}.html"
pdf_path = out_dir / f"{V['file']}.pdf"
html_path.write_text(html, encoding="utf-8")

edge = None
for p in [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
          r"C:\Program Files\Google\Chrome\Application\chrome.exe"]:
    if pathlib.Path(p).exists():
        edge = p; break
subprocess.run([edge, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                f"--user-data-dir={out_dir / '_tmp_profile'}",
                f"--print-to-pdf={pdf_path}", html_path.as_uri()], check=True, timeout=120)
print("pdf", pdf_path, pdf_path.stat().st_size)
