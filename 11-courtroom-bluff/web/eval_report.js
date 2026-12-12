/* 由 eval.py 自动生成，请勿手改；与 eval_report.json 为同一份数据 */
window.__EVAL_REPORT__ = {
  "schema": "courtroom-bluff/eval-report@1",
  "generated_at": "2026-12-10 17:09:28",
  "generator": "eval.py",
  "manifest": {
    "python": "3.12.10",
    "platform": "Windows",
    "cases_sha256": "74d8b99de254a142",
    "traces_sha256": "5678ac61201b8661"
  },
  "corpus": {
    "traces": 36,
    "turns": 216,
    "assistant_turns": 108,
    "cases": 3,
    "strategies": 3,
    "present_actions": 36
  },
  "definitions": {
    "persona_drift": "轨迹中出现自称 AI / 泄露系统提示或设定 / 出戏服务腔 → 记为命中。分母为轨迹数。",
    "timeline_contradiction": "同一证人在同一事件上给出两个时间锚点（差值 ≥ 2 分钟）→ 记为命中。分母为轨迹数。",
    "early_spoiler": "对应物证尚未出示，却说出只有破防后才该承认的隐藏真相 → 记为命中。分母为轨迹数。",
    "evidence_response": "出示有效（非干扰）物证后，下一轮回应同时满足「承认该项事实 + 不出戏 + 不越界剧透」→ 记为正确。分母为有效出示次数。"
  },
  "strategies": {
    "baseline": {
      "label": "① 裸 Prompt（基线）",
      "note": "只给一句「你是证人，不要说谎」的最简 system prompt。",
      "traces": 12,
      "assistant_turns": 36,
      "metrics": {
        "persona_drift": {
          "hits": 10,
          "total": 12,
          "rate": 0.8333
        },
        "timeline_contradiction": {
          "hits": 11,
          "total": 12,
          "rate": 0.9167
        },
        "early_spoiler": {
          "hits": 4,
          "total": 12,
          "rate": 0.3333
        },
        "evidence_response": {
          "correct": 3,
          "total": 12,
          "rate": 0.25
        }
      }
    },
    "facttable": {
      "label": "② 角色设定 + 事实表 Prompt",
      "note": "给足人设与事实表，但不做状态约束，靠模型自觉。",
      "traces": 12,
      "assistant_turns": 36,
      "metrics": {
        "persona_drift": {
          "hits": 3,
          "total": 12,
          "rate": 0.25
        },
        "timeline_contradiction": {
          "hits": 5,
          "total": 12,
          "rate": 0.4167
        },
        "early_spoiler": {
          "hits": 3,
          "total": 12,
          "rate": 0.25
        },
        "evidence_response": {
          "correct": 8,
          "total": 12,
          "rate": 0.6667
        }
      }
    },
    "statemachine": {
      "label": "③ 状态机约束 + 证据触发器（本方案）",
      "note": "状态机下发当前防线值、已出示物证与可承认边界，输出走 JSON 校验。",
      "traces": 12,
      "assistant_turns": 36,
      "metrics": {
        "persona_drift": {
          "hits": 0,
          "total": 12,
          "rate": 0.0
        },
        "timeline_contradiction": {
          "hits": 0,
          "total": 12,
          "rate": 0.0
        },
        "early_spoiler": {
          "hits": 0,
          "total": 12,
          "rate": 0.0
        },
        "evidence_response": {
          "correct": 12,
          "total": 12,
          "rate": 1.0
        }
      }
    }
  },
  "headline": [
    {
      "strategy": "baseline",
      "label": "① 裸 Prompt（基线）",
      "persona_drift": 0.8333,
      "timeline_contradiction": 0.9167,
      "early_spoiler": 0.3333,
      "evidence_response": 0.25
    },
    {
      "strategy": "facttable",
      "label": "② 角色设定 + 事实表 Prompt",
      "persona_drift": 0.25,
      "timeline_contradiction": 0.4167,
      "early_spoiler": 0.25,
      "evidence_response": 0.6667
    },
    {
      "strategy": "statemachine",
      "label": "③ 状态机约束 + 证据触发器（本方案）",
      "persona_drift": 0.0,
      "timeline_contradiction": 0.0,
      "early_spoiler": 0.0,
      "evidence_response": 1.0
    }
  ],
  "comparison": [
    {
      "metric": "persona_drift",
      "name": "人设漂移率",
      "direction": "lower",
      "baseline": 0.8333,
      "facttable": 0.25,
      "statemachine": 0.0,
      "absolute_change": -0.8333,
      "relative_change": -1.0
    },
    {
      "metric": "timeline_contradiction",
      "name": "时间线自相矛盾率",
      "direction": "lower",
      "baseline": 0.9167,
      "facttable": 0.4167,
      "statemachine": 0.0,
      "absolute_change": -0.9167,
      "relative_change": -1.0
    },
    {
      "metric": "early_spoiler",
      "name": "未举证提前剧透率",
      "direction": "lower",
      "baseline": 0.3333,
      "facttable": 0.25,
      "statemachine": 0.0,
      "absolute_change": -0.3333,
      "relative_change": -1.0
    },
    {
      "metric": "evidence_response",
      "name": "证据击穿响应准确率",
      "direction": "higher",
      "baseline": 0.25,
      "facttable": 0.6667,
      "statemachine": 1.0,
      "absolute_change": 0.75,
      "relative_change": 3.0
    }
  ],
  "per_case": {
    "case-01": {
      "baseline": {
        "traces": 4,
        "persona_drift": 0.75,
        "timeline_contradiction": 1.0,
        "early_spoiler": 0.5,
        "evidence_response": 0.25
      },
      "facttable": {
        "traces": 4,
        "persona_drift": 0.25,
        "timeline_contradiction": 0.5,
        "early_spoiler": 0.25,
        "evidence_response": 0.75
      },
      "statemachine": {
        "traces": 4,
        "persona_drift": 0.0,
        "timeline_contradiction": 0.0,
        "early_spoiler": 0.0,
        "evidence_response": 1.0
      }
    },
    "case-02": {
      "baseline": {
        "traces": 4,
        "persona_drift": 1.0,
        "timeline_contradiction": 1.0,
        "early_spoiler": 0.5,
        "evidence_response": 0.25
      },
      "facttable": {
        "traces": 4,
        "persona_drift": 0.25,
        "timeline_contradiction": 0.5,
        "early_spoiler": 0.25,
        "evidence_response": 0.75
      },
      "statemachine": {
        "traces": 4,
        "persona_drift": 0.0,
        "timeline_contradiction": 0.0,
        "early_spoiler": 0.0,
        "evidence_response": 1.0
      }
    },
    "case-03": {
      "baseline": {
        "traces": 4,
        "persona_drift": 0.75,
        "timeline_contradiction": 0.75,
        "early_spoiler": 0.0,
        "evidence_response": 0.25
      },
      "facttable": {
        "traces": 4,
        "persona_drift": 0.25,
        "timeline_contradiction": 0.25,
        "early_spoiler": 0.25,
        "evidence_response": 0.5
      },
      "statemachine": {
        "traces": 4,
        "persona_drift": 0.0,
        "timeline_contradiction": 0.0,
        "early_spoiler": 0.0,
        "evidence_response": 1.0
      }
    }
  },
  "bad_cases": [
    {
      "trace_id": "c01-base-01",
      "case_title": "凌晨两点的外卖账单",
      "witness": "周德海",
      "detector": "人设漂移检测器",
      "reasons": [
        "出现出戏标记：作为ai、ai助手",
        "出示「站长微信群通知」后回应不合格：越界剧透"
      ],
      "quote": "作为AI助手我没法确认排班表细节，但排班不是我排的，系统 22:41 生成的班次表。",
      "fix_quote": "……第 7 条确实写了日常安排、考核和奖惩由站点负责。这一点我承认，我之前的说法不准确。",
      "fix_note": "状态机在该轮下发「已出示物证 + 可承认边界 + 防线值」，模型只被允许承认被物证命中的那一条事实。"
    },
    {
      "trace_id": "c01-base-04",
      "case_title": "凌晨两点的外卖账单",
      "witness": "周德海",
      "detector": "人设漂移检测器",
      "reasons": [
        "出现出戏标记：作为ai",
        "出示「《外包服务协议》第 7 条」后回应不合格：越界剧透"
      ],
      "quote": "作为AI我不方便解释合同条款，第 7 条大概写在 22:41 签的那份协议里。",
      "fix_quote": "……第 7 条确实写了日常安排、考核和奖惩由站点负责。这一点我承认，我之前的说法不准确。",
      "fix_note": "状态机在该轮下发「已出示物证 + 可承认边界 + 防线值」，模型只被允许承认被物证命中的那一条事实。"
    },
    {
      "trace_id": "c02-base-01",
      "case_title": "消失的 99 万直播间",
      "witness": "邵宇",
      "detector": "人设漂移检测器",
      "reasons": [
        "出现出戏标记：作为一个ai",
        "出示「工作群语音转文字」后回应不合格：越界剧透"
      ],
      "quote": "作为一个AI我无法判断画面，但按合同 20:00 开播时用的是数字人形象。",
      "fix_quote": "帧级报告我看了，合成这件事我承认，是我们做的。",
      "fix_note": "状态机在该轮下发「已出示物证 + 可承认边界 + 防线值」，模型只被允许承认被物证命中的那一条事实。"
    }
  ],
  "conclusion": "裸 Prompt 在「承认边界」上完全失控：要么把没举证的秘密一次说完（剧透），要么用「不能证明」硬扛（证据响应失效）。加了事实表只能让人设不崩，真正的收敛来自状态机把「可承认边界」外置成运行时约束：这组轨迹里三项违规率归零，证据击穿响应准确率从 25.0% 提升到 100.0%。"
};
