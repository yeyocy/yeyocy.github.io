/**
 * 《海桥狂潮 · Bridge Rush 3D》AI 走位决策回放脚本 (Node 无依赖)
 * 用法：
 *   node explain.js                     # 自动挑选 sample_log.json 中 3 个代表性战术变道时刻
 *   node explain.js sample_log.json 12  # 回放第 12 条决策
 *   node explain.js my_log.json --all   # 回放全部决策
 */
'use strict';

const fs = require('fs');
const path = require('path');

const ROOT = __dirname;
const config = JSON.parse(fs.readFileSync(path.join(ROOT, 'config.json'), 'utf8'));

function fmt(n) {
  return (n >= 0 ? '+' : '') + Number(n).toFixed(4);
}

function laneLabel(x) {
  if (x <= -0.55) return `左翼 (${x})`;
  if (x <= -0.15) return `左中 (${x})`;
  if (x < 0.15) return `中路 (${x})`;
  if (x < 0.55) return `右中 (${x})`;
  return `右翼 (${x})`;
}

function explainDecision(entry, idx) {
  const d = entry.decision;
  const w = config.botWeights;
  const wName = (config.weapons[entry.weaponTier] || {}).name || `Tier ${entry.weaponTier}`;

  console.log(
    `\n--- 决策 #${idx + 1} | 时间 t=${entry.time.toFixed(2)}s | 当前位置 x=${entry.px} -> 目标 ${laneLabel(d.targetLaneX)} ---`
  );
  console.log(
    `  战力状态: 兵力 ×${entry.squad} | 武器「${wName}」| 已部署黄金炮台 ${entry.turrets} 座`
  );
  console.log(`  战术意图: ${d.reason}`);
  console.log(`  四项效用评分 (加权总分 = ${d.totalUtility.toFixed(4)}):`);
  console.log(`    1. 数值门收益 (gateValue)  : 原始=${d.scores.gateValue.toFixed(2)} × 权重(${w.gateValue}) = ${fmt(d.weighted.gateValue)}`);
  console.log(`    2. 武器箱收益 (crateValue) : 原始=${d.scores.crateValue.toFixed(2)} × 权重(${w.crateValue}) = ${fmt(d.weighted.crateValue)}`);
  console.log(`    3. 清兵防漏   (threatClear): 原始=${d.scores.threatClear.toFixed(2)} × 权重(${w.threatClear}) = ${fmt(d.weighted.threatClear)}`);
  console.log(`    4. 避险惩罚   (dodgeRisk)  : 原始=${d.scores.dodgeRisk.toFixed(2)} × 权重(${w.dodgeRisk}) = ${fmt(d.weighted.dodgeRisk)}`);

  if (d.runnerUp) {
    const diff = (d.totalUtility - d.runnerUp.totalUtility).toFixed(4);
    console.log(
      `  次优泳道对比: ${laneLabel(d.runnerUp.laneX)} 总分 ${d.runnerUp.totalUtility.toFixed(4)} (被本步反超 +${diff})`
    );
  }
}

function pickRepresentative(decisions) {
  if (decisions.length <= 3) return decisions.map((d, i) => ({ d, i }));
  const picks = [];
  const addPick = (idx) => {
    if (idx >= 0 && !picks.some((p) => p.i === idx)) picks.push({ d: decisions[idx], i: idx });
  };
  addPick(decisions.findIndex((x) => x.decision.scores.gateValue > 0.3));
  addPick(decisions.findIndex((x) => x.decision.scores.crateValue > 0.3));
  addPick(
    decisions.findIndex(
      (x, idx) => idx > Math.floor(decisions.length * 0.6) && x.decision.scores.threatClear > 0.4
    )
  );
  if (picks.length < 3) addPick(Math.floor(decisions.length / 2));
  return picks.slice(0, 3).sort((a, b) => a.i - b.i);
}

function main() {
  const args = process.argv.slice(2);
  let logArg = 'sample_log.json';
  let idxArg = null;

  if (args.length >= 1) {
    if (/^\d+$/.test(args[0]) || args[0] === '--all') idxArg = args[0];
    else {
      logArg = args[0];
      if (args.length >= 2) idxArg = args[1];
    }
  }

  const logPath = path.isAbsolute(logArg) ? logArg : path.join(ROOT, logArg);
  if (!fs.existsSync(logPath)) {
    console.error(`找不到日志文件: ${logPath}`);
    process.exit(1);
  }

  const log = JSON.parse(fs.readFileSync(logPath, 'utf8'));
  const m = log.meta;
  console.log('=== 《海桥狂潮 · Bridge Rush 3D》AI 走位决策回放 ===');
  console.log(
    `关卡: ${m.stageName} (${m.stageId}) | 种子: ${m.seed} | 结果: ${m.status === 'won' ? '通关(击破Boss)' : '防线失守'} | 击杀: ${m.kills} | 射翻门: ${m.gatesFlipped} | 破箱: ${m.cratesBroken} | 终局兵力: ${m.finalSquad}`
  );

  const decs = log.decisions || [];
  if (decs.length === 0) {
    console.log('日志中没有决策记录。');
    return;
  }

  if (idxArg === '--all') {
    decs.forEach((d, i) => explainDecision(d, i));
  } else if (idxArg !== null) {
    const target = Number(idxArg) - 1;
    if (target < 0 || target >= decs.length) {
      console.error(`索引越界（范围 1~${decs.length}）`);
      process.exit(1);
    }
    explainDecision(decs[target], target);
  } else {
    pickRepresentative(decs).forEach(({ d, i }) => explainDecision(d, i));
  }
}

main();
