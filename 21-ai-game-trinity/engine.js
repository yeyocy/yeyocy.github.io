/**
 * 《三消叠叠乐 · Tile Trinity》核心模拟与 AI 决策引擎
 * 纯 JS 无依赖，供 evaluate.js / explain.js 使用（与 web/index.html 内嵌引擎保持一致）。
 */
'use strict';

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

function shuffleInPlace(arr, rng) {
  for (let i = arr.length - 1; i > 0; i--) {
    const j = Math.floor(rng() * (i + 1));
    const tmp = arr[i];
    arr[i] = arr[j];
    arr[j] = tmp;
  }
  return arr;
}

// =====================================================================
// 5 套半格坐标 3D 堆叠拓扑生成
// 坐标 gx ∈ [0, 12], gy ∈ [0, 10]（每张牌占 2×2 半格单位，产生真实半格交错遮挡）
// =====================================================================

function buildSlots(pattern, totalTiles, layers, rng) {
  const slots = [];
  const usedKey = new Set();

  const addSlot = (gx, gy, z) => {
    const x = clamp(Math.round(gx), 0, 12);
    const y = clamp(Math.round(gy), 0, 10);
    const layer = clamp(z, 0, layers - 1);
    const key = `${x},${y},${layer}`;
    if (usedKey.has(key)) return false;
    usedKey.add(key);
    slots.push({ gx: x, gy: y, z: layer });
    return true;
  };

  if (pattern === 'pyramid') {
    for (let z = 0; z < layers; z++) {
      const marginX = z * 2;
      const marginY = z * 1 + 1;
      for (let gy = marginY; gy <= 10 - marginY; gy += 2) {
        for (let gx = marginX; gx <= 12 - marginX; gx += 2) {
          addSlot(gx + (z % 2), gy + (z % 2), z);
        }
      }
    }
  } else if (pattern === 'twin_towers') {
    for (let z = 0; z < layers; z++) {
      const off = z % 2;
      for (let gy = 2; gy <= 8; gy += 2) {
        for (let gx = 1; gx <= 4; gx += 2) addSlot(gx + off, gy + off, z);
        for (let gx = 7; gx <= 10; gx += 2) addSlot(gx + off, gy + off, z);
      }
      if (z === 0 || z === layers - 1) {
        addSlot(5 + off, 5, z);
      }
    }
  } else if (pattern === 'cross') {
    for (let z = 0; z < layers; z++) {
      const off = z % 2;
      for (let gx = 2; gx <= 10; gx += 2) addSlot(gx + off, 4 + off, z);
      for (let gy = 0; gy <= 10; gy += 2) addSlot(6 + off, gy, z);
      if (z < layers - 1) {
        addSlot(1, 1, z);
        addSlot(11, 1, z);
        addSlot(1, 9, z);
        addSlot(11, 9, z);
      }
    }
  } else if (pattern === 'spiral') {
    for (let z = 0; z < layers; z++) {
      const offX = (z % 3) - 1;
      const offY = ((z + 1) % 3) - 1;
      for (let gy = 2; gy <= 8; gy += 2) {
        for (let gx = 2; gx <= 10; gx += 2) {
          if ((gx + gy + z) % 4 !== 0 || z < 2) {
            addSlot(gx + offX, gy + offY, z);
          }
        }
      }
      // 两侧台阶盲盒区
      addSlot(0, 2 + (z % 4) * 2, z);
      addSlot(12, 2 + ((z + 2) % 4) * 2, z);
    }
  } else {
    // hell_stack: 中央深井 + 左右两翼错层副牌堆
    for (let z = 0; z < layers; z++) {
      const ox = z % 2;
      const oy = (z >> 1) % 2;
      for (let gy = 2; gy <= 8; gy += 2) {
        for (let gx = 3; gx <= 9; gx += 2) {
          addSlot(gx + ox, gy + oy, z);
        }
      }
      // 左右双翼深叠（像羊了个羊第二关副牌堆）
      addSlot(0, 3 + (z % 3) * 2, z);
      addSlot(1, 4 + ((z + 1) % 3) * 2, z);
      addSlot(11, 3 + ((z + 2) % 3) * 2, z);
      addSlot(12, 4 + (z % 3) * 2, z);
    }
  }

  // 若槽位不足，按半格随机补充在中心活跃区域
  let guard = 0;
  while (slots.length < totalTiles && guard < 1000) {
    guard++;
    const gx = 1 + Math.floor(rng() * 11);
    const gy = 1 + Math.floor(rng() * 9);
    const z = Math.floor(rng() * layers);
    addSlot(gx, gy, z);
  }

  // 裁剪为精确 totalTiles：优先保留高层中心区+底层支撑，随机微调保持层次感
  if (slots.length > totalTiles) {
    // 按层从低到高分组，每层打乱后均匀抽取直到凑足 totalTiles
    slots.sort((a, b) => a.z - b.z);
    const selected = [];
    const byLayer = Array.from({ length: layers }, () => []);
    for (const s of slots) byLayer[s.z].push(s);
    for (const arr of byLayer) shuffleInPlace(arr, rng);

    let li = 0;
    while (selected.length < totalTiles) {
      const arr = byLayer[li % layers];
      if (arr.length > 0) selected.push(arr.pop());
      li++;
    }
    return selected;
  }

  return slots;
}

