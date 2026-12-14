/**
 * 《海桥狂潮 · Bridge Rush 3D》离线评测脚本 (Node 无依赖)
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

// 1. 200 关波次生成与 4 条规则校验
function evaluateWaveGeneration() {
  const plan = [
    { stageId: 's1', count: 67 },
    { stageId: 's2', count: 67 },
    { stageId: 's3', count: 66 },
  ];
  let total = 0;
  let firstPassPassed = 0;
  let afterRepairPassed = 0;
  let totalRepairs = 0;
  let maxRepairSteps = 0;
  const failureReasonsBreakdown = {
    openingFairness: 0,
    laneBalance: 0,
    growthCurve: 0,
    bossReachable: 0,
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
      const res = engine.generateAndRepairTimeline(rng, stageCfg, 12);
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
    totalStages: total,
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

function runStageBatch(stageId, games, baseSeed, allowReviveBoost) {
  let wins = 0;
  let fails = 0;
  let totalSquad = 0;
  let totalKills = 0;
  let totalFlipped = 0;
  let totalCrates = 0;

  for (let i = 0; i < games; i++) {
    const m = engine.runAutoMatch(config, stageId, baseSeed + i, {
      allowReviveBoost,
      recordLog: false,
    });
    if (m.meta.status === 'won') wins++;
    else fails++;
    totalSquad += m.meta.finalSquad;
    totalKills += m.meta.kills;
    totalFlipped += m.meta.gatesFlipped;
    totalCrates += m.meta.cratesBroken;
  }

  return {
    games,
    wins,
    fails,
    passRatePct: pct(wins, games),
    avgFinalSquad: round2(totalSquad / games),
    avgKills: round2(totalKills / games),
    avgGatesFlipped: round2(totalFlipped / games),
    avgCratesBroken: round2(totalCrates / games),
  };
}

// 2. 难度漏斗校准 (500局 × 3关) + 困难关 RV 空投提效对照实验
function evaluateFunnelAndRvLift() {
  const gamesPerTier = 500;
  const seedOffsets = { s1: 10000, s2: 20000, s3: 30000 };
  const funnel = {};

  for (const s of config.stages) {
    const stats = runStageBatch(s.id, gamesPerTier, seedOffsets[s.id], false);
    const [lo, hi] = config.calibrationTargetsPct[s.tier];
    funnel[s.id] = {
      stageId: s.id,
      stageName: s.name,
      tier: s.tier,
      targetBandPct: [lo, hi],
      withinTargetBand: stats.passRatePct >= lo && stats.passRatePct <= hi,
      ...stats,
    };
  }

  const s3WithRv = runStageBatch('s3', gamesPerTier, seedOffsets.s3, true);
  const s3NoRv = funnel.s3;
  const rvBoostLift = {
    stageId: 's3',
    games: gamesPerTier,
    noRvPassRatePct: s3NoRv.passRatePct,
    withRvPassRatePct: s3WithRv.passRatePct,
    passRateLiftPctPt: round2(s3WithRv.passRatePct - s3NoRv.passRatePct),
    avgKillsWithRv: s3WithRv.avgKills,
    avgFinalSquadWithRv: s3WithRv.avgFinalSquad,
  };

  return { funnel, rvBoostLift };
}

// 3. 1000 局性能基准
function evaluatePerformance() {
  const totalGames = 1000;
  const stageIds = ['s1', 's2', 's3'];
  const allTickDurations = [];

  const tStart = performance.now();
  for (let i = 0; i < totalGames; i++) {
    const m = engine.runAutoMatch(config, stageIds[i % 3], 50000 + i, {
      allowReviveBoost: false,
      recordLog: false,
    });
    for (let j = 0; j < m.tickDurationsMs.length; j++) {
      allTickDurations.push(m.tickDurationsMs[j]);
    }
  }
  const tEnd = performance.now();
  const totalMs = round2(tEnd - tStart);

  allTickDurations.sort((a, b) => a - b);
  const sumMs = allTickDurations.reduce((acc, x) => acc + x, 0);
  const p95Idx = Math.min(allTickDurations.length - 1, Math.floor(allTickDurations.length * 0.95));
  const avgTickMs = allTickDurations.length > 0 ? sumMs / allTickDurations.length : 0;
  const p95TickMs = allTickDurations[p95Idx] || 0;
  const maxTickMs = allTickDurations.length > 0 ? allTickDurations[allTickDurations.length - 1] : 0;

  return {
    games: totalGames,
    totalTicks: allTickDurations.length,
    totalMs,
    gamesPerSec: round2((totalGames / totalMs) * 1000),
    avgTickMs: round4(avgTickMs),
    p95TickMs: round4(p95TickMs),
    maxTickMs: round4(maxTickMs),
    under4msAvg: avgTickMs < 4,
    under4msP95: p95TickMs < 4,
  };
}

function generateSampleLog() {
  let fallback = null;
  for (let seed = 20000; seed < 20060; seed++) {
    const m = engine.runAutoMatch(config, 's2', seed, {
      allowReviveBoost: false,
      recordLog: true,
    });
    if (!fallback) fallback = m;
    if (m.meta.status === 'won' && m.meta.gatesFlipped >= 1 && m.meta.cratesBroken >= 1) {
      return m;
    }
  }
  return fallback;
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
  const levelValidation = evaluateWaveGeneration();
  const { funnel, rvBoostLift } = evaluateFunnelAndRvLift();
  const performanceMetrics = evaluatePerformance();
  const sampleLog = generateSampleLog();
  const webParity = checkWebParity();

  const metrics = {
    generatedAt: new Date().toISOString(),
    project: 'ai-bridge-rush',
    levelValidation,
    funnelCalibration: funnel,
    rvBoostLift,
    performance: performanceMetrics,
    sampleLogMeta: {
      file: 'sample_log.json',
      seed: sampleLog.meta.seed,
      stageId: sampleLog.meta.stageId,
      status: sampleLog.meta.status,
      durationSec: sampleLog.meta.durationSec,
      kills: sampleLog.meta.kills,
      finalSquad: sampleLog.meta.finalSquad,
    },
    webParity,
  };

  fs.writeFileSync(path.join(ROOT, 'metrics.json'), JSON.stringify(metrics, null, 2), 'utf8');
  fs.writeFileSync(path.join(ROOT, 'sample_log.json'), JSON.stringify(sampleLog, null, 2), 'utf8');

  console.log('=== 《海桥狂潮 · Bridge Rush 3D》离线评测真实输出 ===');
  console.log(
    `[1] 关卡波次生成与校验 (${levelValidation.totalStages}关): 初次通过率 ${levelValidation.firstPassRatePct}% (${levelValidation.firstPassPassed}/${levelValidation.totalStages}) -> 修复后通过率 ${levelValidation.afterRepairRatePct}% (${levelValidation.afterRepairPassed}/${levelValidation.totalStages}), 平均修复 ${levelValidation.avgRepairSteps} 步`
  );
  console.log('    初次未通过原因分布:', JSON.stringify(levelValidation.failureReasonsBreakdown));

  console.log('[2] 难度漏斗校准 (每档 500 局 Bot 自动走位):');
  for (const sid of ['s1', 's2', 's3']) {
    const r = funnel[sid];
    const mark = r.withinTargetBand ? 'OK' : 'OUT_OF_BAND';
    console.log(
      `    - ${r.stageId} (${r.tier} / ${r.stageName}): 通关率 ${r.passRatePct}% [目标 ${r.targetBandPct[0]}~${r.targetBandPct[1]}%] [${mark}] | 局均击杀 ${r.avgKills} | 射翻门 ${r.avgGatesFlipped} | 破箱 ${r.avgCratesBroken} | 终局兵力 ${r.avgFinalSquad}`
    );
  }
  console.log(
    `    * 困难关 (${rvBoostLift.stageId}) RV空投提效实测: 无空投 ${rvBoostLift.noRvPassRatePct}% -> 开局空投加特林+8兵力 ${rvBoostLift.withRvPassRatePct}% (提升 +${rvBoostLift.passRateLiftPctPt} pp)`
  );

  console.log(
    `[3] 性能测试 (${performanceMetrics.games}局 / ${performanceMetrics.totalTicks}帧物理): 总耗时 ${performanceMetrics.totalMs} ms (${performanceMetrics.gamesPerSec} 局/秒), 单帧均值 ${performanceMetrics.avgTickMs} ms, P95 ${performanceMetrics.p95TickMs} ms, 最大 ${performanceMetrics.maxTickMs} ms`
  );

  console.log(
    `[4] 样例回放日志: sample_log.json (stage=${sampleLog.meta.stageId}, seed=${sampleLog.meta.seed}, status=${sampleLog.meta.status}, kills=${sampleLog.meta.kills}, squad=${sampleLog.meta.finalSquad})`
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
