/**
 * 《三体·试炼场》(ai-game-duel) 核心模拟与 AI 决策引擎
 * 纯 JS 无依赖，供 evaluate.js / explain.js 使用（与 web/index.html 内嵌引擎保持一致）。
 */
'use strict';

const DIRS = [
  { dx: 0, dy: -1 },
  { dx: 1, dy: 0 },
  { dx: 0, dy: 1 },
  { dx: -1, dy: 0 },
];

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

function manhattan(a, b) {
  return Math.abs(a.x - b.x) + Math.abs(a.y - b.y);
}

function samePos(a, b) {
  return a && b && a.x === b.x && a.y === b.y;
}

function clamp(v, lo, hi) {
  return v < lo ? lo : v > hi ? hi : v;
}

function round4(v) {
  return Math.round(v * 10000) / 10000;
}

function inBounds(size, x, y) {
  return x >= 0 && y >= 0 && x < size && y < size;
}

function walkableNeighbors(grid, size, x, y) {
  const out = [];
  for (let i = 0; i < 4; i++) {
    const nx = x + DIRS[i].dx;
    const ny = y + DIRS[i].dy;
    if (inBounds(size, nx, ny) && grid[ny * size + nx] === 0) {
      out.push({ x: nx, y: ny });
    }
  }
  return out;
}

function computeDistMap(grid, size, sx, sy, blockedPositions) {
  const total = size * size;
  const dist = new Int16Array(total);
  dist.fill(-1);
  if (!inBounds(size, sx, sy) || grid[sy * size + sx] !== 0) return dist;

  let blockedMask = null;
  if (blockedPositions && blockedPositions.length > 0) {
    blockedMask = new Uint8Array(total);
    for (let i = 0; i < blockedPositions.length; i++) {
      const p = blockedPositions[i];
      if (p && (p.x !== sx || p.y !== sy)) {
        blockedMask[p.y * size + p.x] = 1;
      }
    }
  }

  const queue = new Int16Array(total);
  let head = 0;
  let tail = 0;
  const startIdx = sy * size + sx;
  dist[startIdx] = 0;
  queue[tail++] = startIdx;

  while (head < tail) {
    const cur = queue[head++];
    const cx = cur % size;
    const cy = (cur / size) | 0;
    const nextD = dist[cur] + 1;
    for (let i = 0; i < 4; i++) {
      const nx = cx + DIRS[i].dx;
      const ny = cy + DIRS[i].dy;
      if (nx < 0 || ny < 0 || nx >= size || ny >= size) continue;
      const ni = ny * size + nx;
      if (grid[ni] !== 0 || dist[ni] !== -1) continue;
      if (blockedMask && blockedMask[ni]) continue;
      dist[ni] = nextD;
      queue[tail++] = ni;
    }
  }
  return dist;
}

function getReachableCandidates(grid, size, pos, normalRange, dashRange, dashCd, occupiedPositions) {
  const maxRange = dashCd === 0 ? dashRange : normalRange;
  const blocked = occupiedPositions || [];
  const distMap = computeDistMap(grid, size, pos.x, pos.y, blocked);
  const candidates = [];
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const d = distMap[y * size + x];
      if (d < 0 || d > maxRange) continue;
      let occ = false;
      for (let i = 0; i < blocked.length; i++) {
        if (blocked[i].x === x && blocked[i].y === y) {
          occ = true;
          break;
        }
      }
      if (occ) continue;
      candidates.push({
        x,
        y,
        steps: d,
        usedDash: d > normalRange,
      });
    }
  }
  return candidates;
}

function generateRawLevel(rng, gameCfg, levelCfg) {
  const size = gameCfg.gridSize;
  const total = size * size;
  const grid = new Uint8Array(total);
  const targetWalls = Math.floor(total * levelCfg.obstacleDensity);
  let placed = 0;

  let attempts = 0;
  while (placed < targetWalls && attempts < targetWalls * 4) {
    attempts++;
    const x = Math.floor(rng() * size);
    const y = Math.floor(rng() * size);
    const segLen = rng() < 0.55 ? 2 + Math.floor(rng() * 3) : 1;
    const dir = DIRS[Math.floor(rng() * 4)];
    for (let s = 0; s < segLen && placed < targetWalls; s++) {
      const wx = x + dir.dx * s;
      const wy = y + dir.dy * s;
      if (inBounds(size, wx, wy) && grid[wy * size + wx] === 0) {
        grid[wy * size + wx] = 1;
        placed++;
      }
    }
  }

  const pickFreeCell = (used) => {
    for (let tries = 0; tries < 200; tries++) {
      const x = Math.floor(rng() * size);
      const y = Math.floor(rng() * size);
      if (grid[y * size + x] !== 0) continue;
      if (used.some((p) => p.x === x && p.y === y)) continue;
      return { x, y };
    }
    for (let y = 0; y < size; y++) {
      for (let x = 0; x < size; x++) {
        if (grid[y * size + x] === 0 && !used.some((p) => p.x === x && p.y === y)) {
          return { x, y };
        }
      }
    }
    return { x: 0, y: 0 };
  };

  const used = [];
  const playerSpawn = pickFreeCell(used);
  used.push(playerSpawn);
  const chaserSpawn = pickFreeCell(used);
  used.push(chaserSpawn);
  const ambusherSpawn = pickFreeCell(used);
  used.push(ambusherSpawn);

  const trials = [];
  for (let i = 0; i < levelCfg.initialTrials; i++) {
    const t = pickFreeCell(used);
    used.push(t);
    trials.push(t);
  }

  return {
    size,
    grid,
    playerSpawn,
    chaserSpawn,
    ambusherSpawn,
    initialTrials: trials,
  };
}