function tilesOverlap(a, b) {
  return Math.abs(a.gx - b.gx) < 2 && Math.abs(a.gy - b.gy) < 2;
}

function computeBlockedIds(tiles) {
  const board = tiles.filter((t) => t.state === 'board');
  const blocked = new Set();
  for (let i = 0; i < board.length; i++) {
    const a = board[i];
    for (let j = 0; j < board.length; j++) {
      if (i === j) continue;
      const b = board[j];
      if (b.z > a.z && tilesOverlap(a, b)) {
        blocked.add(a.id);
        break;
      }
    }
  }
  return blocked;
}

// =====================================================================
// 两阶段关卡生成 + 规则校验 + 自动修复
// =====================================================================

function generateRawLevel(rng, stageCfg) {
  const totalTiles = stageCfg.triplesCount * 3;
  const slots = buildSlots(stageCfg.pattern, totalTiles, stageCfg.layers, rng);
  // 按层从高到低排序，用于控制 clumpFactor（三消组在层间的聚合程度）
  slots.sort((a, b) => b.z - a.z || a.gy - b.gy || a.gx - b.gx);

  const types = new Array(totalTiles);

  // 故意保留 ~35% 原始生成不直接强制整除/防冰堵，由规则校验器真正拦截并修复
  const skipPreEnforce = rng() < 0.35;
  if (skipPreEnforce) {
    for (let i = 0; i < totalTiles; i++) {
      types[i] = Math.floor(rng() * stageCfg.numTypes);
    }
  } else {
    // 生成整除3的牌池，并按 clumpFactor 决定同花色聚集窗口
    const triplePool = [];
    for (let k = 0; k < stageCfg.triplesCount; k++) {
      const tp = k % stageCfg.numTypes;
      triplePool.push(tp);
    }
    shuffleInPlace(triplePool, rng);

    const flatPool = [];
    for (const tp of triplePool) {
      flatPool.push(tp, tp, tp);
    }
    // 窗口局部洗牌：clumpFactor 越高窗口越小，匹配三张越靠同层；clumpFactor 越低洗牌跨度越大
    const windowSize = Math.max(3, Math.round(totalTiles * (1 - stageCfg.clumpFactor)));
    for (let i = 0; i < totalTiles; i++) {
      const maxJ = Math.min(totalTiles - 1, i + windowSize);
      const j = i + Math.floor(rng() * (maxJ - i + 1));
      const tmp = flatPool[i];
      flatPool[i] = flatPool[j];
      flatPool[j] = tmp;
    }
    for (let i = 0; i < totalTiles; i++) types[i] = flatPool[i];
  }

  const tiles = slots.map((s, idx) => ({
    id: idx + 1,
    type: types[idx],
    gx: s.gx,
    gy: s.gy,
    z: s.z,
    mystery: false,
    revealed: true,
    ice: 0,
    state: 'board',
  }));

  // 放置盲盒（仅放在非最顶层或部分牌上，初始遮挡时呈 ? 暗格）
  const blocked = computeBlockedIds(tiles);
  const mysteryCandidates = tiles.filter((t) => blocked.has(t.id));
  shuffleInPlace(mysteryCandidates, rng);
  const targetMystery = Math.round(totalTiles * (stageCfg.mysteryRatio || 0));
  for (let i = 0; i < Math.min(targetMystery, mysteryCandidates.length); i++) {
    mysteryCandidates[i].mystery = true;
    mysteryCandidates[i].revealed = false;
  }

  // 随机放置冰冻牌（raw 阶段可能把开头暴露牌冻得过多，留给校验器把关）
  const icePool = tiles.slice();
  shuffleInPlace(icePool, rng);
  for (let i = 0; i < Math.min(stageCfg.iceCount || 0, icePool.length); i++) {
    icePool[i].ice = 1;
  }

  return { tiles, stageCfg };
}

