/* 由 tools/export_parity.py 从 Python 状态机导出，请勿手改 */
window.__ENGINE_PARITY__ = {
  "generated_at": "2026-12-10 17:07:54",
  "cases": [
    {
      "case_id": "case-01",
      "steps": [
        {
          "kind": "focus",
          "arg": "w1",
          "expect": {
            "conviction": 18,
            "defense": {
              "w1": 78,
              "w2": 62,
              "w3": 70
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 0,
            "turns_left": 10,
            "turns": 0
          }
        },
        {
          "kind": "ask",
          "arg": "当晚的排班表是谁排的？",
          "expect": {
            "conviction": 18,
            "defense": {
              "w1": 73,
              "w2": 62,
              "w3": 70
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 0,
            "turns_left": 9,
            "turns": 1
          }
        },
        {
          "kind": "present",
          "arg": "E1",
          "expect": {
            "conviction": 30,
            "defense": {
              "w1": 61,
              "w2": 62,
              "w3": 70
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 1,
            "turns_left": 8,
            "turns": 2
          }
        },
        {
          "kind": "present",
          "arg": "D1",
          "expect": {
            "conviction": 24,
            "defense": {
              "w1": 69,
              "w2": 62,
              "w3": 70
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 1,
            "turns_left": 7,
            "turns": 3
          }
        },
        {
          "kind": "present",
          "arg": "E3",
          "expect": {
            "conviction": 22,
            "defense": {
              "w1": 71,
              "w2": 62,
              "w3": 70
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 1,
            "turns_left": 6,
            "turns": 4
          }
        },
        {
          "kind": "challenge",
          "arg": "X7",
          "expect": {
            "conviction": 25,
            "defense": {
              "w1": 65,
              "w2": 62,
              "w3": 70
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 1,
            "turns_left": 5,
            "turns": 5
          }
        },
        {
          "kind": "focus",
          "arg": "w2",
          "expect": {
            "conviction": 25,
            "defense": {
              "w1": 65,
              "w2": 62,
              "w3": 70
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 1,
            "turns_left": 5,
            "turns": 5
          }
        },
        {
          "kind": "present",
          "arg": "E1",
          "expect": {
            "conviction": 37,
            "defense": {
              "w1": 65,
              "w2": 46,
              "w3": 70
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 2,
            "turns_left": 4,
            "turns": 6
          }
        },
        {
          "kind": "ask",
          "arg": "系统给你的配送时间有多长？超时怎么算？",
          "expect": {
            "conviction": 37,
            "defense": {
              "w1": 65,
              "w2": 38,
              "w3": 70
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 2,
            "turns_left": 3,
            "turns": 7
          }
        },
        {
          "kind": "focus",
          "arg": "w3",
          "expect": {
            "conviction": 37,
            "defense": {
              "w1": 65,
              "w2": 38,
              "w3": 70
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 2,
            "turns_left": 3,
            "turns": 7
          }
        },
        {
          "kind": "present",
          "arg": "E5",
          "expect": {
            "conviction": 44,
            "defense": {
              "w1": 65,
              "w2": 38,
              "w3": 48
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 2,
            "turns_left": 2,
            "turns": 8
          }
        },
        {
          "kind": "ask",
          "arg": "气象台发了暴雨蓝色预警，平台收到了吗？",
          "expect": {
            "conviction": 49,
            "defense": {
              "w1": 65,
              "w2": 38,
              "w3": 42
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 3,
            "turns_left": 1,
            "turns": 9
          }
        }
      ]
    },
    {
      "case_id": "case-02",
      "steps": [
        {
          "kind": "focus",
          "arg": "w1",
          "expect": {
            "conviction": 18,
            "defense": {
              "w1": 76,
              "w2": 64,
              "w3": 58
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 0,
            "turns_left": 10,
            "turns": 0
          }
        },
        {
          "kind": "ask",
          "arg": "为什么不给合成内容加 AI 标识？",
          "expect": {
            "conviction": 18,
            "defense": {
              "w1": 70,
              "w2": 64,
              "w3": 58
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 0,
            "turns_left": 9,
            "turns": 1
          }
        },
        {
          "kind": "present",
          "arg": "E3",
          "expect": {
            "conviction": 33,
            "defense": {
              "w1": 48,
              "w2": 64,
              "w3": 58
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 1,
            "turns_left": 8,
            "turns": 2
          }
        },
        {
          "kind": "present",
          "arg": "D1",
          "expect": {
            "conviction": 27,
            "defense": {
              "w1": 56,
              "w2": 64,
              "w3": 58
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 1,
            "turns_left": 7,
            "turns": 3
          }
        },
        {
          "kind": "challenge",
          "arg": "X7",
          "expect": {
            "conviction": 30,
            "defense": {
              "w1": 50,
              "w2": 64,
              "w3": 58
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 1,
            "turns_left": 6,
            "turns": 4
          }
        },
        {
          "kind": "focus",
          "arg": "w2",
          "expect": {
            "conviction": 30,
            "defense": {
              "w1": 50,
              "w2": 64,
              "w3": 58
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 1,
            "turns_left": 6,
            "turns": 4
          }
        },
        {
          "kind": "present",
          "arg": "E3",
          "expect": {
            "conviction": 45,
            "defense": {
              "w1": 50,
              "w2": 44,
              "w3": 58
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 2,
            "turns_left": 5,
            "turns": 5
          }
        },
        {
          "kind": "ask",
          "arg": "训练素材是从哪里来的？有没有授权？",
          "expect": {
            "conviction": 55,
            "defense": {
              "w1": 50,
              "w2": 37,
              "w3": 58
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 4,
            "turns_left": 4,
            "turns": 6
          }
        },
        {
          "kind": "focus",
          "arg": "w3",
          "expect": {
            "conviction": 60,
            "defense": {
              "w1": 50,
              "w2": 37,
              "w3": 58
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 5,
            "turns_left": 4,
            "turns": 6
          }
        },
        {
          "kind": "present",
          "arg": "E2",
          "expect": {
            "conviction": 68,
            "defense": {
              "w1": 50,
              "w2": 37,
              "w3": 42
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 5,
            "turns_left": 3,
            "turns": 7
          }
        },
        {
          "kind": "ask",
          "arg": "直播里「全网最低价」「她本人亲自推荐」这些话术，是谁定的？",
          "expect": {
            "conviction": 68,
            "defense": {
              "w1": 50,
              "w2": 37,
              "w3": 35
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 5,
            "turns_left": 2,
            "turns": 8
          }
        }
      ]
    },
    {
      "case_id": "case-03",
      "steps": [
        {
          "kind": "focus",
          "arg": "w1",
          "expect": {
            "conviction": 18,
            "defense": {
              "w1": 74,
              "w2": 60,
              "w3": 66
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 0,
            "turns_left": 10,
            "turns": 0
          }
        },
        {
          "kind": "ask",
          "arg": "你说只有苏念的账号有操作记录，日志在哪？",
          "expect": {
            "conviction": 18,
            "defense": {
              "w1": 69,
              "w2": 60,
              "w3": 66
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 0,
            "turns_left": 9,
            "turns": 1
          }
        },
        {
          "kind": "present",
          "arg": "E1",
          "expect": {
            "conviction": 37,
            "defense": {
              "w1": 47,
              "w2": 60,
              "w3": 66
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 2,
            "turns_left": 8,
            "turns": 2
          }
        },
        {
          "kind": "present",
          "arg": "D1",
          "expect": {
            "conviction": 31,
            "defense": {
              "w1": 55,
              "w2": 60,
              "w3": 66
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 2,
            "turns_left": 7,
            "turns": 3
          }
        },
        {
          "kind": "present",
          "arg": "E3",
          "expect": {
            "conviction": 29,
            "defense": {
              "w1": 57,
              "w2": 60,
              "w3": 66
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 2,
            "turns_left": 6,
            "turns": 4
          }
        },
        {
          "kind": "challenge",
          "arg": "X5",
          "expect": {
            "conviction": 32,
            "defense": {
              "w1": 51,
              "w2": 60,
              "w3": 66
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 2,
            "turns_left": 5,
            "turns": 5
          }
        },
        {
          "kind": "focus",
          "arg": "w2",
          "expect": {
            "conviction": 32,
            "defense": {
              "w1": 51,
              "w2": 60,
              "w3": 66
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 2,
            "turns_left": 5,
            "turns": 5
          }
        },
        {
          "kind": "present",
          "arg": "E5",
          "expect": {
            "conviction": 40,
            "defense": {
              "w1": 51,
              "w2": 40,
              "w3": 66
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 2,
            "turns_left": 4,
            "turns": 6
          }
        },
        {
          "kind": "ask",
          "arg": "你有没有把任何代码或数据传到外部仓库？",
          "expect": {
            "conviction": 45,
            "defense": {
              "w1": 51,
              "w2": 34,
              "w3": 66
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 3,
            "turns_left": 3,
            "turns": 7
          }
        },
        {
          "kind": "focus",
          "arg": "w3",
          "expect": {
            "conviction": 45,
            "defense": {
              "w1": 51,
              "w2": 34,
              "w3": 66
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 3,
            "turns_left": 3,
            "turns": 7
          }
        },
        {
          "kind": "present",
          "arg": "E3",
          "expect": {
            "conviction": 58,
            "defense": {
              "w1": 51,
              "w2": 34,
              "w3": 42
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 4,
            "turns_left": 2,
            "turns": 8
          }
        },
        {
          "kind": "ask",
          "arg": "保密协议原件能当庭出示吗？",
          "expect": {
            "conviction": 63,
            "defense": {
              "w1": 51,
              "w2": 34,
              "w3": 37
            },
            "broken": {
              "w1": false,
              "w2": false,
              "w3": false
            },
            "conflicts": 5,
            "turns_left": 1,
            "turns": 9
          }
        }
      ]
    }
  ]
};