function getConnectedComponents(grid, size) {
  const visited = new Uint8Array(size * size);
  const comps = [];
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const idx = y * size + x;
      if (grid[idx] !== 0 || visited[idx]) continue;
      const comp = [];
      const q = [idx];
      visited[idx] = 1;
      for (let h = 0; h < q.length; h++) {
        const cur = q[h];
        const cx = cur % size;
        const cy = (cur / size) | 0;
        comp.push({ x: cx, y: cy });
        for (let i = 0; i < 4; i++) {
          const nx = cx + DIRS[i].dx;
          const ny = cy + DIRS[i].dy;
          if (!inBounds(size, nx, ny)) continue;
          const ni = ny * size + nx;
          if (grid[ni] === 0 && !visited[ni]) {
            visited[ni] = 1;
            q.push(ni);
          }
        }
      }
      comps.push(comp);
    }
  }
  return comps;
}

function validateLevel(level, levelCfg) {
  const { size, grid, playerSpawn, chaserSpawn, ambusherSpawn, initialTrials } = level;
  const reasons = [];
  const minDistReq = Math.max(4, levelCfg.minSpawnTrialDist || 4);
  const minSpacing = levelCfg.minTrialSpacing || 5;

  const comps = getConnectedComponents(grid, size);
  if (comps.length !== 1) reasons.push('connectivity');

  const pDist = computeDistMap(grid, size, playerSpawn.x, playerSpawn.y);
  const cDist = computeDistMap(grid, size, chaserSpawn.x, chaserSpawn.y);
  const aDist = computeDistMap(grid, size, ambusherSpawn.x, ambusherSpawn.y);

  let distFail = false;
  let accessFail = false;
  for (let i = 0; i < initialTrials.length; i++) {
    const t = initialTrials[i];
    const idx = t.y * size + t.x;
    if (pDist[idx] < minDistReq || cDist[idx] < minDistReq || aDist[idx] < minDistReq) {
      distFail = true;
    }
    if (walkableNeighbors(grid, size, t.x, t.y).length < 2) {
      accessFail = true;
    }
  }
  if (distFail) reasons.push('spawnTrialDist');
  if (accessFail) reasons.push('trialAccessibility');

  let spacingFail = false;
  for (let i = 0; i < initialTrials.length; i++) {
    for (let j = i + 1; j < initialTrials.length; j++) {
      if (manhattan(initialTrials[i], initialTrials[j]) < minSpacing) {
        spacingFail = true;
      }
    }
  }
  if (spacingFail) reasons.push('trialSpacing');

  return { ok: reasons.length === 0, reasons };
}

function cloneLevel(level) {
  return {
    size: level.size,
    grid: new Uint8Array(level.grid),
    playerSpawn: { ...level.playerSpawn },
    chaserSpawn: { ...level.chaserSpawn },
    ambusherSpawn: { ...level.ambusherSpawn },
    initialTrials: level.initialTrials.map((t) => ({ ...t })),
  };
}

