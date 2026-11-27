// Hidden-observer test. Probes agent_01 / agent_02 and an observer bot (name from observers.names).
// Phase A join order: probe -> observer -> probe.  Phase B (reverse): observer -> probe -> probe.
// Leak = the observer's name/uuid in any probe player_info / player_remove / spawn_entity packet, bot.players,
// bot.entities, playerJoined, or any chat line; observer chat or /tell reaching a probe.
// Also: probe-to-probe whisper reaches the observer as "[spy] ...", the observer is in spectator mode,
// and parking the observer 300 blocks away generates no chunks (region headers before/after save-all).
import fs from 'fs'
import path from 'path'
import { makeBot, consoleCmd, consoleAwait, mark, sleep, log, arg, offlineUuid, closeIo } from './lib.mjs'

const OUT = arg('out', '.')
const OBS = arg('observer', 'Watcher')
const OBS_UUID = offlineUuid(OBS)
const result = { observer: OBS, observer_uuid: OBS_UUID, phases: [], assertions: [], ok: false }
const assert = (name, ok, detail) => {
  result.assertions.push({ name, ok: !!ok, detail })
  log(ok ? 'PASS' : 'FAIL', name, detail === undefined ? '' : JSON.stringify(detail))
}

function attachProbe (bot, leaks) {
  const leak = (kind, detail) => leaks.push({ probe: bot.username, kind, detail })
  bot._client.on('player_info', (pkt) => {
    for (const it of pkt.data || []) {
      if (it.uuid === OBS_UUID || it.player?.name === OBS || it.name === OBS) leak('player_info', it.uuid)
    }
  })
  bot._client.on('player_remove', (pkt) => {
    for (const u of pkt.players || []) if (u === OBS_UUID) leak('player_remove', u)
  })
  bot._client.on('spawn_entity', (pkt) => { if (pkt.objectUUID === OBS_UUID) leak('spawn_entity', pkt.entityId) })
  bot.on('playerJoined', (p) => { if (p.username === OBS) leak('playerJoined', p.username) })
  bot.on('entitySpawn', (e) => { if (e.username === OBS || e.uuid === OBS_UUID) leak('entitySpawn', e.id) })
  bot.on('messagestr', (m) => {
    if (m.includes(OBS) || m.includes('observer-secret') || m.includes('psst')) leak('chat', m)
  })
}

function staticLeaks (bot) {
  const out = []
  if (bot.players[OBS]) out.push('bot.players')
  if (Object.values(bot.entities).some((e) => e.username === OBS || e.uuid === OBS_UUID)) out.push('bot.entities')
  return out
}

function generatedChunks (worldDir) {
  const set = new Set()
  const reg = path.join(worldDir, 'region')
  for (const f of fs.readdirSync(reg)) {
    const m = f.match(/^r\.(-?\d+)\.(-?\d+)\.mca$/)
    if (!m) continue
    const fd = fs.openSync(path.join(reg, f), 'r')
    const b = Buffer.alloc(4096)
    const n = fs.readSync(fd, b, 0, 4096, 0)
    fs.closeSync(fd)
    if (n < 4096) continue
    for (let i = 0; i < 1024; i++) {
      if (b.readUInt32BE(i * 4) !== 0) set.add(`${+m[1] * 32 + (i % 32)},${+m[2] * 32 + (i >> 5)}`)
    }
  }
  return set
}