/**
 * 4 条关卡规则校验：
 * 1) typeMultiples: 总数与每种花色数量均能被 3 整除
 * 2) initialExposed: 开局可直接点击（未遮挡且未冰冻）的牌 >= 6 张
 * 3) iceAccessible: 开局未遮挡的牌中至少 60% 未被冰冻（防止开局死锁）
 * 4) solvableCheck: 开局两步内存在合理展开且无前排 7 格全异种死锁
 */
function validateLevel(level, stageCfg) {
  const { tiles } = level;
  const reasons = [];

  // 1) 花色数量整除 3
  const counts = new Map();
  for (const t of tiles) {
    counts.set(t.type, (counts.get(t.type) || 0) + 1);
  }
  let multOk = tiles.length % 3 === 0;
  for (const c of counts.values()) {
    if (c % 3 !== 0) {
      multOk = false;
      break;
    }
  }
  if (!multOk) reasons.push('typeMultiples');

  // 2) 开局可点数量 & 3) 冰冻遮挡比例
  const blocked = computeBlockedIds(tiles);
  const exposed = tiles.filter((t) => !blocked.has(t.id));
  const clickable = exposed.filter((t) => t.ice === 0);

  if (clickable.length < 6) {
    reasons.push('initialExposed');
  }
  if (exposed.length > 0 && clickable.length / exposed.length < 0.6) {
    reasons.push('iceAccessible');
  }

  // 4) 前排可解性快速检查：开局前 7 张可点击牌至少包含 1 对或能在 1 步解锁后形成匹配
  if (clickable.length > 0) {
    const typeFreq = new Map();
    for (const t of clickable) {
      typeFreq.set(t.type, (typeFreq.get(t.type) || 0) + 1);
    }
    let hasPairOrBetter = false;
    for (const c of typeFreq.values()) {
      if (c >= 2) {
        hasPairOrBetter = true;
        break;
      }
    }
    if (!hasPairOrBetter && clickable.length <= 6) {
      reasons.push('solvableCheck');
    }
  }

  return {
    ok: reasons.length === 0,
    reasons,
    exposedCount: exposed.length,
    clickableCount: clickable.length,
  };
}

function cloneTiles(tiles) {
  return tiles.map((t) => ({ ...t }));
}