function repairOneStep(level, validation, rng, levelCfg) {
  const { size, grid } = level;
  const reason = validation.reasons[0];

  if (reason === 'connectivity') {
    const comps = getConnectedComponents(grid, size);
    if (comps.length > 1) {
      comps.sort((a, b) => b.length - a.length);
      const main = comps[0];
      const sub = comps[1];
      let bestA = main[0];
      let bestB = sub[0];
      let bestD = 999;
      for (let i = 0; i < main.length; i += Math.max(1, Math.floor(main.length / 25))) {
        for (let j = 0; j < sub.length; j++) {
          const d = manhattan(main[i], sub[j]);
          if (d < bestD) {
            bestD = d;
            bestA = main[i];
            bestB = sub[j];
          }
        }
      }
      let cx = bestB.x;
      let cy = bestB.y;
      while (cx !== bestA.x) {
        cx += cx < bestA.x ? 1 : -1;
        grid[cy * size + cx] = 0;
      }
      while (cy !== bestA.y) {
        cy += cy < bestA.y ? 1 : -1;
        grid[cy * size + cx] = 0;
      }
      return;
    }
  }

  if (reason === 'trialAccessibility') {
    for (let i = 0; i < level.initialTrials.length; i++) {
      const t = level.initialTrials[i];
      if (walkableNeighbors(grid, size, t.x, t.y).length < 2) {
        for (let k = 0; k < 4; k++) {
          const nx = t.x + DIRS[k].dx;
          const ny = t.y + DIRS[k].dy;
          if (inBounds(size, nx, ny) && grid[ny * size + nx] === 1) {
            grid[ny * size + nx] = 0;
            return;
          }
        }
      }
    }
  }

  if (reason === 'spawnTrialDist' || reason === 'trialSpacing') {
    const minDistReq = Math.max(4, levelCfg.minSpawnTrialDist || 4);
    const minSpacing = levelCfg.minTrialSpacing || 5;
    const pDist = computeDistMap(grid, size, level.playerSpawn.x, level.playerSpawn.y);
    const cDist = computeDistMap(grid, size, level.chaserSpawn.x, level.chaserSpawn.y);
    const aDist = computeDistMap(grid, size, level.ambusherSpawn.x, level.ambusherSpawn.y);

    if (
      manhattan(level.playerSpawn, level.chaserSpawn) < 6 ||
      manhattan(level.playerSpawn, level.ambusherSpawn) < 6
    ) {
      const candidates = [];
      for (let y = 1; y < size - 1; y++) {
        for (let x = 1; x < size - 1; x++) {
          if (grid[y * size + x] === 0 && manhattan({ x, y }, level.playerSpawn) >= 8) {
            candidates.push({ x, y });
          }
        }
      }
      if (candidates.length > 0) {
        if (manhattan(level.playerSpawn, level.chaserSpawn) < 6) {
          level.chaserSpawn = candidates[Math.floor(rng() * candidates.length)];
          return;
        }
        level.ambusherSpawn = candidates[Math.floor(rng() * candidates.length)];
        return;
      }
    }

    for (let i = 0; i < level.initialTrials.length; i++) {
      const t = level.initialTrials[i];
      const idx = t.y * size + t.x;
      const badDist = pDist[idx] < minDistReq || cDist[idx] < minDistReq || aDist[idx] < minDistReq;
      let badSpace = false;
      for (let j = 0; j < level.initialTrials.length; j++) {
        if (i !== j && manhattan(t, level.initialTrials[j]) < minSpacing) {
          badSpace = true;
        }
      }
      if (badDist || badSpace) {
        const validCells = [];
        for (let y = 1; y < size - 1; y++) {
          for (let x = 1; x < size - 1; x++) {
            const ci = y * size + x;
            if (grid[ci] !== 0) continue;
            if (walkableNeighbors(grid, size, x, y).length < 2) continue;
            if (pDist[ci] < minDistReq || cDist[ci] < minDistReq || aDist[ci] < minDistReq) continue;
            let okSpace = true;
            for (let j = 0; j < level.initialTrials.length; j++) {
              if (j !== i && manhattan({ x, y }, level.initialTrials[j]) < minSpacing) {
                okSpace = false;
                break;
              }
            }
            if (okSpace) validCells.push({ x, y });
          }
        }
        if (validCells.length > 0) {
          level.initialTrials[i] = validCells[Math.floor(rng() * validCells.length)];
          return;
        }
      }
    }
    const corners = [
      { x: 2, y: 2 },
      { x: size - 3, y: size - 3 },
      { x: size - 3, y: 2 },
    ];
    for (const c of corners) grid[c.y * size + c.x] = 0;
    level.playerSpawn = corners[0];
    level.chaserSpawn = corners[1];
    level.ambusherSpawn = corners[2];
  }
}

function generateAndRepairLevel(rng, gameCfg, levelCfg, maxRepairs = 25) {
  const raw = generateRawLevel(rng, gameCfg, levelCfg);
  const firstCheck = validateLevel(raw, levelCfg);
  if (firstCheck.ok) {
    return {
      level: raw,
      firstPassOk: true,
      firstPassReasons: [],
      repairSteps: 0,
      finalOk: true,
    };
  }

  const fixed = cloneLevel(raw);
  let steps = 0;
  let check = firstCheck;
  while (!check.ok && steps < maxRepairs) {
    repairOneStep(fixed, check, rng, levelCfg);
    steps++;
    check = validateLevel(fixed, levelCfg);
  }

  return {
    level: fixed,
    firstPassOk: false,
    firstPassReasons: firstCheck.reasons,
    repairSteps: steps,
    finalOk: check.ok,
  };
}

