// Two plain mineflayer bots for the Flashback A/B test. Logs everything a client could notice (chat/system lines,
// titles, action bar, boss bars, scoreboards, teams, tab list, entities, packet types, command tree) to
// <out>/bots_observed.json. With --flashback 1 it drives `replay start/stop players` from the console like
// stage_w/run_world.py does (stop + start = one restart every --segment seconds).
import path from 'path'
import fs from 'fs'
import { pathToFileURL } from 'url'
const lib = await import(pathToFileURL(path.join(process.env.MCREC_BENCH, 'recorder', 'test', 'lib.mjs')).href)
const { makeBot, mark, sleep, log, arg, closeIo, consoleCmd, consoleAwait } = lib

const OUT = arg('out')
const SECONDS = Number(arg('seconds', '420'))
const SEGMENT = Number(arg('segment', '120'))
const FB = arg('flashback', '0') === '1'
const NAMES = ['agent_01', 'agent_02']

function observe (bot) {
  const o = { messages: [], titles: [], actionbar: [], bossbars: [], scoreboards: [], teams: [], tab_joined: [],
    tab_left: [], entities: {}, player_entities: [], packets: {}, commands_root: null, resource_packs: 0, kicked: null }
  bot._client.on('packet', (data, meta) => { o.packets[meta.name] = (o.packets[meta.name] || 0) + 1 })
  bot._client.on('declare_commands', (d) => {
    try {
      const root = d.nodes[d.rootIndex]
      o.commands_root = root.children.map((i) => d.nodes[i]?.extraNodeData?.name ?? String(i)).sort()
    } catch (e) { o.commands_root = ['parse error ' + e.message] }
  })
  bot._client.on('add_resource_pack', () => { o.resource_packs++ })
  bot.on('message', (m, pos) => o.messages.push({ t: Date.now(), pos, text: m.toString() }))
  bot.on('title', (text, type) => o.titles.push({ type, text: String(text) }))
  bot.on('actionBar', (m) => o.actionbar.push(m.toString()))
  bot.on('bossBarCreated', (b) => o.bossbars.push(String(b.title)))
  bot.on('scoreboardCreated', (s) => o.scoreboards.push(s.name))
  bot.on('teamCreated', (t) => o.teams.push(t.team))
  bot.on('playerJoined', (p) => o.tab_joined.push(p.username))
  bot.on('playerLeft', (p) => o.tab_left.push(p.username))
  bot.on('entitySpawn', (e) => {
    const k = e.type === 'player' ? 'player:' + e.username : `${e.type}:${e.name}`
    o.entities[k] = (o.entities[k] || 0) + 1
    if (e.type === 'player') o.player_entities.push(e.username)
  })
  bot.on('kicked', (r) => { o.kicked = String(r) })
  return o
}

// deterministic paths: agent_01 sprint-jumps in long straight legs (explores new chunks: the upper bound for replay
// size); agent_02 walks slowly in a small square (stays in loaded chunks: the lower bound)
async function walker (bot, idx, until) {
  let k = 0
  while (Date.now() < until) {
    const yaw = idx === 0 ? ((k % 4) * 0.35 + 0.2) : (k % 4) * Math.PI / 2
    await bot.look(yaw, 0, true)
    bot.setControlState('forward', true)
    bot.setControlState('sprint', idx === 0)
    bot.setControlState('jump', idx === 0)
    await sleep(idx === 0 ? 12000 : 2500)
    bot.clearControlStates()
    await sleep(300)
    k++
  }
  bot.clearControlStates()
}

async function fbCmd (action, name) {
  if (!FB) return
  if (action === 'stop') {
    const saved = consoleAwait(`Saved replay: .*${name}-`, 60, `replay stop players ${name}`)
    return saved
  }
  consoleCmd(`replay start players ${name}`)
}

async function main () {
  const bots = []
  const obs = {}
  for (const n of NAMES) {
    const b = await makeBot(n)
    obs[n] = observe(b)
    b.on('error', (e) => log(n, 'error', e.message))
    bots.push(b)
    await sleep(1000)
  }
  await sleep(5000)
  await mark('moving_start', { bots: bots.length, seconds: SECONDS, flashback: FB })
  const t0 = Date.now()
  const restarts = []
  for (const n of NAMES) await fbCmd('start', n)
  process.stdout.write('@phase recording_started\n')
  const until = t0 + SECONDS * 1000
  const walking = Promise.all(bots.map((b, i) => walker(b, i, until)))
  let seg = 1
  let heapDone = 0
  while (Date.now() < until) {
    await sleep(1000)
    // heap (full GC) 25 s before each restart, in both variants, so a GC pause and a restart never share a tick window
    if (heapDone < seg && Date.now() - t0 >= seg * SEGMENT * 1000 - 25000 && Date.now() < until - 45000) {
      process.stdout.write(`@heap before_restart_${seg}\n`)
      heapDone = seg
    }
    if (Date.now() - t0 >= seg * SEGMENT * 1000 && Date.now() < until - 20000) {
      const tr = Date.now()
      const done = []
      // stop, then start, as stage_w/run_world.py sends them (consoleAwait sends its command after 150 ms)
      for (const n of NAMES) { done.push(fbCmd('stop', n)); await sleep(600); await fbCmd('start', n) }
      const lines = await Promise.all(done)
      restarts.push({ seg, t_wall: tr / 1000, saved: lines })
      process.stdout.write(`@restart ${seg}\n`)
      seg++
    }
  }
  await walking
  process.stdout.write('@heap before_final_stop\n')
  await sleep(1500)
  const finals = []
  for (const n of NAMES) finals.push(fbCmd('stop', n))
  const finalLines = await Promise.all(finals)
  await mark('moving_end', { restarts: restarts.length })
  await sleep(3000)
  process.stdout.write('@heap after_final_stop\n')
  await sleep(5000)
  for (const n of NAMES) {
    obs[n].tab_final = Object.keys(bots[NAMES.indexOf(n)].players).sort()
    obs[n].entities_final = Object.values(bots[NAMES.indexOf(n)].entities).map((e) => e.type === 'player' ? 'player:' + e.username : `${e.type}:${e.name}`).sort()
  }
  fs.writeFileSync(path.join(OUT, 'bots_observed.json'), JSON.stringify({ flashback: FB, seconds: SECONDS, segment: SEGMENT,
    restarts, final_saved: finalLines, obs }, null, 1))
  await sleep(31000) // let the McRec stats interval close
  for (const b of bots) b.quit()
  await sleep(1500)
}

main().then(() => { closeIo(); process.exit(0) }).catch((e) => { log('FAILED', e.stack || e); closeIo(); process.exit(1) })
