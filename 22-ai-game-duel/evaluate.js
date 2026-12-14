/**
 * 《三体·试炼场》离线评测脚本 (Node 无依赖)
 * 用法：node evaluate.js
 * 输出：metrics.json、sample_log.json 并在终端打印真实评测指标
 */
'use strict';

const fs = require('fs');
const path = require('path');
const { performance } = require('perf_hooks');
const engine = require('./engine');

const ROOT = __dirname;
const config = JSON.parse(fs.readFileSync(path.join(ROOT, 'config.json'), 'utf8'));

function round2(v) {
  return Math.round(v * 100) / 100;
}

function round4(v) {
  return Math.round(v * 10000) / 10000;
}

function pct(part, total) {
  return total === 0 ? 0 : round2((part / total) * 100);
}

function evaluateLevelGeneration() {
  const counts = { easy: 67, normal: 67, hard: 66 };
  let total = 0;
  let firstPassPassed = 0;
  let afterRepairPassed = 0;
  let totalRepairs = 0;
  let maxRepairSteps = 0;
  const failureReasonsBreakdown = {
    connectivity: 0,
    spawnTrialDist: 0,
    trialAccessibility: 0,
    trialSpacing: 0,
  };
  const perDifficulty = {};

  let seed = 1000;
  for (const diff of ['easy', 'normal', 'hard']) {
    const n = counts[diff];
    const levelCfg = config.difficulties[diff].level;
    let dFirst = 0;
    let dFinal = 0;
    let dRepairs = 0;

    for (let i = 0; i < n; i++) {
      const rng = engine.createRng(seed++);
      const res = engine.generateAndRepairLevel(rng, config.game, levelCfg, 25);
      total++;
      if (res.firstPassOk) {
        firstPassPassed++;
        dFirst++;
      } else {
        for (const r of res.firstPassReasons) {
          if (failureReasonsBreakdown[r] !== undefined) {
            failureReasonsBreakdown[r]++;
          }
        }
      }
      if (res.finalOk) {
        afterRepairPassed++;
        dFinal++;
      }
      totalRepairs += res.repairSteps;
      dRepairs += res.repairSteps;
      if (res.repairSteps > maxRepairSteps) maxRepairSteps = res.repairSteps;
    }

    perDifficulty[diff] = {
      count: n,
      firstPassRatePct: pct(dFirst, n),
      afterRepairRatePct: pct(dFinal, n),
      avgRepairSteps: round4(dRepairs / n),
    };
  }

  return {
    totalLevels: total,
    firstPassPassed,
    firstPassRatePct: pct(firstPassPassed, total),
    afterRepairPassed,
    afterRepairRatePct: pct(afterRepairPassed, total),
    avgRepairSteps: round4(totalRepairs / total),
    maxRepairSteps,
    failureReasonsBreakdown,
    perDifficulty,
  };
}