function createInitialState(config, difficulty, seed) {
  const diffCfg = config.difficulties[difficulty];
  const rng = createRng(seed);
  const gen = generateAndRepairLevel(rng, config.game, diffCfg.level);
  const lvl = gen.level;

  return {
    seed,
    difficulty,
    turn: 0,
    maxTurns: config.game.maxTurns,
    winScore: config.game.winScore,
    size: lvl.size,
    grid: lvl.grid,
    playerScore: 0,
    aiScore: 0,
    winner: null,
    tagGrace: 0,
    player: {
      x: lvl.playerSpawn.x,
      y: lvl.playerSpawn.y,
      lastMove: { dx: 0, dy: 0 },
      dashCd: 0,
      holdTrialId: null,
      holdTurns: 0,
    },
    ai: {
      chaser: {
        id: 'chaser',
        name: '追击型',
        x: lvl.chaserSpawn.x,
        y: lvl.chaserSpawn.y,
        dashCd: 0,
        holdTrialId: null,
        holdTurns: 0,
        state: 'Scout',
        lastDecision: null,
      },
      ambusher: {
        id: 'ambusher',
        name: '伏击型',
        x: lvl.ambusherSpawn.x,
        y: lvl.ambusherSpawn.y,
        dashCd: 0,
        holdTrialId: null,
        holdTurns: 0,
        state: 'Ambush',
        lastDecision: null,
      },
    },
    nextTrialId: lvl.initialTrials.length,
    trials: lvl.initialTrials.map((t, idx) => ({ id: idx + 1, x: t.x, y: t.y })),
    rngState: (seed * 1664525 + 1013904223) >>> 0,
    levelValidation: {
      firstPassOk: gen.firstPassOk,
      firstPassReasons: gen.firstPassReasons,
      repairSteps: gen.repairSteps,
      finalOk: gen.finalOk,
    },
  };
}

function nextStateRng(state) {
  let a = (state.rngState + 0x6d2b79f5) | 0;
  state.rngState = a >>> 0;
  let t = Math.imul(a ^ (a >>> 15), 1 | a);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
}

function findTrialAt(state, x, y) {
  for (let i = 0; i < state.trials.length; i++) {
    if (state.trials[i].x === x && state.trials[i].y === y) return state.trials[i];
  }
  return null;
}

function nearestTrial(trials, distMap, size) {
  let best = null;
  let bestD = 9999;
  for (let i = 0; i < trials.length; i++) {
    const t = trials[i];
    const d = distMap[t.y * size + t.x];
    if (d >= 0 && d < bestD) {
      bestD = d;
      best = t;
    }
  }
  return { trial: best, dist: bestD };
}

function predictPlayerNextTile(state) {
  const { size, grid, player, trials } = state;
  const pDist = computeDistMap(grid, size, player.x, player.y);
  const { trial } = nearestTrial(trials, pDist, size);

  if (trial) {
    const tDist = computeDistMap(grid, size, trial.x, trial.y);
    let cur = { x: player.x, y: player.y };
    for (let step = 0; step < 2; step++) {
      const neigh = walkableNeighbors(grid, size, cur.x, cur.y);
      let bestN = cur;
      let bestD = tDist[cur.y * size + cur.x];
      for (let i = 0; i < neigh.length; i++) {
        const d = tDist[neigh[i].y * size + neigh[i].x];
        if (d >= 0 && d < bestD) {
          bestD = d;
          bestN = neigh[i];
        }
      }
      cur = bestN;
    }
    return cur;
  }

  let px = player.x;
  let py = player.y;
  const dx = Math.sign(player.lastMove.dx);
  const dy = Math.sign(player.lastMove.dy);
  for (let s = 0; s < 2; s++) {
    const nx = px + dx;
    const ny = py + dy;
    if (inBounds(size, nx, ny) && grid[ny * size + nx] === 0) {
      px = nx;
      py = ny;
    }
  }
  return { x: px, y: py };
}

function chooseAiState(unit, state, diffCfg) {
  const th = diffCfg.aiThresholds;
  const { player, trials, aiScore, playerScore, turn } = state;
  const unitDist = computeDistMap(state.grid, state.size, unit.x, unit.y);
  const pDistVal = unitDist[player.y * state.size + player.x];
  const hasTrials = trials.length > 0;

  if (
    hasTrials &&
    (aiScore + th.retreatDeficit <= playerScore || (turn >= th.lateTurn && aiScore <= playerScore))
  ) {
    return {
      state: 'Retreat',
      reason: `分数落后/胶着(${aiScore}:${playerScore})，切入 Retreat 优先抢占试炼点`,
    };
  }

  if (unit.id === 'chaser') {
    if (player.holdTurns >= 1 || (pDistVal >= 0 && pDistVal <= th.chaseRange)) {
      return {
        state: 'Chase',
        reason:
          player.holdTurns >= 1
            ? `玩家正在占点(${player.holdTurns}/2)，贴身追击打断`
            : `玩家进入追击半径(${pDistVal}<=${th.chaseRange})，全力追击`,
      };
    }
    if (hasTrials && pDistVal <= th.chaserAmbushRange) {
      return {
        state: 'Ambush',
        reason: `玩家在中等距离(${pDistVal}格)，预判其前往试炼点路径进行包抄`,
      };
    }
    return {
      state: 'Scout',
      reason: hasTrials ? `距离玩家较远(${pDistVal}格)，先抢占附近试炼点` : `场内暂无试炼点，巡逻搜寻`,
    };
  }

  if (pDistVal >= 0 && pDistVal <= th.ambusherChaseDist && player.holdTurns >= 1) {
    return {
      state: 'Chase',
      reason: `距离占点中的玩家仅 ${pDistVal} 格，切入近身打断`,
    };
  }
  if (hasTrials || player.lastMove.dx !== 0 || player.lastMove.dy !== 0) {
    return {
      state: 'Ambush',
      reason: `预判玩家下一回合走位，前往伏击截击点蹲守`,
    };
  }
  return {
    state: 'Scout',
    reason: `暂无明确玩家动向，前往试炼点巡逻`,
  };
}