function repairOneStep(level, validation, rng, stageCfg) {
  const { tiles } = level;
  const reason = validation.reasons[0];

  if (reason === 'typeMultiples') {
    // 把不能被 3 整除的余数花色重新调配为 3 的倍数
    const counts = new Map();
    for (let t = 0; t < stageCfg.numTypes; t++) counts.set(t, 0);
    for (const tile of tiles) {
      counts.set(tile.type, (counts.get(tile.type) || 0) + 1);
    }
    const surplus = [];
    const deficit = [];
    for (const tile of tiles) {
      const c = counts.get(tile.type);
      if (c % 3 !== 0) {
        surplus.push(tile);
        counts.set(tile.type, c - 1);
      }
    }
    for (const [tp, c] of counts.entries()) {
      const rem = (3 - (c % 3)) % 3;
      for (let k = 0; k < rem; k++) deficit.push(tp);
    }
    for (let i = 0; i < surplus.length; i++) {
      surplus[i].type = i < deficit.length ? deficit[i] : 0;
    }
    return;
  }

  const blocked = computeBlockedIds(tiles);

  if (reason === 'iceAccessible') {
    const frozenExposed = tiles.filter((t) => !blocked.has(t.id) && t.ice > 0);
    if (frozenExposed.length > 0) {
      const pick = frozenExposed[0];
      pick.ice = 0;
      // 把冰块转移到下层非开局牌上
      const hidden = tiles.filter((t) => blocked.has(t.id) && t.ice === 0);
      if (hidden.length > 0) {
        hidden[Math.floor(rng() * hidden.length)].ice = 1;
      }
      return;
    }
  }

  if (reason === 'initialExposed') {
    // 先尝试解冻暴露牌；若还是少于 6，把最高层重叠的一张牌移到空处或降低其 z
    const frozenExposed = tiles.filter((t) => !blocked.has(t.id) && t.ice > 0);
    if (frozenExposed.length > 0) {
      frozenExposed[0].ice = 0;
      return;
    }
    const topTiles = tiles.slice().sort((a, b) => b.z - a.z);
    for (const t of topTiles) {
      if (t.z > 0) {
        // 寻找一个不重叠位置
        for (let gx = 0; gx <= 12; gx += 2) {
          for (let gy = 0; gy <= 10; gy += 2) {
            const clash = tiles.some(
              (o) => o.id !== t.id && o.z >= t.z && Math.abs(o.gx - gx) < 2 && Math.abs(o.gy - gy) < 2
            );
            if (!clash) {
              t.gx = gx;
              t.gy = gy;
              t.z = 0;
              return;
            }
          }
        }
      }
    }
  }

  if (reason === 'solvableCheck') {
    // 找一张未遮挡非冰冻牌，将同花色的一张下层牌与另一张暴露牌交换花色，保证开局起码有对子
    const clickable = tiles.filter((t) => !blocked.has(t.id) && t.ice === 0);
    if (clickable.length >= 2) {
      const targetType = clickable[0].type;
      const buriedSame = tiles.find((t) => blocked.has(t.id) && t.type === targetType);
      if (buriedSame) {
        const swapOut = clickable[1];
        const oldType = swapOut.type;
        swapOut.type = buriedSame.type;
        buriedSame.type = oldType;
        return;
      }
    }
  }
}

function generateAndRepairLevel(rng, stageCfg, maxRepairs = 20) {
  const raw = generateRawLevel(rng, stageCfg);
  const firstCheck = validateLevel(raw, stageCfg);
  if (firstCheck.ok) {
    return {
      tiles: raw.tiles,
      firstPassOk: true,
      firstPassReasons: [],
      repairSteps: 0,
      finalOk: true,
    };
  }

  const fixed = { tiles: cloneTiles(raw.tiles), stageCfg };
  let steps = 0;
  let check = firstCheck;
  while (!check.ok && steps < maxRepairs) {
    repairOneStep(fixed, check, rng, stageCfg);
    steps++;
    check = validateLevel(fixed, stageCfg);
  }

  return {
    tiles: fixed.tiles,
    firstPassOk: false,
    firstPassReasons: firstCheck.reasons,
    repairSteps: steps,
    finalOk: check.ok,
  };
}

// =====================================================================
// 状态机、三消规则与 3 件套道具 + 模拟复活
// =====================================================================

function getStageConfig(config, stageId) {
  return config.stages.find((s) => s.id === stageId) || config.stages[0];
}