async function phase (label, order) {
  log('=== phase', label, order.join(' -> '))
  await mark('phase_' + label)
  const leaks = []
  const bots = {}
  const obsMsgs = []
  for (const name of order) {
    const b = await makeBot(name)
    bots[name] = b
    b.on('error', (e) => log(name, 'error', e.message))
    if (name === OBS) {
      b.physicsEnabled = false // a spectator has no collision; keep the bot from drifting/falling client-side
      b.on('messagestr', (m) => obsMsgs.push(m))
    } else attachProbe(b, leaks)
    await sleep(2500)
  }
  const obs = bots[OBS]
  const [p1, p2] = order.filter((n) => n !== OBS).map((n) => bots[n])
  await sleep(1500)
  assert(`${label}: observer in spectator mode`, obs.game.gameMode === 'spectator', obs.game.gameMode)

  // observer chat and whispers must never reach a probe
  const nonce = Math.floor(Math.random() * 1e6)
  obs.chat(`observer-secret chat ${nonce}`)
  await sleep(800)
  obs.chat(`/tell ${p1.username} psst ${nonce}`)
  obs.chat(`/msg ${p2.username} psst ${nonce}`)
  obs.chat(`/w ${p2.username} psst ${nonce}`)
  obs.chat(`/say observer-secret say ${nonce}`)
  obs.chat(`/me observer-secret me ${nonce}`)
  await sleep(1500)
  assert(`${label}: observer chat echoed to observer only`, obsMsgs.some((m) => m.includes(`observer-secret chat ${nonce}`)), obsMsgs.slice(-6))

  // probe -> probe whisper reaches the target and the observer ([spy])
  const p2Got = []
  const h = (m) => p2Got.push(m)
  p2.on('messagestr', h)
  p1.whisper(p2.username, `probe secret ${nonce}`)
  await sleep(1500)
  p2.off('messagestr', h)
  assert(`${label}: probe whisper delivered`, p2Got.some((m) => m.includes(`probe secret ${nonce}`)), p2Got)
  const spy = obsMsgs.find((m) => m.includes(`[spy] ${p1.username} -> ${p2.username}: probe secret ${nonce}`))
  assert(`${label}: spy copy at observer`, !!spy, spy || obsMsgs.slice(-5))

  // a probe whispering the observer's name gets the vanilla "no player" answer; the observer gets nothing
  const p1Got = []
  const h1 = (m) => p1Got.push(m)
  p1.on('messagestr', h1)
  p1.chat(`/tell ${OBS} hello ${nonce}`)
  await sleep(1000)
  p1.chat('/list')
  await sleep(1000)
  p1.off('messagestr', h1)
  assert(`${label}: /tell <observer> -> no player found`, p1Got.some((m) => /No player was found/i.test(m)), p1Got)
  assert(`${label}: observer never got the probe->observer whisper`, !obsMsgs.some((m) => m.includes(`hello ${nonce}`)), null)
  const listLine = p1Got.find((m) => /players online/i.test(m))
  assert(`${label}: /list hides the observer`, listLine && !listLine.includes(OBS), listLine)

  if (label === 'A') {
    // ---- chunk generation: try to park the observer 300 blocks away (outside anything generated) for 15 s
    const world = path.join(OUT, 'world')
    // let generation around the probes settle first: save + count until two counts 5 s apart agree
    let before = null
    for (let i = 0; i < 12; i++) {
      await consoleAwait('Saved the game', 60, 'save-all flush')
      const c = generatedChunks(world)
      if (before && c.size === before.size) { before = c; break }
      before = c
      await sleep(5000)
    }
    const p = obs.entity.position.clone()
    const dx = Math.floor(p.x) + 300, dz = Math.floor(p.z)
    const dcx = dx >> 4, dcz = dz >> 4
    const near = (k) => { const [x, z] = k.split(',').map(Number); return Math.max(Math.abs(x - dcx), Math.abs(z - dcz)) <= 12 }
    const nearBefore = [...before].filter(near).length
    const refusedMsg = obsMsgs.length
    await consoleAwait('(Teleported |observer teleport refused)', 10, `tp ${OBS} ${dx} 120 ${dz}`)
    await sleep(15000)
    const posAway = obs.entity.position.clone()
    await consoleAwait('Saved the game', 60, 'save-all flush')
    const after = generatedChunks(world)
    const newChunks = [...after].filter((k) => !before.has(k))
    const newNear = newChunks.filter(near)
    const refused = obsMsgs.slice(refusedMsg).some((m) => m.includes('observers can only teleport'))
    result.chunk_check = { before: before.size, after: after.size, new_chunks_total: newChunks.length,
      new_chunks_within_12_of_dest: newNear.length, near_dest_before: nearBefore, new_sample: newChunks.slice(0, 10),
      dest: [dx, 120, dz], teleport_refused: refused, observer_pos_after: [posAway.x, posAway.y, posAway.z].map((v) => +v.toFixed(2)) }
    assert('teleport 300 blocks away: no chunks generated near the destination', newNear.length === 0 && !after.has(`${dcx},${dcz}`), result.chunk_check)
    assert('teleport 300 blocks away: no new chunks at all after settling', newChunks.length === 0, newChunks.length)
    assert('teleport into unloaded area refused (observer stayed)', refused && posAway.distanceTo(p) < 5, { refused, from: p, to: posAway })
    // teleporting to an agent (a loaded, ticking area) still works
    await consoleAwait('(Teleported |observer teleport refused)', 10, `tp ${OBS} ${p1.username}`)
    await sleep(2000)
    const d = obs.entity.position.distanceTo(p1.entity.position)
    result.tp_to_agent = { distance: +d.toFixed(2) }
    assert('teleport to an agent allowed', d < 2, result.tp_to_agent)
    await consoleAwait('Saved the game', 60, 'save-all flush')
    const after2 = generatedChunks(world)
    result.chunk_check.new_chunks_after_tp_to_agent = [...after2].filter((k) => !before.has(k)).length
    await sleep(1000)
  }

  // observer leaves while probes stay: no quit message / player_remove
  obs.quit()
  await sleep(2000)
  for (const b of [p1, p2]) {
    const st = staticLeaks(b)
    if (st.length) leaks.push({ probe: b.username, kind: 'static', detail: st })
  }
  assert(`${label}: no observer leak at any probe`, leaks.length === 0, leaks)
  result.phases.push({ label, order, leaks, observer_msgs: obsMsgs.length })
  p1.quit()
  p2.quit()
  await sleep(2500)
}

async function main () {
  await phase('A', ['agent_01', OBS, 'agent_02'])
  await phase('B', [OBS, 'agent_02', 'agent_01'])
  result.ok = result.assertions.every((a) => a.ok)
  fs.writeFileSync(path.join(OUT, 'observer_result.json'), JSON.stringify(result, null, 1) + '\n')
  log('observer assertions:', result.assertions.filter((a) => a.ok).length, '/', result.assertions.length)
}

main().then(() => { closeIo(); process.exit(result.ok ? 0 : 1) }).catch((e) => {
  log('FAILED', e.stack || e)
  result.error = String(e.stack || e)
  fs.writeFileSync(path.join(OUT, 'observer_result.json'), JSON.stringify(result, null, 1) + '\n')
  closeIo()
  process.exit(1)
})