function countAdjacentWalls(grid, size, x, y) {
  let w = 0;
  for (let i = 0; i < 4; i++) {
    const nx = x + DIRS[i].dx;
    const ny = y + DIRS[i].dy;
    if (!inBounds(size, nx, ny) || grid[ny * size + nx] === 1) w++;
  }
  return w;
}

function scoreCandidate(cand, ctx, weights) {
  const {
    grid,
    size,
    targetDistMap,
    trials,
    holdTrialId,
    holdTurns,
    trialHoldTurns,
    dashCd,
    isBotPlayer,
    fsmState,
    predictedPlayerTile,
    chaserPos,
    ambusherPos,
    teammatePos,
    playerPos,
    curPos,
  } = ctx;

  const dTarget = targetDistMap ? targetDistMap[cand.y * size + cand.x] : -1;
  const distScore = dTarget >= 0 ? 1 - Math.min(dTarget, 12) / 12 : 0;

  let captureValue = 0;
  let onTrial = null;
  for (let i = 0; i < trials.length; i++) {
    if (trials[i].x === cand.x && trials[i].y === cand.y) {
      onTrial = trials[i];
      break;
    }
  }
  if (onTrial) {
    const nextHold = onTrial.id === holdTrialId && samePos(cand, curPos) ? holdTurns + 1 : 1;
    captureValue = nextHold >= trialHoldTurns ? 1.0 : 0.65;
  } else if ((isBotPlayer || fsmState === 'Scout' || fsmState === 'Retreat') && trials.length > 0 && targetDistMap) {
    const curD = targetDistMap[curPos.y * size + curPos.x];
    if (dTarget >= 0 && curD >= 0 && dTarget < curD) {
      captureValue = 0.25;
    }
  } else if (!isBotPlayer && fsmState === 'Chase' && playerPos) {
    const dP = manhattan(cand, playerPos);
    if (dP <= 1) captureValue = 0.85;
    else if (dP === 2) captureValue = 0.35;
  } else if (!isBotPlayer && fsmState === 'Ambush' && predictedPlayerTile) {
    const dA = manhattan(cand, predictedPlayerTile);
    if (dA === 0) captureValue = 0.7;
    else if (dA === 1) captureValue = 0.35;
  }

  let flankRisk = 0;
  const adjWalls = countAdjacentWalls(grid, size, cand.x, cand.y);
  if (isBotPlayer) {
    if (chaserPos && manhattan(cand, chaserPos) <= 1) flankRisk += 0.65;
    else if (chaserPos && manhattan(cand, chaserPos) === 2) flankRisk += 0.25;
    if (ambusherPos && manhattan(cand, ambusherPos) <= 1) flankRisk += 0.35;
    else if (ambusherPos && manhattan(cand, ambusherPos) === 2) flankRisk += 0.15;
    if (adjWalls >= 2) flankRisk += 0.15;
  } else {
    if (teammatePos && playerPos && manhattan(cand, teammatePos) <= 1 && manhattan(cand, playerPos) > 2) {
      flankRisk += 0.6;
    }
    if (adjWalls >= 3) flankRisk += 0.3;
  }
  flankRisk = clamp(flankRisk, 0, 1);

  let dashScore = 0;
  if (cand.usedDash) dashScore = -0.25;
  else if (dashCd === 0) dashScore = 0.05;

  const weighted = {
    dist: round4(distScore * weights.dist),
    capture: round4(captureValue * weights.capture),
    flank: round4(flankRisk * weights.flank),
    dash: round4(dashScore * weights.dash),
  };
  const total = round4(weighted.dist + weighted.capture + weighted.flank + weighted.dash);

  return {
    scores: {
      distScore: round4(distScore),
      captureValue: round4(captureValue),
      flankRisk: round4(flankRisk),
      dashScore: round4(dashScore),
    },
    weighted,
    total,
  };
}