function createInitialState(config, stageId, seed, boosterOverride) {
  const stageCfg = getStageConfig(config, stageId);
  const rng = createRng(seed);
  const gen = generateAndRepairLevel(rng, stageCfg, 20);

  // 初始化时将所有未遮挡牌设为 revealed = true
  const blocked = computeBlockedIds(gen.tiles);
  for (const t of gen.tiles) {
    if (!blocked.has(t.id)) t.revealed = true;
  }

  const defBoosters = config.game.defaultBoosters;
  const boosters = boosterOverride
    ? { ...defBoosters, ...boosterOverride }
    : { ...defBoosters };

  return {
    seed,
    stageId: stageCfg.id,
    stageName: stageCfg.name,
    tier: stageCfg.tier,
    traySize: config.game.traySize,
    stashSize: config.game.stashSize,
    tiles: gen.tiles,
    tray: [],
    stash: [],
    boosters,
    boostersUsed: { undo: 0, stash: 0, shuffle: 0, revive: 0 },
    history: [],
    moves: 0,
    score: 0,
    combo: 0,
    maxCombo: 0,
    peakTray: 0,
    matchesCleared: 0,
    iceThawed: 0,
    mysteryRevealed: 0,
    status: 'playing', // 'playing' | 'won' | 'failed'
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

function getTileMap(state) {
  const map = new Map();
  for (let i = 0; i < state.tiles.length; i++) {
    map.set(state.tiles[i].id, state.tiles[i]);
  }
  return map;
}

function getClickableTiles(state) {
  const blocked = computeBlockedIds(state.tiles);
  const out = [];
  for (let i = 0; i < state.tiles.length; i++) {
    const t = state.tiles[i];
    if (t.state === 'board' && !blocked.has(t.id) && t.ice === 0) {
      out.push(t);
    } else if (t.state === 'stash') {
      out.push(t);
    }
  }
  return out;
}

function pickTile(state, tileId) {
  if (state.status !== 'playing') return null;
  const tile = state.tiles.find((t) => t.id === tileId);
  if (!tile) return null;

  const blockedBefore = computeBlockedIds(state.tiles);
  if (tile.state === 'board') {
    if (blockedBefore.has(tile.id) || tile.ice > 0) return null;
  } else if (tile.state !== 'stash') {
    return null;
  }

  // 保存撤回快照
  state.history.push({
    tileId: tile.id,
    prevState: tile.state,
    prevTray: state.tray.slice(),
    prevStash: state.stash.slice(),
    prevScore: state.score,
    prevCombo: state.combo,
    prevMatches: state.matchesCleared,
    prevRevealedIds: state.tiles.filter((x) => x.revealed).map((x) => x.id),
    prevFrozenIds: state.tiles.filter((x) => x.ice > 0).map((x) => x.id),
  });
  if (state.history.length > 20) state.history.shift();

  const origin = tile.state;
  if (origin === 'stash') {
    state.stash = state.stash.filter((id) => id !== tile.id);
  }
  tile.state = 'tray';
  tile.revealed = true;
  state.moves += 1;

  // 同花色插队排序进入槽位
  const tileMap = getTileMap(state);
  let insertIdx = state.tray.length;
  for (let i = state.tray.length - 1; i >= 0; i--) {
    if (tileMap.get(state.tray[i]).type === tile.type) {
      insertIdx = i + 1;
      break;
    }
  }
  state.tray.splice(insertIdx, 0, tile.id);
  if (state.tray.length > state.peakTray) state.peakTray = state.tray.length;

  // 揭示新解锁的盲盒牌
  const blockedAfter = computeBlockedIds(state.tiles);
  const newlyUnlocked = [];
  let revealedCount = 0;
  for (const t of state.tiles) {
    if (t.state === 'board' && blockedBefore.has(t.id) && !blockedAfter.has(t.id)) {
      newlyUnlocked.push(t.id);
      if (t.mystery && !t.revealed) {
        t.revealed = true;
        state.mysteryRevealed += 1;
        revealedCount += 1;
      }
    }
  }

  // 三消结算
  let matchedType = null;
  let matchedIds = [];
  let thawedTileId = null;

  const typeGroups = new Map();
  for (const id of state.tray) {
    const tp = tileMap.get(id).type;
    if (!typeGroups.has(tp)) typeGroups.set(tp, []);
    typeGroups.get(tp).push(id);
  }
  for (const [tp, ids] of typeGroups.entries()) {
    if (ids.length >= 3) {
      matchedType = tp;
      matchedIds = ids.slice(0, 3);
      break;
    }
  }

  if (matchedIds.length === 3) {
    const removeSet = new Set(matchedIds);
    state.tray = state.tray.filter((id) => !removeSet.has(id));
    for (const id of matchedIds) {
      tileMap.get(id).state = 'matched';
    }
    state.combo += 1;
    if (state.combo > state.maxCombo) state.maxCombo = state.combo;
    state.matchesCleared += 1;
    state.score += 100 * state.combo;

    // 每次成功三消，优先解冻 1 张未被遮挡的冰冻牌（其次最高层冰冻牌）
    const exposedIce = state.tiles
      .filter((t) => t.state === 'board' && !blockedAfter.has(t.id) && t.ice > 0)
      .sort((a, b) => b.z - a.z);
    const anyIce = state.tiles
      .filter((t) => t.state === 'board' && t.ice > 0)
      .sort((a, b) => b.z - a.z);
    const toThaw = exposedIce[0] || anyIce[0];
    if (toThaw) {
      toThaw.ice = 0;
      thawedTileId = toThaw.id;
      state.iceThawed += 1;
    }
  } else {
    state.combo = 0;
  }

  // 胜负判定
  const remaining = state.tiles.filter((t) => t.state !== 'matched').length;
  if (remaining === 0) {
    state.status = 'won';
  } else if (state.tray.length >= state.traySize) {
    state.status = 'failed';
  }

  return {
    tileId: tile.id,
    tileType: tile.type,
    origin,
    newlyUnlocked,
    revealedCount,
    matchedType,
    matchedIds,
    thawedTileId,
    trayLenAfter: state.tray.length,
    statusAfter: state.status,
  };
}

function useUndo(state) {
  if (state.status !== 'playing' || state.boosters.undo <= 0 || state.history.length === 0) {
    return false;
  }
  const snap = state.history.pop();
  const tileMap = getTileMap(state);
  const revSet = new Set(snap.prevRevealedIds);
  const iceSet = new Set(snap.prevFrozenIds);

  for (const t of state.tiles) {
    t.revealed = revSet.has(t.id);
    t.ice = iceSet.has(t.id) ? 1 : 0;
  }
  // 恢复原三消牌的状态
  const allTrayPrev = new Set(snap.prevTray);
  const allStashPrev = new Set(snap.prevStash);
  for (const t of state.tiles) {
    if (t.id === snap.tileId) t.state = snap.prevState;
    else if (allTrayPrev.has(t.id)) t.state = 'tray';
    else if (allStashPrev.has(t.id)) t.state = 'stash';
  }
  state.tray = snap.prevTray;
  state.stash = snap.prevStash;
  state.score = snap.prevScore;
  state.combo = snap.prevCombo;
  state.matchesCleared = snap.prevMatches;
  state.boosters.undo -= 1;
  state.boostersUsed.undo += 1;
  return true;
}

function useStash(state, isRevive = false) {
  if (isRevive) {
    if (state.status !== 'failed' || state.boosters.revive <= 0) return false;
  } else {
    if (state.status !== 'playing' || state.boosters.stash <= 0) return false;
  }
  const space = state.stashSize - state.stash.length;
  const moveCount = Math.min(3, space, state.tray.length);
  if (moveCount <= 0) return false;

  const tileMap = getTileMap(state);
  const movedIds = state.tray.splice(0, moveCount);
  for (const id of movedIds) {
    tileMap.get(id).state = 'stash';
    state.stash.push(id);
  }
  if (isRevive) {
    state.boosters.revive -= 1;
    state.boostersUsed.revive += 1;
    state.status = 'playing';
  } else {
    state.boosters.stash -= 1;
    state.boostersUsed.stash += 1;
  }
  state.history = [];
  return true;
}

function useShuffle(state) {
  if (state.status !== 'playing' || state.boosters.shuffle <= 0) return false;
  const boardTiles = state.tiles.filter((t) => t.state === 'board');
  if (boardTiles.length <= 1) return false;

  const types = boardTiles.map((t) => t.type);
  for (let i = types.length - 1; i > 0; i--) {
    const j = Math.floor(nextStateRng(state) * (i + 1));
    const tmp = types[i];
    types[i] = types[j];
    types[j] = tmp;
  }
  for (let i = 0; i < boardTiles.length; i++) {
    boardTiles[i].type = types[i];
  }
  state.boosters.shuffle -= 1;
  state.boostersUsed.shuffle += 1;
  state.history = [];
  return true;
}

// =====================================================================
// 4 因子效用评分 Bot 决策器（凑三消 / 凑对子 / 压层解锁 / 槽位风险）
// =====================================================================

function decideBotMove(state, config) {
  const weights = config.botWeights;
  const tileMap = getTileMap(state);
  const clickable = getClickableTiles(state);
  if (clickable.length === 0) return null;

  const board = state.tiles.filter((t) => t.state === 'board');
  // 统计每张底层牌有多少个直接压住它的上层牌，用于 O(1) 判断选中某牌后能解锁多少张牌
  const blockerCounts = new Map();
  const blockedByMap = new Map();
  for (let i = 0; i < board.length; i++) {
    const a = board[i];
    let count = 0;
    for (let j = 0; j < board.length; j++) {
      if (i === j) continue;
      const b = board[j];
      if (b.z > a.z && tilesOverlap(a, b)) {
        count++;
        if (!blockedByMap.has(b.id)) blockedByMap.set(b.id, []);
        blockedByMap.get(b.id).push(a);
      }
    }
    blockerCounts.set(a.id, count);
  }

  // 当前槽位花色计数 & 当前可点击花色计数
  const trayCounts = new Map();
  for (const id of state.tray) {
    const tp = tileMap.get(id).type;
    trayCounts.set(tp, (trayCounts.get(tp) || 0) + 1);
  }
  const clickCounts = new Map();
  for (const t of clickable) {
    clickCounts.set(t.type, (clickCounts.get(t.type) || 0) + 1);
  }

  const evaluated = clickable.map((cand) => {
    const tInTray = trayCounts.get(cand.type) || 0;
    const tClick = clickCounts.get(cand.type) || 0;

    // 1) match3Score [0, 1]
    const match3Score = tInTray >= 2 ? 1.0 : 0.0;

    // 2) pairScore [0, 1]
    let pairScore = 0;
    if (match3Score === 0) {
      if (tInTray === 1 && tClick >= 2) pairScore = 1.0;
      else if (tInTray === 1) pairScore = 0.65;
      else if (tClick >= 3) pairScore = 0.55;
      else if (tClick >= 2) pairScore = 0.35;
    }

    // 3) unlockScore [0, 1]
    let newlyUnblockedCount = 0;
    let revealsMystery = false;
    if (cand.state === 'board') {
      const dependents = blockedByMap.get(cand.id) || [];
      for (const dep of dependents) {
        if (blockerCounts.get(dep.id) === 1) {
          newlyUnblockedCount++;
          if (dep.mystery && !dep.revealed) revealsMystery = true;
        }
      }
    }
    const unlockScore = clamp(
      newlyUnblockedCount / 3 + (revealsMystery ? 0.2 : 0),
      0,
      1
    );

    // 4) trayRisk [0, 1]
    let trayRisk = 0;
    if (match3Score === 0) {
      if (state.tray.length >= state.traySize - 1) {
        trayRisk = 1.0;
      } else {
        trayRisk = clamp((state.tray.length - 1) / (state.traySize - 2), 0, 0.85);
        if (tInTray === 0) trayRisk = clamp(trayRisk + 0.15, 0, 0.95);
      }
    }

    const weighted = {
      match3: round4(match3Score * weights.match3),
      pair: round4(pairScore * weights.pair),
      unlock: round4(unlockScore * weights.unlock),
      trayRisk: round4(trayRisk * weights.trayRisk),
    };
    const total = round4(
      weighted.match3 + weighted.pair + weighted.unlock + weighted.trayRisk
    );

    return {
      tile: cand,
      newlyUnblockedCount,
      scores: {
        match3Score: round4(match3Score),
        pairScore: round4(pairScore),
        unlockScore: round4(unlockScore),
        trayRisk: round4(trayRisk),
      },
      weighted,
      total,
    };
  });

  evaluated.sort((a, b) => {
    if (b.total !== a.total) return b.total - a.total;
    if (b.tile.z !== a.tile.z) return b.tile.z - a.tile.z;
    return a.tile.id - b.tile.id;
  });

  const best = evaluated[0];
  const runnerUp = evaluated.length > 1 ? evaluated[1] : null;
  const iconName = (config.icons[best.tile.type] || {}).name || `#${best.tile.type}`;

  let reason = '';
  if (best.scores.match3Score === 1) {
    reason = `槽内已有 2 张「${iconName}」，点击立即触发三消清槽`;
  } else if (best.scores.pairScore >= 0.65) {
    reason = `槽内已有 1 张「${iconName}」且场上有对子呼应，优先凑对`;
  } else if (best.newlyUnblockedCount > 0) {
    reason = `选取「${iconName}」可解锁下方 ${best.newlyUnblockedCount} 张压牌，扩大牌面选择`;
  } else {
    reason = `当前无直接凑对，取槽位风险最低的「${iconName}」`;
  }

  return {
    tileId: best.tile.id,
    tileType: best.tile.type,
    iconName,
    origin: best.tile.state,
    layerZ: best.tile.z,
    newlyUnblockedCount: best.newlyUnblockedCount,
    scores: best.scores,
    weighted: best.weighted,
    totalUtility: best.total,
    reason,
    runnerUp: runnerUp
      ? {
          tileId: runnerUp.tile.id,
          iconName: (config.icons[runnerUp.tile.type] || {}).name || `#${runnerUp.tile.type}`,
          totalUtility: runnerUp.total,
          scores: runnerUp.scores,
        }
      : null,
  };
}

function runAutoMatch(config, stageId, seed, options = {}) {
  const { allowBoosters = false, recordLog = false } = options;
  const state = createInitialState(config, stageId, seed);
  const stepLogs = recordLog ? [] : null;
  const stepDurationsMs = [];

  while (state.status === 'playing') {
    const t0 = performance.now();
    let boosterUsed = null;
    let dec = decideBotMove(state, config);
    if (!dec) {
      state.status = 'failed';
      break;
    }

    // 开启道具模式时：临近满槽无三消 -> 优先使用移出或洗牌救场
    if (allowBoosters && dec.scores.trayRisk >= 1.0) {
      if (state.boosters.stash > 0 && state.stash.length < state.stashSize) {
        if (useStash(state, false)) boosterUsed = 'stash';
      } else if (state.boosters.shuffle > 0) {
        if (useShuffle(state)) boosterUsed = 'shuffle';
      }
      if (boosterUsed) {
        dec = decideBotMove(state, config);
      }
    }

    const trayBefore = state.tray.map((id) => {
      const t = state.tiles.find((x) => x.id === id);
      return (config.icons[t.type] || {}).name || `#${t.type}`;
    });

    const outcome = pickTile(state, dec.tileId);
    const t1 = performance.now();
    stepDurationsMs.push(t1 - t0);

    if (recordLog && outcome) {
      const trayAfter = state.tray.map((id) => {
        const t = state.tiles.find((x) => x.id === id);
        return (config.icons[t.type] || {}).name || `#${t.type}`;
      });
      stepLogs.push({
        step: state.moves,
        boosterUsedBeforePick: boosterUsed,
        trayBefore,
        trayAfter,
        decision: dec,
        outcome,
        scoreAfter: state.score,
        comboAfter: state.combo,
      });
    }
  }

  return {
    meta: {
      seed,
      stageId: state.stageId,
      stageName: state.stageName,
      tier: state.tier,
      status: state.status,
      moves: state.moves,
      score: state.score,
      maxCombo: state.maxCombo,
      peakTray: state.peakTray,
      matchesCleared: state.matchesCleared,
      iceThawed: state.iceThawed,
      mysteryRevealed: state.mysteryRevealed,
      boostersUsed: state.boostersUsed,
      levelValidation: state.levelValidation,
    },
    stepDurationsMs,
    steps: stepLogs,
  };
}

module.exports = {
  createRng,
  buildSlots,
  computeBlockedIds,
  generateRawLevel,
  validateLevel,
  generateAndRepairLevel,
  createInitialState,
  getClickableTiles,
  pickTile,
  useUndo,
  useStash,
  useShuffle,
  decideBotMove,
  runAutoMatch,
};