function evaluateDifficultyCalibration() {
  const gamesPerDiff = 500;
  const seedOffsets = { easy: 10000, normal: 20000, hard: 30000 };
  const targetBands = {
    easy: [70, 85],
    normal: [45, 60],
    hard: [20, 35],
  };

  const results = {};
  for (const diff of ['easy', 'normal', 'hard']) {
    let botWins = 0;
    let aiWins = 0;
    let draws = 0;
    let totalTurns = 0;
    let totalPlayerScore = 0;
    let totalAiScore = 0;
    const fsmCounts = { Scout: 0, Chase: 0, Ambush: 0, Retreat: 0 };

    const baseSeed = seedOffsets[diff];
    for (let i = 0; i < gamesPerDiff; i++) {
      const m = engine.runAutoMatch(config, diff, baseSeed + i, false);
      if (m.meta.winner === 'player') botWins++;
      else if (m.meta.winner === 'ai') aiWins++;
      else draws++;
      totalTurns += m.meta.turns;
      totalPlayerScore += m.meta.finalScore.player;
      totalAiScore += m.meta.finalScore.ai;
      for (const k of ['Scout', 'Chase', 'Ambush', 'Retreat']) {
        fsmCounts[k] += m.stateCounts[k];
      }
    }

    const totalStateDecisions =
      fsmCounts.Scout + fsmCounts.Chase + fsmCounts.Ambush + fsmCounts.Retreat;
    const botWinRatePct = pct(botWins, gamesPerDiff);
    const [lo, hi] = targetBands[diff];

    results[diff] = {
      label: config.difficulties[diff].label,
      games: gamesPerDiff,
      botWins,
      aiWins,
      draws,
      botWinRatePct,
      aiWinRatePct: pct(aiWins, gamesPerDiff),
      drawRatePct: pct(draws, gamesPerDiff),
      targetBandPct: [lo, hi],
      withinTargetBand: botWinRatePct >= lo && botWinRatePct <= hi,
      avgTurns: round2(totalTurns / gamesPerDiff),
      avgBotScore: round2(totalPlayerScore / gamesPerDiff),
      avgAiScore: round2(totalAiScore / gamesPerDiff),
      fsmStateCounts: fsmCounts,
      fsmStateSharePct: {
        Scout: pct(fsmCounts.Scout, totalStateDecisions),
        Chase: pct(fsmCounts.Chase, totalStateDecisions),
        Ambush: pct(fsmCounts.Ambush, totalStateDecisions),
        Retreat: pct(fsmCounts.Retreat, totalStateDecisions),
      },
    };
  }

  return results;
}

function evaluatePerformance() {
  const totalGames = 1000;
  const diffs = ['easy', 'normal', 'hard'];
  const allTurnDurations = [];

  const tStart = performance.now();
  for (let i = 0; i < totalGames; i++) {
    const diff = diffs[i % 3];
    const m = engine.runAutoMatch(config, diff, 50000 + i, false);
    for (let j = 0; j < m.turnDurationsMs.length; j++) {
      allTurnDurations.push(m.turnDurationsMs[j]);
    }
  }
  const tEnd = performance.now();
  const totalMs = round2(tEnd - tStart);

  allTurnDurations.sort((a, b) => a - b);
  const sumTurnMs = allTurnDurations.reduce((acc, x) => acc + x, 0);
  const p95Idx = Math.min(
    allTurnDurations.length - 1,
    Math.floor(allTurnDurations.length * 0.95)
  );
  const maxTurnMs = allTurnDurations.length > 0 ? allTurnDurations[allTurnDurations.length - 1] : 0;
  const avgTurnMs = allTurnDurations.length > 0 ? sumTurnMs / allTurnDurations.length : 0;

  return {
    games: totalGames,
    totalTurns: allTurnDurations.length,
    totalMs,
    gamesPerSec: round2((totalGames / totalMs) * 1000),
    avgTurnMs: round4(avgTurnMs),
    p95TurnMs: round4(allTurnDurations[p95Idx] || 0),
    maxTurnMs: round4(maxTurnMs),
    under4msAvg: avgTurnMs < 4,
    under4msP95: (allTurnDurations[p95Idx] || 0) < 4,
  };
}

function generateSampleLog() {
  let fallback = null;
  for (let seed = 20000; seed < 20150; seed++) {
    const match = engine.runAutoMatch(config, 'normal', seed, true);
    if (!fallback && match.meta.turns >= 10) fallback = match;
    const sc = match.stateCounts;
    if (
      match.meta.turns >= 12 &&
      sc.Scout > 0 &&
      sc.Chase > 0 &&
      sc.Ambush > 0 &&
      sc.Retreat > 0
    ) {
      return match;
    }
  }
  return fallback || engine.runAutoMatch(config, 'normal', 20000, true);
}