function decideAiMove(unit, state, config) {
  const diffCfg = config.difficulties[state.difficulty];
  const gameCfg = config.game;
  const fsm = chooseAiState(unit, state, diffCfg);
  const weights = diffCfg.weights[fsm.state];
  const teammate = unit.id === 'chaser' ? state.ai.ambusher : state.ai.chaser;

  let targetTile = { x: state.player.x, y: state.player.y };
  let predictedPlayerTile = null;

  if (fsm.state === 'Scout' || fsm.state === 'Retreat') {
    const unitDist = computeDistMap(state.grid, state.size, unit.x, unit.y);
    const { trial } = nearestTrial(state.trials, unitDist, state.size);
    if (trial) targetTile = { x: trial.x, y: trial.y };
  } else if (fsm.state === 'Ambush') {
    predictedPlayerTile = predictPlayerNextTile(state);
    targetTile = predictedPlayerTile;
  }

  const targetDistMap = computeDistMap(state.grid, state.size, targetTile.x, targetTile.y);
  const occupied = [
    { x: state.player.x, y: state.player.y },
    { x: teammate.x, y: teammate.y },
  ];
  const candidates = getReachableCandidates(
    state.grid,
    state.size,
    unit,
    gameCfg.aiMoveRange,
    gameCfg.aiDashRange,
    unit.dashCd,
    occupied
  );

  const evaluated = candidates.map((cand) => {
    const res = scoreCandidate(
      cand,
      {
        grid: state.grid,
        size: state.size,
        targetDistMap,
        trials: state.trials,
        holdTrialId: unit.holdTrialId,
        holdTurns: unit.holdTurns,
        trialHoldTurns: gameCfg.trialHoldTurns,
        dashCd: unit.dashCd,
        isBotPlayer: false,
        fsmState: fsm.state,
        predictedPlayerTile,
        teammatePos: teammate,
        playerPos: state.player,
        curPos: unit,
      },
      weights
    );
    return { cand, ...res };
  });

  evaluated.sort((a, b) => {
    if (b.total !== a.total) return b.total - a.total;
    if (a.cand.usedDash !== b.cand.usedDash) return a.cand.usedDash ? 1 : -1;
    return a.cand.y !== b.cand.y ? a.cand.y - b.cand.y : a.cand.x - b.cand.x;
  });

  const best = evaluated[0];
  const runnerUp = evaluated.length > 1 ? evaluated[1] : null;

  return {
    unitId: unit.id,
    unitName: unit.name,
    from: { x: unit.x, y: unit.y },
    to: { x: best.cand.x, y: best.cand.y },
    steps: best.cand.steps,
    usedDash: best.cand.usedDash,
    state: fsm.state,
    stateReason: fsm.reason,
    targetTile,
    predictedPlayerTile,
    weights,
    scores: best.scores,
    weighted: best.weighted,
    totalUtility: best.total,
    runnerUp: runnerUp
      ? {
          to: { x: runnerUp.cand.x, y: runnerUp.cand.y },
          usedDash: runnerUp.cand.usedDash,
          totalUtility: runnerUp.total,
          scores: runnerUp.scores,
        }
      : null,
  };
}

function decideBotPlayerMove(state, config) {
  const gameCfg = config.game;
  const weights = config.botPlayerWeights;
  const pDist = computeDistMap(state.grid, state.size, state.player.x, state.player.y);

  let bestTrial = null;
  let bestCost = Infinity;
  const uncontested = state.trials.filter(
    (t) => !samePos(t, state.ai.chaser) && !samePos(t, state.ai.ambusher)
  );
  const pool = uncontested.length > 0 ? uncontested : state.trials;
  for (let i = 0; i < pool.length; i++) {
    const t = pool[i];
    const d = pDist[t.y * state.size + t.x];
    if (d < 0) continue;
    const cost = d - 0.5 * Math.min(manhattan(t, state.ai.chaser), 8);
    if (cost < bestCost) {
      bestCost = cost;
      bestTrial = t;
    }
  }

  const targetTile = bestTrial ? { x: bestTrial.x, y: bestTrial.y } : { x: state.player.x, y: state.player.y };
  const targetDistMap = computeDistMap(state.grid, state.size, targetTile.x, targetTile.y);
  const occupied = [
    { x: state.ai.chaser.x, y: state.ai.chaser.y },
    { x: state.ai.ambusher.x, y: state.ai.ambusher.y },
  ];
  const candidates = getReachableCandidates(
    state.grid,
    state.size,
    state.player,
    gameCfg.playerMoveRange,
    gameCfg.playerDashRange,
    state.player.dashCd,
    occupied
  );

  const evaluated = candidates.map((cand) => {
    const res = scoreCandidate(
      cand,
      {
        grid: state.grid,
        size: state.size,
        targetDistMap,
        trials: state.trials,
        holdTrialId: state.player.holdTrialId,
        holdTurns: state.player.holdTurns,
        trialHoldTurns: gameCfg.trialHoldTurns,
        dashCd: state.player.dashCd,
        isBotPlayer: true,
        chaserPos: state.ai.chaser,
        ambusherPos: state.ai.ambusher,
        curPos: state.player,
      },
      weights
    );
    return { cand, ...res };
  });

  evaluated.sort((a, b) => {
    if (b.total !== a.total) return b.total - a.total;
    if (a.cand.usedDash !== b.cand.usedDash) return a.cand.usedDash ? 1 : -1;
    return a.cand.y !== b.cand.y ? a.cand.y - b.cand.y : a.cand.x - b.cand.x;
  });

  const best = evaluated[0];
  return {
    from: { x: state.player.x, y: state.player.y },
    to: { x: best.cand.x, y: best.cand.y },
    steps: best.cand.steps,
    usedDash: best.cand.usedDash,
    scores: best.scores,
    weighted: best.weighted,
    totalUtility: best.total,
  };
}

