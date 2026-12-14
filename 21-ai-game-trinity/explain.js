/**
 * 《三消叠叠乐 · Tile Trinity》决策可解释性回放工具
 * 用法：
 *   node explain.js                     # 自动挑选 sample_log.json 中最具代表性的 3 步
 *   node explain.js sample_log.json 12  # 回放第 12 步
 *   node explain.js my_log.json --all   # 回放全部关键步
 */
'use strict';

const fs = require('fs');
const path = require('path');

const ROOT = __dirname;
const config = JSON.parse(fs.readFileSync(path.join(ROOT, 'config.json'), 'utf8'));

function fmtNum(n) {
  return (n >= 0 ? '+' : '') + Number(n).toFixed(4);
}

function explainStep(entry) {
  const d = entry.decision;
  const o = entry.outcome;
  const w = config.botWeights;

  console.log(`\n--- 第 ${entry.step} 步 | 选牌 #${d.tileId}「${d.iconName}」(来源: ${d.origin}, 层数 z=${d.layerZ}) ---`);
  if (entry.boosterUsedBeforePick) {
    console.log(`  [救场道具] 本步之前触发了道具: ${entry.boosterUsedBeforePick}`);
  }
  console.log(`  槽位变化: [${entry.trayBefore.join(', ') || '空'}] -> [${entry.trayAfter.join(', ') || '空'}]`);
  console.log(`  决策结论: ${d.reason}`);
  console.log(`  效用分解 (4 因子加权总分 = ${d.totalUtility.toFixed(4)}):`);
  console.log(`    1. 凑三消   (match3)  : 原始=${d.scores.match3Score.toFixed(2)} × 权重(${w.match3}) = ${fmtNum(d.weighted.match3)}`);
  console.log(`    2. 凑对子   (pair)    : 原始=${d.scores.pairScore.toFixed(2)} × 权重(${w.pair}) = ${fmtNum(d.weighted.pair)}`);
  console.log(`    3. 压层解锁 (unlock)  : 原始=${d.scores.unlockScore.toFixed(2)} × 权重(${w.unlock}) = ${fmtNum(d.weighted.unlock)} (解锁下方 ${d.newlyUnblockedCount} 张)`);
  console.log(`    4. 槽位风险 (trayRisk): 原始=${d.scores.trayRisk.toFixed(2)} × 权重(${w.trayRisk}) = ${fmtNum(d.weighted.trayRisk)}`);

  if (d.runnerUp) {
    const diff = (d.totalUtility - d.runnerUp.totalUtility).toFixed(4);
    console.log(
      `  次优候选对比: #${d.runnerUp.tileId}「${d.runnerUp.iconName}」总分 ${d.runnerUp.totalUtility.toFixed(4)} (被本步反超 +${diff})`
    );
  }
  const effects = [];
  if (o.matchedType !== null) effects.push(`触发三消! 连击 x${entry.comboAfter}, 得分 ${entry.scoreAfter}`);
  if (o.revealedCount > 0) effects.push(`翻开 ${o.revealedCount} 张盲盒牌`);
  if (o.thawedTileId !== null) effects.push(`融化冰冻牌 #${o.thawedTileId}`);
  if (o.statusAfter === 'won') effects.push('关卡全部清空，胜利!');
  if (o.statusAfter === 'failed') effects.push('7 格槽位已满且未凑成三消 -> 死锁卡关!');
  if (effects.length > 0) {
    console.log(`  本步结果: ${effects.join(' | ')}`);
  }
}

function pickRepresentativeSteps(steps) {
  if (steps.length <= 3) return steps;
  const picks = [];
  const unlockStep = steps.find((s) => s.decision.newlyUnblockedCount > 0 && s.step >= 2) || steps[0];
  picks.push(unlockStep);

  const matchOrThaw =
    steps.find((s) => s.outcome.matchedType !== null && (s.outcome.thawedTileId !== null || s.comboAfter >= 2)) ||
    steps.find((s) => s.outcome.matchedType !== null);
  if (matchOrThaw && !picks.includes(matchOrThaw)) picks.push(matchOrThaw);

  const pressureOrEnd =
    steps.find((s) => s.outcome.statusAfter === 'failed') ||
    steps.slice().reverse().find((s) => s.trayBefore.length >= 4) ||
    steps[steps.length - 1];
  if (pressureOrEnd && !picks.includes(pressureOrEnd)) picks.push(pressureOrEnd);

  return picks.sort((a, b) => a.step - b.step);
}

function main() {
  const args = process.argv.slice(2);
  let logArg = 'sample_log.json';
  let stepArg = null;

  if (args.length >= 1) {
    if (/^\d+$/.test(args[0]) || args[0] === '--all') {
      stepArg = args[0];
    } else {
      logArg = args[0];
      if (args.length >= 2) stepArg = args[1];
    }
  }

  const logPath = path.isAbsolute(logArg) ? logArg : path.join(ROOT, logArg);
  if (!fs.existsSync(logPath)) {
    console.error(`找不到日志文件: ${logPath}`);
    process.exit(1);
  }

  const log = JSON.parse(fs.readFileSync(logPath, 'utf8'));
  const m = log.meta;
  console.log('=== 《三消叠叠乐 · Tile Trinity》AI 决策回放 ===');
  console.log(
    `关卡: ${m.stageName} (${m.stageId}) | 种子: ${m.seed} | 结果: ${m.status === 'won' ? '通关' : '卡关'} | 步数: ${m.moves} | 最高连击: x${m.maxCombo} | 峰值占槽: ${m.peakTray}/7`
  );

  const steps = log.steps || [];
  if (steps.length === 0) {
    console.log('日志中没有回合记录。');
    return;
  }

  if (stepArg === '--all') {
    steps.forEach(explainStep);
  } else if (stepArg !== null) {
    const target = Number(stepArg);
    const found = steps.find((s) => s.step === target);
    if (!found) {
      console.error(`日志中不存在第 ${target} 步（范围 1~${steps.length}）`);
      process.exit(1);
    }
    explainStep(found);
  } else {
    pickRepresentativeSteps(steps).forEach(explainStep);
  }

  if (m.status === 'failed') {
    console.log('\n[卡关死锁诊断] 槽位达到 7/7 上限，此时建议使用「移出 3 格」或「激励视频复活」腾出空间。');
  }
}

main();
