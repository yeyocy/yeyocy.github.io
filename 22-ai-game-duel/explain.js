/**
 * 《三体·试炼场》AI 决策回放与可解释性脚本 (Node 无依赖)
 * 用法：
 *   node explain.js                     # 自动挑选 sample_log.json 中体现不同 FSM 状态的代表回合
 *   node explain.js sample_log.json 6   # 回放第 6 回合
 *   node explain.js my_log.json --all   # 回放全部回合
 */
'use strict';

const fs = require('fs');
const path = require('path');

const ROOT = __dirname;

function fmt(n) {
  return (n >= 0 ? '+' : '') + Number(n).toFixed(4);
}

function explainUnit(dec) {
  const w = dec.weights;
  const dashText = dec.usedDash ? ' [使用冲刺]' : '';
  console.log(
    `  ▸ ${dec.unitName} (${dec.unitId}) | FSM 状态: [${dec.state}] | (${dec.from.x},${dec.from.y}) -> (${dec.to.x},${dec.to.y})${dashText}`
  );
  console.log(`    状态依据: ${dec.stateReason}`);
  if (dec.predictedPlayerTile) {
    console.log(`    伏击预测格: (${dec.predictedPlayerTile.x},${dec.predictedPlayerTile.y})`);
  } else {
    console.log(`    瞄准目标格: (${dec.targetTile.x},${dec.targetTile.y})`);
  }
  console.log(`    四项效用评分 (加权总分 = ${dec.totalUtility.toFixed(4)}):`);
  console.log(`      1. 距离分   (dist)   : 原始=${dec.scores.distScore.toFixed(2)} × 权重(${w.dist}) = ${fmt(dec.weighted.dist)}`);
  console.log(`      2. 占点收益 (capture): 原始=${dec.scores.captureValue.toFixed(2)} × 权重(${w.capture}) = ${fmt(dec.weighted.capture)}`);
  console.log(`      3. 夹击风险 (flank)  : 原始=${dec.scores.flankRisk.toFixed(2)} × 权重(${w.flank}) = ${fmt(dec.weighted.flank)}`);
  console.log(`      4. 冲刺冷却 (dash)   : 原始=${dec.scores.dashScore.toFixed(2)} × 权重(${w.dash}) = ${fmt(dec.weighted.dash)}`);
  if (dec.runnerUp) {
    const diff = (dec.totalUtility - dec.runnerUp.totalUtility).toFixed(4);
    console.log(
      `    次优候选: (${dec.runnerUp.to.x},${dec.runnerUp.to.y}) 总分 ${dec.runnerUp.totalUtility.toFixed(4)} (本步胜出 +${diff})`
    );
  }
}

function explainTurn(t) {
  const trialsStr = t.trialsAfter.map((x) => `#${x.id}(${x.x},${x.y})`).join(', ') || '无';
  console.log(
    `\n=== 第 ${t.turn} 回合 | 比分 玩家 ${t.scoreAfter.player} : ${t.scoreAfter.ai} AI | 试炼点: ${trialsStr} ===`
  );
  console.log(
    `  玩家移动: (${t.playerMove.from.x},${t.playerMove.from.y}) -> (${t.playerMove.to.x},${t.playerMove.to.y})${t.playerMove.usedDash ? ' [冲刺]' : ''}`
  );
  explainUnit(t.aiDecisions.chaser);
  explainUnit(t.aiDecisions.ambusher);
  if (t.events && t.events.length > 0) {
    console.log(`  回合事件: ${t.events.join(' | ')}`);
  }
}

function pickRepresentativeTurns(turns) {
  if (turns.length <= 3) return turns;
  const picked = [];
  const wanted = ['Retreat', 'Chase', 'Ambush', 'Scout'];
  for (const st of wanted) {
    const found = turns.find(
      (t) =>
        !picked.includes(t) &&
        (t.aiDecisions.chaser.state === st || t.aiDecisions.ambusher.state === st)
    );
    if (found) picked.push(found);
  }
  return picked.slice(0, 3).sort((a, b) => a.turn - b.turn);
}

function main() {
  const args = process.argv.slice(2);
  let logArg = 'sample_log.json';
  let turnArg = null;

  if (args.length >= 1) {
    if (/^\d+$/.test(args[0]) || args[0] === '--all') {
      turnArg = args[0];
    } else {
      logArg = args[0];
      if (args.length >= 2) turnArg = args[1];
    }
  }

  const logPath = path.isAbsolute(logArg) ? logArg : path.join(ROOT, logArg);
  if (!fs.existsSync(logPath)) {
    console.error(`找不到日志文件: ${logPath}`);
    process.exit(1);
  }

  const log = JSON.parse(fs.readFileSync(logPath, 'utf8'));
  const m = log.meta;
  console.log('=== 《三体·试炼场》AI 决策回放 ===');
  console.log(
    `难度: ${m.difficultyLabel} (${m.difficulty}) | 种子: ${m.seed} | 胜者: ${m.winner} | 总回合: ${m.turns} | 比分: ${m.finalScore.player}:${m.finalScore.ai}`
  );

  const turns = log.turns || [];
  if (turns.length === 0) {
    console.log('日志中没有回合记录。');
    return;
  }

  if (turnArg === '--all') {
    turns.forEach(explainTurn);
  } else if (turnArg !== null) {
    const target = Number(turnArg);
    const found = turns.find((t) => t.turn === target);
    if (!found) {
      console.error(`日志中不存在第 ${target} 回合（范围 1~${turns.length}）`);
      process.exit(1);
    }
    explainTurn(found);
  } else {
    pickRepresentativeTurns(turns).forEach(explainTurn);
  }
}

main();