function updateHoldAndCapture(unit, state, gameCfg, isPlayer) {
  const t = findTrialAt(state, unit.x, unit.y);
  if (!t) {
    unit.holdTrialId = null;
    unit.holdTurns = 0;
    return null;
  }
  if (unit.holdTrialId === t.id) unit.holdTurns += 1;
  else {
    unit.holdTrialId = t.id;
    unit.holdTurns = 1;
  }
  if (unit.holdTurns >= gameCfg.trialHoldTurns) {
    if (isPlayer) state.playerScore += 1;
    else state.aiScore += 1;
    state.trials = state.trials.filter((item) => item.id !== t.id);
    unit.holdTrialId = null;
    unit.holdTurns = 0;
    return t;
  }
  return null;
}

function spawnTrialIfDue(state, gameCfg) {
  if (state.turn % gameCfg.trialSpawnInterval !== 0) return null;
  if (state.trials.length >= gameCfg.maxActiveTrials) return null;

  const candidates = [];
  for (let y = 1; y < state.size - 1; y++) {
    for (let x = 1; x < state.size - 1; x++) {
      if (state.grid[y * state.size + x] !== 0) continue;
      if (walkableNeighbors(state.grid, state.size, x, y).length < 2) continue;
      if (samePos({ x, y }, state.player)) continue;
      if (samePos({ x, y }, state.ai.chaser) || samePos({ x, y }, state.ai.ambusher)) continue;
      if (findTrialAt(state, x, y)) continue;
      if (manhattan({ x, y }, state.player) < 3) continue;
      candidates.push({ x, y });
    }
  }
  if (candidates.length === 0) return null;
  const chosen = candidates[Math.floor(nextStateRng(state) * candidates.length)];
  state.nextTrialId += 1;
  const nt = { id: state.nextTrialId, x: chosen.x, y: chosen.y };
  state.trials.push(nt);
  return nt;
}

