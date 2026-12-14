/**
 * 《三消叠叠乐 · Tile Trinity》离线评测脚本 (Node 无依赖)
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

// 1. 关卡生成与可解性校验（200 关）
function evaluateLevelGeneration() {
  const plan = [
    { stageId: 'lv1', count: 67 },
    { stageId: 'lv3', count: 67 },
    { stageId: 'lv5', count: 66 },
  ];
  let total = 0;
  let firstPassPassed = 0;
  let afterRepairPassed = 0;
  let totalRepairs = 0;
  let maxRepairSteps = 0;
  const failureReasonsBreakdown = {
    typeMultiples: 0,
    initialExposed: 0,
    iceAccessible: 0,
    solvableCheck: 0,
  };
  const perStage = {};

  let seed = 1000;
  for (const item of plan) {
    const stageCfg = config.stages.find((s) => s.id === item.stageId);
    let sFirst = 0;
    let sFinal = 0;
    let sRepairs = 0;

    for (let i = 0; i < item.count; i++) {
      const rng = engine.createRng(seed++);
      const res = engine.generateAndRepairLevel(rng, stageCfg, 20);
      total++;
      if (res.firstPassOk) {
        firstPassPassed++;
        sFirst++;
      } else {
        for (const r of res.firstPassReasons) {
          if (failureReasonsBreakdown[r] !== undefined) {
            failureReasonsBreakdown[r]++;
          }
        }
      }
      if (res.finalOk) {
        afterRepairPassed++;
        sFinal++;
      }
      totalRepairs += res.repairSteps;
      sRepairs += res.repairSteps;
      if (res.repairSteps > maxRepairSteps) maxRepairSteps = res.repairSteps;
    }

    perStage[item.stageId] = {
      name: stageCfg.name,
      count: item.count,
      firstPassRatePct: pct(sFirst, item.count),
      afterRepairRatePct: pct(sFinal, item.count),
      avgRepairSteps: round4(sRepairs / item.count),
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
    perStage,
  };
}

function runStageBatch(stageId, games, baseSeed, allowBoosters) {
  let wins = 0;
  let fails = 0;
  let totalMoves = 0;
  let totalMaxCombo = 0;
  let totalPeakTray = 0;
  let totalStashUsed = 0;
  let totalShuffleUsed = 0;

  for (let i = 0; i < games; i++) {
    const m = engine.runAutoMatch(config, stageId, baseSeed + i, {
      allowBoosters,
      recordLog: false,
    });
    if (m.meta.status === 'won') wins++;
    else fails++;
    totalMoves += m.meta.moves;
    totalMaxCombo += m.meta.maxCombo;
    totalPeakTray += m.meta.peakTray;
    totalStashUsed += m.meta.boostersUsed.stash;
    totalShuffleUsed += m.meta.boostersUsed.shuffle;
  }

  return {
    games,
    wins,
    fails,
    passRatePct: pct(wins, games),
    avgMoves: round2(totalMoves / games),
    avgMaxCombo: round2(totalMaxCombo / games),
    avgPeakTray: round2(totalPeakTray / games),
    boosterUsagePerGame: {
      stash: round4(totalStashUsed / games),
      shuffle: round4(totalShuffleUsed / games),
    },
  };
}

// 2. 难度漏斗校准 (每档 500 局无道具) + 困难关道具转化价值实测 (500 局有道具)
function evaluateFunnelAndBoosters() {
  const gamesPerTier = 500;
  const tiers = [
    { tier: 'easy', stageId: config.calibrationStages.easy, baseSeed: 10000 },
    { tier: 'normal', stageId: config.calibrationStages.normal, baseSeed: 20000 },
    { tier: 'hard', stageId: config.calibrationStages.hard, baseSeed: 30000 },
  ];

  const funnel = {};
  for (const t of tiers) {
    const stageCfg = config.stages.find((s) => s.id === t.stageId);
    const stats = runStageBatch(t.stageId, gamesPerTier, t.baseSeed, false);
    const [lo, hi] = config.calibrationTargetsPct[t.tier];
    funnel[t.tier] = {
      stageId: t.stageId,
      stageName: stageCfg.name,
      targetBandPct: [lo, hi],
      withinTargetBand: stats.passRatePct >= lo && stats.passRatePct <= hi,
      ...stats,
    };
  }

  // 困难关道具效果对照实验（同批 500 个种子，允许使用 1 次移出 + 1 次洗牌）
  const hardWithBoosters = runStageBatch(
    config.calibrationStages.hard,
    gamesPerTier,
    30000,
    true
  );
  const hardNoBoosters = funnel.hard;
  const boosterLift = {
    stageId: config.calibrationStages.hard,
    games: gamesPerTier,
    noBoosterPassRatePct: hardNoBoosters.passRatePct,
    withBoosterPassRatePct: hardWithBoosters.passRatePct,
    passRateLiftPctPt: round2(hardWithBoosters.passRatePct - hardNoBoosters.passRatePct),
    boosterUsagePerGame: hardWithBoosters.boosterUsagePerGame,
    avgMovesWithBooster: hardWithBoosters.avgMoves,
  };

  return { funnel, boosterLift };
}

// 3. 性能基准测试（1000 局 Bot 自动对战）
function evaluatePerformance() {
  const totalGames = 1000;
  const stageCycle = ['lv1', 'lv3', 'lv5'];
  const allStepDurations = [];

  const tStart = performance.now();
  for (let i = 0; i < totalGames; i++) {
    const sid = stageCycle[i % 3];
    const m = engine.runAutoMatch(config, sid, 50000 + i, {
      allowBoosters: false,
      recordLog: false,
    });
    for (let j = 0; j < m.stepDurationsMs.length; j++) {
      allStepDurations.push(m.stepDurationsMs[j]);
    }
  }
  const tEnd = performance.now();
  const totalMs = round2(tEnd - tStart);

  allStepDurations.sort((a, b) => a - b);
  const sumMs = allStepDurations.reduce((acc, x) => acc + x, 0);
  const p95Idx = Math.min(
    allStepDurations.length - 1,
    Math.floor(allStepDurations.length * 0.95)
  );
  const avgStepMs = allStepDurations.length > 0 ? sumMs / allStepDurations.length : 0;
  const p95StepMs = allStepDurations[p95Idx] || 0;
  const maxStepMs = allStepDurations.length > 0 ? allStepDurations[allStepDurations.length - 1] : 0;

  return {
    games: totalGames,
    totalSteps: allStepDurations.length,
    totalMs,
    gamesPerSec: round2((totalGames / totalMs) * 1000),
    avgStepMs: round4(avgStepMs),
    p95StepMs: round4(p95StepMs),
    maxStepMs: round4(maxStepMs),
    under4msAvg: avgStepMs < 4,
    under4msP95: p95StepMs < 4,
  };
}

// 4. 导出典型对局决策日志 sample_log.json
function generateSampleLog() {
  let fallback = null;
  for (let seed = 20000; seed < 20120; seed++) {
    const m = engine.runAutoMatch(config, config.calibrationStages.normal, seed, {
      allowBoosters: false,
      recordLog: true,
    });
    if (!fallback && m.meta.moves >= 20) fallback = m;
    if (
      m.meta.moves >= 24 &&
      m.meta.iceThawed > 0 &&
      m.meta.mysteryRevealed > 0 &&
      m.meta.maxCombo >= 2
    ) {
      return m;
    }
  }
  return (
    fallback ||
    engine.runAutoMatch(config, config.calibrationStages.normal, 20000, {
      allowBoosters: false,
      recordLog: true,
    })
  );
}

// 5. Web 单文件合规与配置一致性校验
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
  const { funnel, boosterLift } = evaluateFunnelAndBoosters();
  const performanceMetrics = evaluatePerformance();
  const sampleLog = generateSampleLog();
  const webParity = checkWebParity();

  const metrics = {
    generatedAt: new Date().toISOString(),
    project: 'ai-game-trinity (Tile Trinity)',
    levelValidation,
    funnelCalibration: funnel,
    boosterLift,
    performance: performanceMetrics,
    sampleLogMeta: {
      file: 'sample_log.json',
      seed: sampleLog.meta.seed,
      stageId: sampleLog.meta.stageId,
      status: sampleLog.meta.status,
      moves: sampleLog.meta.moves,
      score: sampleLog.meta.score,
      maxCombo: sampleLog.meta.maxCombo,
      iceThawed: sampleLog.meta.iceThawed,
      mysteryRevealed: sampleLog.meta.mysteryRevealed,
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

  console.log('=== 《三消叠叠乐 · Tile Trinity》离线评测真实输出 ===');
  console.log(
    `[1] 关卡生成与规则校验 (${levelValidation.totalLevels}关): 初次通过率 ${levelValidation.firstPassRatePct}% (${levelValidation.firstPassPassed}/${levelValidation.totalLevels}) -> 修复后通过率 ${levelValidation.afterRepairRatePct}% (${levelValidation.afterRepairPassed}/${levelValidation.totalLevels}), 平均修复 ${levelValidation.avgRepairSteps} 步`
  );
  console.log('    初次未通过原因分布:', JSON.stringify(levelValidation.failureReasonsBreakdown));

  console.log('[2] 关卡难度漏斗校准 (每档 500 局 Bot 无道具试跑):');
  for (const t of ['easy', 'normal', 'hard']) {
    const r = funnel[t];
    const mark = r.withinTargetBand ? 'OK' : 'OUT_OF_BAND';
    console.log(
      `    - ${r.stageId} (${t} / ${r.stageName}): 通关率 ${r.passRatePct}% [目标 ${r.targetBandPct[0]}~${r.targetBandPct[1]}%] [${mark}] | 平均步数 ${r.avgMoves} | 平均最高连击 ${r.avgMaxCombo} | 平均峰值占槽 ${r.avgPeakTray}/7`
    );
  }
  console.log(
    `    * 困难关 (${boosterLift.stageId}) 道具转化实测: 无道具 ${boosterLift.noBoosterPassRatePct}% -> 有道具(移出+洗牌) ${boosterLift.withBoosterPassRatePct}% (提升 +${boosterLift.passRateLiftPctPt} pp, 局均消耗 移出=${boosterLift.boosterUsagePerGame.stash} / 洗牌=${boosterLift.boosterUsagePerGame.shuffle})`
  );

  console.log(
    `[3] 性能测试 (${performanceMetrics.games}局 / ${performanceMetrics.totalSteps}步决策): 总耗时 ${performanceMetrics.totalMs} ms (${performanceMetrics.gamesPerSec} 局/秒), 单步均值 ${performanceMetrics.avgStepMs} ms, P95 ${performanceMetrics.p95StepMs} ms, 最大 ${performanceMetrics.maxStepMs} ms`
  );

  console.log(
    `[4] 样例回放日志: sample_log.json (stage=${sampleLog.meta.stageId}, seed=${sampleLog.meta.seed}, status=${sampleLog.meta.status}, moves=${sampleLog.meta.moves}, score=${sampleLog.meta.score})`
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
