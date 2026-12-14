/**
 * 《海桥狂潮 · Bridge Rush 3D》核心模拟与 AI 走位决策引擎
 * 纯 JS 无依赖，固定步长 dt=0.05s，供 evaluate.js / explain.js 使用。
 */
'use strict';

const LANES = [-0.72, -0.36, 0, 0.36, 0.72];

function createRng(seed) {
  let a = (seed >>> 0) || 1;
  return function rng() {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function clamp(v, lo, hi) {
  return v < lo ? lo : v > hi ? hi : v;
}

function round4(v) {
  return Math.round(v * 10000) / 10000;
}

// =====================================================================
// 两阶段关卡波次生成 + 4 条规则校验与自动修复
// =====================================================================

function generateRawTimeline(rng, stageCfg) {
  const gates = [];
  const crates = [];
  const barrels = [];
  const hordes = [];

  // 故意保留 ~35% 未做前置防护的原始波次，让规则校验器真正检出不平衡波次
  const rawDefectMode = rng() < 0.35;
  let nextId = 1;

  for (let w = 0; w < stageCfg.waveCount; w++) {
    const tSpawn = 1.0 + w * 3.4;

    // 1) 左右双道数值门（含可射翻的负数红门 / 乘法蓝门）
    if (w % 2 === 0) {
      const leftIsGood = rng() < stageCfg.gateGenerosity;
      const rightIsGood = rng() < stageCfg.gateGenerosity * 0.75;
      const makeGate = (laneX, good) => {
        if (rawDefectMode && rng() < 0.5) {
          return {
            id: nextId++,
            spawnTime: tSpawn,
            laneX,
            halfWidth: 0.44,
            op: 'add',
            value: -6 - Math.floor(rng() * 6),
            shotStep: 28,
            shotAccum: 0,
            speed: 11.5,
          };
        }
        const isMul = good && w >= 2 && rng() < 0.32;
        return {
          id: nextId++,
          spawnTime: tSpawn,
          laneX,
          halfWidth: 0.44,
          op: isMul ? 'mul' : 'add',
          value: isMul ? 2 : good ? 2 + Math.floor(rng() * 5) : -(2 + Math.floor(rng() * 5)),
          shotStep: 14,
          shotAccum: 0,
          speed: 11.5,
        };
      };
      gates.push(makeGate(-0.5, leftIsGood));
      gates.push(makeGate(0.5, rightIsGood));
    }

    // 2) 武器箱 / 黄金加特林炮台箱
    if (w % 2 === 1) {
      const laneX = rng() < 0.5 ? -0.5 : 0.5;
      const rewardType = w >= 3 && rng() < 0.55 ? 'gatling' : rng() < 0.65 ? 'weapon' : 'squad';
      crates.push({
        id: nextId++,
        spawnTime: tSpawn + 0.5,
        laneX,
        halfWidth: 0.34,
        hp: Math.round(stageCfg.crateHpBase * (1 + w * 0.14)),
        maxHp: Math.round(stageCfg.crateHpBase * (1 + w * 0.14)),
        rewardType,
        rewardVal: rewardType === 'squad' ? 6 : 1,
        speed: 11.0,
      });
    }

    // 3) 红色尸潮波次（前少后多）+ 偶数波前的爆破油桶
    const baseCount = Math.round((7 + w * 4.5) * stageCfg.hordeCountScale);
    const laneX = rawDefectMode && w === 0 ? 0 : (rng() < 0.5 ? -0.45 : 0.45) * (rng() < 0.3 ? 0 : 1);
    hordes.push({
      id: nextId++,
      spawnTime: tSpawn + 1.2,
      laneX,
      halfWidth: 0.45,
      count: rawDefectMode && w === 0 ? Math.round(baseCount * 2.4) : baseCount,
      hpEach: stageCfg.enemyHp * (1 + w * 0.08),
      speed: stageCfg.enemySpeed,
      isBoss: false,
    });

    if (w % 2 === 1) {
      barrels.push({
        id: nextId++,
        spawnTime: tSpawn + 1.05,
        laneX,
        halfWidth: 0.24,
        hp: 32,
        maxHp: 32,
        blastRadiusZ: 14,
        blastDamage: 160,
        speed: stageCfg.enemySpeed,
      });
    }
  }

  // 4) 关底巨型 Boss
  const bossTime = 1.0 + stageCfg.waveCount * 3.4 + 0.8;
  hordes.push({
    id: nextId++,
    spawnTime: bossTime,
    laneX: 0,
    halfWidth: 0.65,
    count: 1,
    hpEach: rawDefectMode && rng() < 0.25 ? stageCfg.bossHp * 4.5 : stageCfg.bossHp,
    speed: stageCfg.bossSpeed,
    isBoss: true,
  });

  return { gates, crates, barrels, hordes, bossTime };
}

/**
 * 4 条关卡生成规则校验：
 * 1) openingFairness: 首波尸潮不能超出开局火力可清范围（防止开局秒死）
 * 2) laneBalance: 每组双门不能同时为深度不可翻红门（<= -5）
 * 3) growthCurve: 全程至少有 2 次正增益门或武器/炮台箱
 * 4) bossReachable: Boss 总血量在合理可击杀阈值内
 */
function validateTimeline(tl, stageCfg) {
  const reasons = [];
  const firstHorde = tl.hordes.find((h) => !h.isBoss);
  const travelSec = 100 / stageCfg.enemySpeed;
  const openingBudget = stageCfg.initialSquad * 5.2 * travelSec;
  if (firstHorde && firstHorde.count * firstHorde.hpEach > openingBudget * 1.05) {
    reasons.push('openingFairness');
  }

  for (let i = 0; i < tl.gates.length; i += 2) {
    const g1 = tl.gates[i];
    const g2 = tl.gates[i + 1];
    if (g1 && g2 && g1.op === 'add' && g2.op === 'add' && g1.value <= -5 && g2.value <= -5) {
      reasons.push('laneBalance');
      break;
    }
  }

  const positiveGates = tl.gates.filter((g) => g.op === 'mul' || g.value > 0).length;
  if (positiveGates + tl.crates.length < 3) {
    reasons.push('growthCurve');
  }

  const boss = tl.hordes.find((h) => h.isBoss);
  if (!boss || boss.hpEach > stageCfg.bossHp * 1.6) {
    reasons.push('bossReachable');
  }

  return { ok: reasons.length === 0, reasons };
}

function cloneTimeline(tl) {
  return {
    bossTime: tl.bossTime,
    gates: tl.gates.map((g) => ({ ...g })),
    crates: tl.crates.map((c) => ({ ...c })),
    barrels: (tl.barrels || []).map((b) => ({ ...b })),
    hordes: tl.hordes.map((h) => ({ ...h })),
  };
}

function repairTimelineOneStep(tl, validation, stageCfg) {
  const reason = validation.reasons[0];
  if (reason === 'openingFairness') {
    const firstHorde = tl.hordes.find((h) => !h.isBoss);
    if (firstHorde) {
      const travelSec = 100 / stageCfg.enemySpeed;
      const safeBudget = stageCfg.initialSquad * 5.2 * travelSec * 0.72;
      firstHorde.count = Math.max(3, Math.floor(safeBudget / firstHorde.hpEach));
    }
    return;
  }
  if (reason === 'laneBalance') {
    for (let i = 0; i < tl.gates.length; i += 2) {
      const g1 = tl.gates[i];
      const g2 = tl.gates[i + 1];
      if (g1 && g2 && g1.op === 'add' && g2.op === 'add' && g1.value <= -5 && g2.value <= -5) {
        g1.value = 3;
        g1.shotStep = 14;
        return;
      }
    }
  }
  if (reason === 'growthCurve') {
    for (const g of tl.gates) {
      if (g.op === 'add' && g.value < 0) {
        g.value = 4;
        g.shotStep = 14;
        return;
      }
    }
  }
  if (reason === 'bossReachable') {
    const boss = tl.hordes.find((h) => h.isBoss);
    if (boss) boss.hpEach = stageCfg.bossHp;
  }
}

function generateAndRepairTimeline(rng, stageCfg, maxRepairs = 12) {
  const raw = generateRawTimeline(rng, stageCfg);
  const firstCheck = validateTimeline(raw, stageCfg);
  if (firstCheck.ok) {
    return {
      timeline: raw,
      firstPassOk: true,
      firstPassReasons: [],
      repairSteps: 0,
      finalOk: true,
    };
  }

  const fixed = cloneTimeline(raw);
  let steps = 0;
  let check = firstCheck;
  while (!check.ok && steps < maxRepairs) {
    repairTimelineOneStep(fixed, check, stageCfg);
    steps++;
    check = validateTimeline(fixed, stageCfg);
  }
  return {
    timeline: fixed,
    firstPassOk: false,
    firstPassReasons: firstCheck.reasons,
    repairSteps: steps,
    finalOk: check.ok,
  };
}

// =====================================================================
// 状态管理与 4 因子效用走位决策器
// =====================================================================

function getStageConfig(config, stageId) {
  return config.stages.find((s) => s.id === stageId) || config.stages[0];
}

function createInitialState(config, stageId, seed, allowReviveBoost = false) {
  const stageCfg = getStageConfig(config, stageId);
  const rng = createRng(seed);
  const gen = generateAndRepairTimeline(rng, stageCfg, 12);
  const tl = gen.timeline;

  return {
    seed,
    stageId: stageCfg.id,
    stageName: stageCfg.name,
    tier: stageCfg.tier,
    time: 0,
    tick: 0,
    px: 0,
    targetPx: 0,
    squad: stageCfg.initialSquad + (allowReviveBoost ? config.game.rvBoostSquad : 0),
    weaponTier: allowReviveBoost ? 1 : 0,
    turrets: allowReviveBoost ? config.game.rvBoostTurrets : 0,
    kills: 0,
    gatesFlipped: 0,
    cratesBroken: 0,
    barrelsBlown: 0,
    rvUsed: allowReviveBoost,
    bossSpawned: false,
    bossHp: stageCfg.bossHp,
    bossMaxHp: stageCfg.bossHp,
    status: 'playing', // 'playing' | 'won' | 'failed'
    pendingGates: tl.gates,
    pendingCrates: tl.crates,
    pendingBarrels: tl.barrels || [],
    pendingHordes: tl.hordes,
    activeGates: [],
    activeCrates: [],
    activeBarrels: [],
    activeHordes: [],
    lastDecision: null,
    levelValidation: {
      firstPassOk: gen.firstPassOk,
      firstPassReasons: gen.firstPassReasons,
      repairSteps: gen.repairSteps,
      finalOk: gen.finalOk,
    },
  };
}

/**
 * 4 因子效用评分 Bot 决策器：对 5 条可选泳道打分，决定横向走位目标
 * 1) gateValue   : 即将撞到的蓝门/射翻潜力的增益
 * 2) crateValue  : 武器箱/黄金加特林炮台箱的破箱收益
 * 3) threatClear : 对齐前方未清理红兵或 Boss 倾泻火力
 * 4) dodgeRisk   : 躲避无法及时射翻的负数红门或大股撞线红兵
 */
function decideBotSteering(state, config) {
  const w = config.botWeights;
  const evals = LANES.map((laneX) => {
    let gateValue = 0;
    let crateValue = 0;
    let threatClear = 0;
    let dodgeRisk = 0;

    // 1 & 4) 评估前方 75 单位内的数值门
    for (const g of state.activeGates) {
      if (g.z < 0 || g.z > 75) continue;
      if (Math.abs(laneX - g.laneX) <= g.halfWidth) {
        const proximity = clamp(1 - g.z / 75, 0.2, 1.0);
        if (g.op === 'mul') {
          gateValue = Math.max(gateValue, 1.0 * proximity);
        } else if (g.value > 0) {
          gateValue = Math.max(gateValue, clamp(g.value / 7, 0.25, 0.9) * proximity);
        } else {
          // 负数红门：若距离远且火力足可射翻，否则高风险躲避
          const timeLeft = g.z / g.speed;
          const shotsNeeded = (Math.abs(g.value) + 1) * g.shotStep;
          const currentDps =
            state.squad * config.weapons[state.weaponTier].dpsPerSoldier +
            state.turrets * config.game.turretDps;
          if (currentDps * timeLeft > shotsNeeded * 1.15) {
            gateValue = Math.max(gateValue, 0.45 * proximity);
          } else {
            dodgeRisk = Math.max(dodgeRisk, clamp(Math.abs(g.value) / 6, 0.4, 1.0) * proximity);
          }
        }
      }
    }

    // 2) 评估前方武器/炮台箱
    for (const c of state.activeCrates) {
      if (c.z < 0 || c.z > 80) continue;
      if (Math.abs(laneX - c.laneX) <= c.halfWidth + 0.1) {
        const proximity = clamp(1 - c.z / 80, 0.25, 1.0);
        const bonus = c.rewardType === 'gatling' ? 1.0 : c.rewardType === 'weapon' ? 0.85 : 0.65;
        crateValue = Math.max(crateValue, bonus * proximity);
      }
    }

    // 3) 评估前方敌军/Boss 倾泻火力价值（含油桶连锁爆破加成）
    for (const h of state.activeHordes) {
      if (h.z < 0 || h.z > 85 || h.totalHp <= 0) continue;
      if (Math.abs(laneX - h.laneX) <= h.halfWidth + 0.15) {
        const proximity = clamp(1 - h.z / 85, 0.2, 1.0);
        const weight = h.isBoss ? 1.0 : clamp((h.aliveCount * h.hpEach) / 180, 0.25, 0.95);
        threatClear = Math.max(threatClear, weight * proximity);
      }
    }
    for (const b of state.activeBarrels) {
      if (b.hp <= 0 || b.z < 0 || b.z > 82) continue;
      if (Math.abs(laneX - b.laneX) <= b.halfWidth + 0.14) {
        const hasNearbyHorde = state.activeHordes.some(
          (h) => h.totalHp > 0 && Math.abs(h.z - b.z) <= b.blastRadiusZ
        );
        if (hasNearbyHorde) {
          threatClear = Math.max(threatClear, 0.92 * clamp(1 - b.z / 82, 0.3, 1.0));
        }
      }
    }

    // 接近惩罚微调：避免无意义频繁大幅横跳
    const travelCost = Math.abs(laneX - state.px) * 0.04;

    const weighted = {
      gateValue: round4(gateValue * w.gateValue),
      crateValue: round4(crateValue * w.crateValue),
      threatClear: round4(threatClear * w.threatClear),
      dodgeRisk: round4(dodgeRisk * w.dodgeRisk),
    };
    const total = round4(
      weighted.gateValue + weighted.crateValue + weighted.threatClear + weighted.dodgeRisk - travelCost
    );

    return {
      laneX,
      scores: {
        gateValue: round4(gateValue),
        crateValue: round4(crateValue),
        threatClear: round4(threatClear),
        dodgeRisk: round4(dodgeRisk),
      },
      weighted,
      total,
    };
  });

  evals.sort((a, b) => b.total - a.total || Math.abs(a.laneX) - Math.abs(b.laneX));
  const best = evals[0];
  const runner = evals[1] || null;

  let reason = '保持中路压制输出';
  if (best.weighted.dodgeRisk < -0.5) reason = '避开深负红门，切入安全通道';
  else if (best.weighted.gateValue >= best.weighted.crateValue && best.weighted.gateValue >= best.weighted.threatClear && best.scores.gateValue > 0) {
    reason = '抢吃增益数值门/射翻红门扩大兵力';
  } else if (best.weighted.crateValue >= best.weighted.threatClear && best.scores.crateValue > 0) {
    reason = '集火破拆前方武器/黄金加特林炮台箱';
  } else if (best.scores.threatClear > 0) {
    reason = '对齐前方红色尸潮/Boss 倾泻集火';
  }

  return {
    targetLaneX: best.laneX,
    scores: best.scores,
    weighted: best.weighted,
    totalUtility: best.total,
    reason,
    runnerUp: runner
      ? {
          laneX: runner.laneX,
          totalUtility: runner.total,
          scores: runner.scores,
        }
      : null,
  };
}

function stepSimulation(state, config, steerTargetX) {
  if (state.status !== 'playing') return;
  const gCfg = config.game;
  const dt = gCfg.dt;
  state.tick += 1;
  state.time = round4(state.tick * dt);

  // 1) 生成到点实体
  while (state.pendingGates.length && state.pendingGates[0].spawnTime <= state.time) {
    const g = state.pendingGates.shift();
    state.activeGates.push({ ...g, z: gCfg.bridgeLength });
  }
  while (state.pendingCrates.length && state.pendingCrates[0].spawnTime <= state.time) {
    const c = state.pendingCrates.shift();
    state.activeCrates.push({ ...c, z: gCfg.bridgeLength });
  }
  while (state.pendingBarrels.length && state.pendingBarrels[0].spawnTime <= state.time) {
    const b = state.pendingBarrels.shift();
    state.activeBarrels.push({ ...b, z: gCfg.bridgeLength });
  }
  while (state.pendingHordes.length && state.pendingHordes[0].spawnTime <= state.time) {
    const h = state.pendingHordes.shift();
    if (h.isBoss) state.bossSpawned = true;
    state.activeHordes.push({
      ...h,
      z: gCfg.bridgeLength,
      aliveCount: h.count,
      totalHp: h.count * h.hpEach,
    });
  }

  // 2) 玩家横向走位插值
  const maxMove = gCfg.moveSpeed * dt;
  const diff = clamp(steerTargetX, -0.78, 0.78) - state.px;
  if (Math.abs(diff) <= maxMove) state.px = clamp(steerTargetX, -0.78, 0.78);
  else state.px += Math.sign(diff) * maxMove;

  // 3) 玩家小队射击 + 黄金加特林炮台独立自动集火
  // 能量门会吸收射击计数，同时 60% 子弹穿透能量门继续打击后方敌军或武器箱
  const wInfo = config.weapons[state.weaponTier];
  const squadDmg = state.squad * wInfo.dpsPerSoldier * dt;
  const turretDmg = state.turrets * gCfg.turretDps * dt;

  const gatesInLane = state.activeGates
    .filter((g) => g.z > 0 && Math.abs(state.px - g.laneX) <= g.halfWidth)
    .sort((a, b) => a.z - b.z);
  let remainingDmg = squadDmg;
  if (gatesInLane.length > 0 && gatesInLane[0].op === 'add') {
    const g = gatesInLane[0];
    const beforeNeg = g.value < 0;
    g.shotAccum += squadDmg;
    while (g.shotAccum >= g.shotStep) {
      g.shotAccum -= g.shotStep;
      g.value += 1;
    }
    if (beforeNeg && g.value >= 0) state.gatesFlipped += 1;
    remainingDmg = squadDmg * 0.65;
  }

  const solidTargets = [];
  for (const b of state.activeBarrels) {
    if (b.hp > 0 && b.z > 0 && Math.abs(state.px - b.laneX) <= b.halfWidth + 0.14) {
      solidTargets.push({ kind: 'barrel', z: b.z, obj: b });
    }
  }
  for (const h of state.activeHordes) {
    if (h.totalHp > 0 && h.z > 0 && Math.abs(state.px - h.laneX) <= h.halfWidth + 0.16) {
      solidTargets.push({ kind: 'horde', z: h.z, obj: h });
    }
  }
  for (const c of state.activeCrates) {
    if (c.hp > 0 && c.z > 0 && Math.abs(state.px - c.laneX) <= c.halfWidth + 0.14) {
      solidTargets.push({ kind: 'crate', z: c.z, obj: c });
    }
  }
  solidTargets.sort((a, b) => a.z - b.z);

  if (solidTargets.length > 0) {
    const hit = solidTargets[0];
    if (hit.kind === 'barrel') {
      const b = hit.obj;
      b.hp -= remainingDmg;
      if (b.hp <= 0) {
        state.barrelsBlown += 1;
        for (const h of state.activeHordes) {
          if (h.totalHp > 0 && Math.abs(h.z - b.z) <= b.blastRadiusZ) {
            h.totalHp = Math.max(0, h.totalHp - b.blastDamage);
            const newAlive = h.isBoss ? (h.totalHp > 0 ? 1 : 0) : Math.ceil(h.totalHp / h.hpEach);
            if (newAlive < h.aliveCount) {
              state.kills += h.aliveCount - newAlive;
              h.aliveCount = newAlive;
            }
            if (h.isBoss) state.bossHp = h.totalHp;
          }
        }
      }
    } else if (hit.kind === 'horde') {
      const h = hit.obj;
      h.totalHp = Math.max(0, h.totalHp - remainingDmg);
      const newAlive = h.isBoss ? (h.totalHp > 0 ? 1 : 0) : Math.ceil(h.totalHp / h.hpEach);
      if (newAlive < h.aliveCount) {
        state.kills += h.aliveCount - newAlive;
        h.aliveCount = newAlive;
      }
      if (h.isBoss) state.bossHp = h.totalHp;
    } else if (hit.kind === 'crate') {
      hit.obj.hp -= remainingDmg;
      if (hit.obj.hp <= 0) {
        state.cratesBroken += 1;
        if (hit.obj.rewardType === 'weapon') state.weaponTier = Math.min(3, state.weaponTier + 1);
        else if (hit.obj.rewardType === 'gatling') {
          state.turrets = Math.min(gCfg.maxTurrets, state.turrets + 1);
          state.weaponTier = Math.min(3, Math.max(state.weaponTier, 2));
        } else {
          state.squad = Math.min(gCfg.maxSquad, state.squad + hit.obj.rewardVal);
        }
      }
    }
  }

  // 炮台自动锁最近敌军或箱子
  if (turretDmg > 0) {
    const liveHorde = state.activeHordes
      .filter((h) => h.totalHp > 0)
      .sort((a, b) => a.z - b.z)[0];
    if (liveHorde) {
      liveHorde.totalHp = Math.max(0, liveHorde.totalHp - turretDmg);
      const newAlive = liveHorde.isBoss
        ? liveHorde.totalHp > 0 ? 1 : 0
        : Math.ceil(liveHorde.totalHp / liveHorde.hpEach);
      if (newAlive < liveHorde.aliveCount) {
        state.kills += liveHorde.aliveCount - newAlive;
        liveHorde.aliveCount = newAlive;
      }
      if (liveHorde.isBoss) state.bossHp = liveHorde.totalHp;
    }
  }

  // 4) 实体推进与过线结算
  for (const g of state.activeGates) g.z -= g.speed * dt;
  for (const c of state.activeCrates) c.z -= c.speed * dt;
  for (const b of state.activeBarrels) b.z -= b.speed * dt;
  for (const h of state.activeHordes) h.z -= h.speed * dt;

  state.activeGates = state.activeGates.filter((g) => {
    if (g.z <= 0) {
      if (Math.abs(state.px - g.laneX) <= g.halfWidth + 0.12) {
        if (g.op === 'mul') state.squad = clamp(state.squad * g.value, 0, gCfg.maxSquad);
        else state.squad = clamp(state.squad + g.value, 0, gCfg.maxSquad);
      }
      return false;
    }
    return true;
  });

  state.activeCrates = state.activeCrates.filter((c) => c.hp > 0 && c.z > 0);
  state.activeBarrels = state.activeBarrels.filter((b) => b.hp > 0 && b.z > 0);

  state.activeHordes = state.activeHordes.filter((h) => {
    if (h.totalHp <= 0) {
      if (h.isBoss) state.status = 'won';
      return false;
    }
    if (h.z <= 0) {
      if (h.isBoss) {
        state.squad = 0;
        state.status = 'failed';
      } else {
        state.squad -= h.aliveCount;
        if (state.squad <= 0) {
          state.squad = 0;
          state.status = 'failed';
        }
      }
      return false;
    }
    return true;
  });

  if (state.squad <= 0) state.status = 'failed';
  else if (state.bossSpawned && state.bossHp <= 0) state.status = 'won';
}

function runAutoMatch(config, stageId, seed, options = {}) {
  const { allowReviveBoost = false, recordLog = false } = options;
  const state = createInitialState(config, stageId, seed, allowReviveBoost);
  const logs = recordLog ? [] : null;
  const tickDurationsMs = [];

  while (state.status === 'playing' && state.tick < 1200) {
    const t0 = performance.now();
    if (state.tick % 5 === 0) {
      const dec = decideBotSteering(state, config);
      state.targetPx = dec.targetLaneX;
      state.lastDecision = dec;
      if (recordLog) {
        logs.push({
          time: state.time,
          tick: state.tick,
          px: round4(state.px),
          squad: state.squad,
          weaponTier: state.weaponTier,
          turrets: state.turrets,
          decision: dec,
        });
      }
    }
    stepSimulation(state, config, state.targetPx);
    const t1 = performance.now();
    tickDurationsMs.push(t1 - t0);
  }

  return {
    meta: {
      seed,
      stageId: state.stageId,
      stageName: state.stageName,
      tier: state.tier,
      status: state.status,
      durationSec: state.time,
      finalSquad: state.squad,
      weaponTier: state.weaponTier,
      turrets: state.turrets,
      kills: state.kills,
      gatesFlipped: state.gatesFlipped,
      cratesBroken: state.cratesBroken,
      rvUsed: state.rvUsed,
      levelValidation: state.levelValidation,
    },
    tickDurationsMs,
    decisions: logs,
  };
}

module.exports = {
  LANES,
  createRng,
  generateRawTimeline,
  validateTimeline,
  generateAndRepairTimeline,
  createInitialState,
  decideBotSteering,
  stepSimulation,
  runAutoMatch,
};