function stepTurn(state, config, playerTarget, recordLog) {
  if (state.winner) return null;
  const gameCfg = config.game;
  state.turn += 1;
  const events = [];

  const prevPx = state.player.x;
  const prevPy = state.player.y;
  const pSteps = manhattan(state.player, playerTarget);
  const pUsedDash = Boolean(playerTarget.usedDash);
  state.player.x = playerTarget.x;
  state.player.y = playerTarget.y;
  state.player.lastMove = { dx: playerTarget.x - prevPx, dy: playerTarget.y - prevPy };
  if (pUsedDash) state.player.dashCd = gameCfg.playerDashCooldown;
  else if (state.player.dashCd > 0) state.player.dashCd -= 1;
  if (state.tagGrace > 0) state.tagGrace -= 1;

  const pCaptured = updateHoldAndCapture(state.player, state, gameCfg, true);
  if (pCaptured) events.push(`玩家占领试炼点 #${pCaptured.id} (+1分)`);

  if (state.ai.chaser.holdTurns > 0 && manhattan(state.player, state.ai.chaser) <= 1) {
    state.ai.chaser.holdTrialId = null;
    state.ai.chaser.holdTurns = 0;
    events.push('玩家贴近打断了追击型 AI 的占点');
  }
  if (state.ai.ambusher.holdTurns > 0 && manhattan(state.player, state.ai.ambusher) <= 1) {
    state.ai.ambusher.holdTrialId = null;
    state.ai.ambusher.holdTurns = 0;
    events.push('玩家贴近打断了伏击型 AI 的占点');
  }

  const chaserDecision = decideAiMove(state.ai.chaser, state, config);
  state.ai.chaser.state = chaserDecision.state;
  state.ai.chaser.lastDecision = chaserDecision;
  state.ai.chaser.x = chaserDecision.to.x;
  state.ai.chaser.y = chaserDecision.to.y;
  if (chaserDecision.usedDash) state.ai.chaser.dashCd = gameCfg.aiDashCooldown;
  else if (state.ai.chaser.dashCd > 0) state.ai.chaser.dashCd -= 1;
  const cCaptured = updateHoldAndCapture(state.ai.chaser, state, gameCfg, false);
  if (cCaptured) events.push(`AI追击型占领试炼点 #${cCaptured.id} (+1分)`);

  const ambusherDecision = decideAiMove(state.ai.ambusher, state, config);
  state.ai.ambusher.state = ambusherDecision.state;
  state.ai.ambusher.lastDecision = ambusherDecision;
  state.ai.ambusher.x = ambusherDecision.to.x;
  state.ai.ambusher.y = ambusherDecision.to.y;
  if (ambusherDecision.usedDash) state.ai.ambusher.dashCd = gameCfg.aiDashCooldown;
  else if (state.ai.ambusher.dashCd > 0) state.ai.ambusher.dashCd -= 1;
  const aCaptured = updateHoldAndCapture(state.ai.ambusher, state, gameCfg, false);
  if (aCaptured) events.push(`AI伏击型占领试炼点 #${aCaptured.id} (+1分)`);

  const dChaser = manhattan(state.player, state.ai.chaser);
  const dAmbusher = manhattan(state.player, state.ai.ambusher);
  if (dChaser <= 1 && state.tagGrace === 0) {
    state.playerScore = Math.max(0, state.playerScore - 1);
    state.player.holdTrialId = null;
    state.player.holdTurns = 0;
    state.tagGrace = 2;
    events.push('追击型贴住玩家！玩家 -1 分并打断占点');
  } else if (dAmbusher <= 1) {
    state.player.holdTrialId = null;
    state.player.holdTurns = 0;
    events.push('伏击型贴近干扰！打断玩家占点');
  }

  const spawned = spawnTrialIfDue(state, gameCfg);
  if (spawned) events.push(`刷新试炼点 #${spawned.id} (${spawned.x},${spawned.y})`);

  if (state.playerScore >= state.winScore && state.aiScore < state.winScore) state.winner = 'player';
  else if (state.aiScore >= state.winScore && state.playerScore < state.winScore) state.winner = 'ai';
  else if (state.playerScore >= state.winScore && state.aiScore >= state.winScore) {
    state.winner = state.playerScore >= state.aiScore ? 'player' : 'ai';
  } else if (state.turn >= state.maxTurns) {
    if (state.playerScore > state.aiScore) state.winner = 'player';
    else if (state.aiScore > state.playerScore) state.winner = 'ai';
    else state.winner = 'draw';
  }

  if (!recordLog) {
    return {
      turn: state.turn,
      chaserState: chaserDecision.state,
      ambusherState: ambusherDecision.state,
      events,
    };
  }

  return {
    turn: state.turn,
    scoreAfter: { player: state.playerScore, ai: state.aiScore },
    trialsAfter: state.trials.map((t) => ({ id: t.id, x: t.x, y: t.y })),
    playerMove: {
      from: { x: prevPx, y: prevPy },
      to: { x: state.player.x, y: state.player.y },
      steps: pSteps,
      usedDash: pUsedDash,
    },
    aiDecisions: {
      chaser: chaserDecision,
      ambusher: ambusherDecision,
    },
    events,
  };
}

function runAutoMatch(config, difficulty, seed, recordLog = false) {
  const state = createInitialState(config, difficulty, seed);
  const stateCounts = { Scout: 0, Chase: 0, Ambush: 0, Retreat: 0 };
  const turnLogs = recordLog ? [] : null;
  const turnDurationsMs = [];

  while (!state.winner && state.turn < state.maxTurns) {
    const t0 = performance.now();
    const botMove = decideBotPlayerMove(state, config);
    const entry = stepTurn(
      state,
      config,
      { x: botMove.to.x, y: botMove.to.y, usedDash: botMove.usedDash },
      recordLog
    );
    const t1 = performance.now();
    turnDurationsMs.push(t1 - t0);

    if (recordLog) {
      entry.botMove = botMove;
      turnLogs.push(entry);
      stateCounts[entry.aiDecisions.chaser.state] += 1;
      stateCounts[entry.aiDecisions.ambusher.state] += 1;
    } else {
      stateCounts[entry.chaserState] += 1;
      stateCounts[entry.ambusherState] += 1;
    }
  }

  return {
    meta: {
      seed,
      difficulty,
      difficultyLabel: config.difficulties[difficulty].label,
      winner: state.winner,
      turns: state.turn,
      finalScore: { player: state.playerScore, ai: state.aiScore },
      levelValidation: state.levelValidation,
    },
    stateCounts,
    turnDurationsMs,
    turns: turnLogs,
  };
}

module.exports = {
  DIRS,
  createRng,
  manhattan,
  computeDistMap,
  getReachableCandidates,
  generateRawLevel,
  validateLevel,
  generateAndRepairLevel,
  createInitialState,
  decideAiMove,
  decideBotPlayerMove,
  stepTurn,
  runAutoMatch,
};