function checkWebParity() {
  const htmlPath = path.join(ROOT, 'web', 'index.html');
  if (!fs.existsSync(htmlPath)) {
    return { checked: false, reason: 'web/index.html 尚未生成' };
  }
  const content = fs.readFileSync(htmlPath, 'utf8');
  const lines = content.split(/\r?\n/).length;
  const externalUrls = content.match(/https?:\/\/[^\s"'<>]+/gi) || [];

  let configMatches = false;
  const cfgMatch = content.match(/const\s+CONFIG\s*=\s*(\{[\s\S]*?\n\s*\});/);
  if (cfgMatch) {
    try {
      const embedded = JSON.parse(cfgMatch[1]);
      configMatches = JSON.stringify(embedded) === JSON.stringify(config);
    } catch (_) {
      configMatches = false;
    }
  }

  return {
    checked: true,
    lineCount: lines,
    under1200Lines: lines < 1200,
    externalUrlCount: externalUrls.length,
    zeroExternalDeps: externalUrls.length === 0,
    configMatchesJson: configMatches,
  };
}

function main() {
  const levelValidation = evaluateLevelGeneration();
  const difficultyCalibration = evaluateDifficultyCalibration();
  const performanceMetrics = evaluatePerformance();
  const sampleLog = generateSampleLog();
  const webParity = checkWebParity();

  const metrics = {
    generatedAt: new Date().toISOString(),
    project: 'ai-game-duel',
    levelValidation,
    difficultyCalibration,
    performance: performanceMetrics,
    sampleLogMeta: {
      file: 'sample_log.json',
      seed: sampleLog.meta.seed,
      difficulty: sampleLog.meta.difficulty,
      winner: sampleLog.meta.winner,
      turns: sampleLog.meta.turns,
      finalScore: sampleLog.meta.finalScore,
      stateCounts: sampleLog.stateCounts,
    },
    webParity,
  };

  fs.writeFileSync(
    path.join(ROOT, 'metrics.json'),
    JSON.stringify(metrics, null, 2),
    'utf8'
  );
  fs.writeFileSync(
    path.join(ROOT, 'sample_log.json'),
    JSON.stringify(sampleLog, null, 2),
    'utf8'
  );

  console.log('=== 《三体·试炼场》离线评测真实输出 ===');
  console.log(
    `[1] 关卡生成与规则校验 (${levelValidation.totalLevels}关): 初次通过率 ${levelValidation.firstPassRatePct}% (${levelValidation.firstPassPassed}/${levelValidation.totalLevels}) -> 修复后通过率 ${levelValidation.afterRepairRatePct}% (${levelValidation.afterRepairPassed}/${levelValidation.totalLevels}), 平均修复 ${levelValidation.avgRepairSteps} 步`
  );
  console.log('    初次未通过原因分布:', JSON.stringify(levelValidation.failureReasonsBreakdown));

  console.log('[2] 难度校准 (每档 500 局 Bot 对战):');
  for (const d of ['easy', 'normal', 'hard']) {
    const r = difficultyCalibration[d];
    const mark = r.withinTargetBand ? 'OK' : 'OUT_OF_BAND';
    console.log(
      `    - ${d} (${r.label}): Bot胜率 ${r.botWinRatePct}% [目标 ${r.targetBandPct[0]}~${r.targetBandPct[1]}%] [${mark}] | AI胜率 ${r.aiWinRatePct}% | 平局 ${r.drawRatePct}% | 平均回合 ${r.avgTurns} | FSM分布 ${JSON.stringify(r.fsmStateSharePct)}`
    );
  }

  console.log(
    `[3] 性能测试 (${performanceMetrics.games}局 / ${performanceMetrics.totalTurns}回合): 总耗时 ${performanceMetrics.totalMs} ms (${performanceMetrics.gamesPerSec} 局/秒), 单回合均值 ${performanceMetrics.avgTurnMs} ms, P95 ${performanceMetrics.p95TurnMs} ms, 最大 ${performanceMetrics.maxTurnMs} ms`
  );

  console.log(
    `[4] 样例回放日志: sample_log.json (seed=${sampleLog.meta.seed}, turns=${sampleLog.meta.turns}, score=${sampleLog.meta.finalScore.player}:${sampleLog.meta.finalScore.ai}, states=${JSON.stringify(sampleLog.stateCounts)})`
  );

  if (webParity.checked) {
    console.log(
      `[5] Web 单文件校验: ${webParity.lineCount} 行 (<1200: ${webParity.under1200Lines}), 外链数=${webParity.externalUrlCount}, CONFIG同步=${webParity.configMatchesJson}`
    );
  } else {
    console.log(`[5] Web 单文件校验: ${webParity.reason}`);
  }
}

main();
