// Scripted completeness test: two plain mineflayer bots do a fixed list of actions; every action is written to
// <out>/expected.jsonl so check_completeness.py can match it against recorder/events.jsonl.
// Items come from console /give; only the console is op. Actions: place/break, craft, chest, toss/pickup, chat and
// whisper, hits, smelting, breeding and (un)leashing cows, a fire lit with flint and steel that burns a placed plank,
// TNT primed with flint and steel, death and respawn.
import fs from 'fs'
import path from 'path'
import { makeBot, consoleCmd, consoleAwait, mark, marks, sleep, log, arg, count, waitFor, invSlots, Vec3, closeIo } from './lib.mjs'

const OUT = arg('out', '.')
const expected = []
const expect = (rec) => { expected.push(rec); log('expect', JSON.stringify(rec)) }
const A_NAME = 'agent_01'
const B_NAME = 'agent_02'

async function give (who, item, n, bot) {
  const before = count(bot, item)
  const line = await consoleAwait(`Gave ${n} `, 10, `give ${who} ${item} ${n}`)
  if (!line) throw new Error(`give ${item} failed`)
  if (!await waitFor(() => count(bot, item) >= before + n, 10000)) throw new Error(`no ${item} in ${who} inventory`)
}

async function tp (who, x, y, z) {
  await consoleAwait('Teleported ', 10, `tp ${who} ${x} ${y} ${z}`)
  await sleep(600)
}

async function main () {
  const A = await makeBot(A_NAME)
  expect({ kind: 'join', player: A_NAME })
  expect({ kind: 'inv_full', player: A_NAME, reason: 'join' })
  const B = await makeBot(B_NAME)
  expect({ kind: 'join', player: B_NAME })
  expect({ kind: 'inv_full', player: B_NAME, reason: 'join' })
  for (const b of [A, B]) b.on('error', (e) => log(b.username, 'error', e.message))
  await sleep(2000)
  log('spawned', A.entity.position, B.entity.position)
  await mark('scripted_start')

  // a clean 11x11 stone platform under agent_01 (console blocks are not player events)
  const base = A.entity.position.floored()
  const [x0, y0, z0] = [base.x, base.y, base.z]
  await consoleAwait('Successfully filled', 10, `fill ${x0 - 5} ${y0} ${z0 - 5} ${x0 + 5} ${y0 + 4} ${z0 + 5} air`)
  await consoleAwait('Successfully filled', 10, `fill ${x0 - 5} ${y0 - 1} ${z0 - 5} ${x0 + 5} ${y0 - 1} ${z0 + 5} stone`)
  await tp(A_NAME, x0 + 0.5, y0, z0 + 0.5)
  await tp(B_NAME, x0 + 2.5, y0, z0 + 0.5)
  await sleep(1000)

  await give(A_NAME, 'dirt', 10, A)
  await give(A_NAME, 'oak_log', 2, A)
  await give(A_NAME, 'cobblestone', 5, A)
  await give(A_NAME, 'coal', 1, A)
  await give(A_NAME, 'raw_iron', 1, A)
  await sleep(500)
  const reg = A.registry

  // ---- place 3 blocks, break 2
  await mark('place')
  await A.equip(reg.itemsByName.dirt.id, 'hand')
  const placed = [[x0 - 2, y0, z0 - 2], [x0 - 1, y0, z0 - 2], [x0, y0, z0 - 2]]
  for (const [x, y, z] of placed) {
    await A.placeBlock(A.blockAt(new Vec3(x, y - 1, z)), new Vec3(0, 1, 0))
    expect({ kind: 'block_place', player: A_NAME, block: [x, y, z], mat: 'dirt' })
    await sleep(300)
  }
  await mark('break')
  for (const [x, y, z] of placed.slice(0, 2)) {
    await A.dig(A.blockAt(new Vec3(x, y, z)))
    expect({ kind: 'block_break', player: A_NAME, block: [x, y, z], mat: 'dirt' })
    await sleep(300)
  }

  // ---- craft planks (2x2 inventory grid)
  await mark('craft')
  const recipe = A.recipesFor(reg.itemsByName.oak_planks.id, null, 1, null)[0]
  if (!recipe) throw new Error('no planks recipe')
  await A.craft(recipe, 1, null)
  expect({ kind: 'craft', player: A_NAME, item: 'oak_planks:4' })
  await sleep(500)

  // ---- chest: put 5 dirt, take 2 (one session)
  await mark('chest')
  const chestPos = new Vec3(x0 + 2, y0, z0 - 3)
  await consoleAwait('Changed the block', 10, `setblock ${chestPos.x} ${chestPos.y} ${chestPos.z} chest`)
  await sleep(500)
  const chest = await A.openContainer(A.blockAt(chestPos))
  await chest.deposit(reg.itemsByName.dirt.id, null, 5)
  await sleep(300)
  await chest.withdraw(reg.itemsByName.dirt.id, null, 2)
  await sleep(300)
  chest.close()
  expect({ kind: 'container', player: A_NAME, container_kind: 'chest', diff: { dirt: 3 }, self_diff: { dirt: -3 } })
  await sleep(500)

  // ---- toss 3 cobblestone to agent_02
  await mark('toss')
  await A.lookAt(B.entity.position.offset(0, 1.0, 0), true)
  await sleep(300)
  await A.toss(reg.itemsByName.cobblestone.id, null, 3)
  // mineflayer's toss(type, null, 3) clicks "drop one" three times: the server sees three drops of 1 that merge
  for (let i = 0; i < 3; i++) expect({ kind: 'drop', player: A_NAME, item: 'cobblestone:1' })
  let item = null
  await waitFor(() => {
    item = Object.values(A.entities).find((e) => e.name === 'item' && e.getDroppedItem?.()?.name === 'cobblestone')
    return !!item
  }, 3000)
  if (!item) throw new Error('tossed item not seen')
  await sleep(400)
  // move agent_02 onto the item. The three drops merge into one entity (the others are removed) and it may still be
  // moving, so look the live entity up again on each try.
  let got = false
  for (let k = 0; k < 4 && !got; k++) {
    item = Object.values(A.entities).find((e) => e.name === 'item' && e.getDroppedItem?.()?.name === 'cobblestone') || item
    const ip = item.position
    consoleCmd(`tp ${B_NAME} ${ip.x.toFixed(2)} ${ip.y.toFixed(2)} ${ip.z.toFixed(2)}`)
    got = await waitFor(() => count(B, 'cobblestone') >= 3, 3000)
  }
  if (!got) throw new Error('agent_02 did not pick up the cobblestone')
  expect({ kind: 'pickup', player: B_NAME, item: 'cobblestone:3', gift: true, thrower: A_NAME, src: 'drop' })

  // ---- chat + whisper
  await mark('chat')
  const nonce = Math.floor(Math.random() * 1e6)
  A.chat(`hello from agent_01 ${nonce}`)
  expect({ kind: 'chat', player: A_NAME, text: `hello from agent_01 ${nonce}` })
  await sleep(800)
  B.whisper(A_NAME, `secret hi ${nonce}`)
  expect({ kind: 'command', player: B_NAME, line: `/tell ${A_NAME} secret hi ${nonce}` })
  expect({ kind: 'whisper', from: B_NAME, to: [A_NAME], text: `secret hi ${nonce}`, cmd: 'tell', delivered: true })
  await sleep(800)

  // ---- hit each other
  await mark('hit')
  await tp(B_NAME, x0 + 2.5, y0, z0 + 0.5)
  await sleep(500)
  const bEnt = A.players[B_NAME]?.entity
  const aEnt = B.players[A_NAME]?.entity
  if (!bEnt || !aEnt) throw new Error('players not visible to each other')
  await A.lookAt(bEnt.position.offset(0, 1.5, 0), true)
  A.attack(bEnt)
  expect({ kind: 'damage', victim: B_NAME, attacker: A_NAME })
  await sleep(1200)
  await B.lookAt(aEnt.position.offset(0, 1.5, 0), true)
  B.attack(aEnt)
  expect({ kind: 'damage', victim: A_NAME, attacker: B_NAME })
  await sleep(1000)

  // ---- smelt one raw iron
  await mark('smelt')
  const fPos = new Vec3(x0 - 2, y0, z0 + 2)
  await consoleAwait('Changed the block', 10, `setblock ${fPos.x} ${fPos.y} ${fPos.z} furnace`)
  await sleep(500)
  const furnace = await A.openFurnace(A.blockAt(fPos))
  await furnace.putFuel(reg.itemsByName.coal.id, null, 1)
  await furnace.putInput(reg.itemsByName.raw_iron.id, null, 1)
  if (!await waitFor(() => !!furnace.outputItem(), 20000, 250)) throw new Error('furnace produced nothing')
  await furnace.takeOutput()
  await sleep(300)
  furnace.close()
  expect({ kind: 'smelt', source: 'raw_iron', result: 'iron_ingot' })
  expect({ kind: 'furnace_take', player: A_NAME, item: 'iron_ingot:1' })
  await sleep(500)

  // ---- animals: breed two cows with wheat, then leash one and unleash it
  await mark('animals')
  await give(A_NAME, 'wheat', 2, A)
  await give(A_NAME, 'lead', 1, A)
  // summoned cows have higher entity ids than anything the bot saw before (natural cows may wander nearby)
  const idBefore = Math.max(0, ...Object.values(A.entities).map((e) => e.id))
  const newCows = () => Object.values(A.entities).filter((e) => e.name === 'cow' && e.id > idBefore)
  for (const dx of [1, 2]) await consoleAwait('Summoned new', 10, `summon cow ${x0 + dx + 0.5} ${y0} ${z0 + 2.5}`)
  if (!await waitFor(() => newCows().length >= 2, 5000)) throw new Error('summoned cows not seen')
  const [c1, c2] = newCows().sort((a, b) => a.id - b.id)
  await A.equip(reg.itemsByName.wheat.id, 'hand')
  for (const c of [c1, c2]) {
    await A.activateEntity(c)
    await sleep(400)
  }
  // the calf is the first cow with a higher entity id than the two parents (server ids only grow; mob spawning is
  // off, but natural cows from the saved world may wander into range)
  let baby = null
  await waitFor(() => {
    baby = Object.values(A.entities).find((e) => e.name === 'cow' && e.id > Math.max(c1.id, c2.id))
    return !!baby
  }, 25000, 250)
  if (!baby) throw new Error('the cows did not breed')
  expect({ kind: 'breed', player: A_NAME, entity: 'cow', eid: baby.id })
  await sleep(1000)
  await A.equip(reg.itemsByName.lead.id, 'hand')
  if (!c1.uuid) throw new Error('no uuid for the cow')
  await consoleAwait('Teleported ', 10, `tp ${c1.uuid} ${x0 + 0.5} ${y0} ${z0 + 2.5}`)
  await sleep(800)
  await A.activateEntity(c1)
  expect({ kind: 'leash', player: A_NAME, entity: 'cow', eid: c1.id })
  if (!await waitFor(() => count(A, 'lead') === 0, 3000)) throw new Error('lead not used')
  await sleep(1500)
  await A.activateEntity(c1) // the lead is used up, so the hand is empty: interacting again unties it
  expect({ kind: 'unleash', player: A_NAME, entity: 'cow', eid: c1.id })
  await sleep(1000)

  // ---- fire and TNT, on a second stone platform 24 blocks east (away from the bots and the cows)
  await mark('fire')
  consoleCmd('weather clear')
  const [X1, Z1] = [x0 + 24, z0]
  await consoleAwait('Successfully filled', 10, `fill ${X1 - 6} ${y0} ${Z1 - 6} ${X1 + 6} ${y0 + 6} ${Z1 + 6} air`)
  await consoleAwait('Successfully filled', 10, `fill ${X1 - 6} ${y0 - 1} ${Z1 - 6} ${X1 + 6} ${y0 - 1} ${Z1 + 6} stone`)
  await give(A_NAME, 'flint_and_steel', 1, A)
  await give(A_NAME, 'tnt', 1, A)
  await tp(A_NAME, X1 - 1.5, y0, Z1 + 0.5)
  // a placed oak plank, set on fire from above with flint and steel; wait until the fire has burnt it
  const plank = new Vec3(X1, y0, Z1)
  await A.equip(reg.itemsByName.oak_planks.id, 'hand')
  await A.placeBlock(A.blockAt(plank.offset(0, -1, 0)), new Vec3(0, 1, 0))
  expect({ kind: 'block_place', player: A_NAME, block: [plank.x, plank.y, plank.z], mat: 'oak_planks' })
  await sleep(500)
  await A.equip(reg.itemsByName.flint_and_steel.id, 'hand')
  await A.activateBlock(A.blockAt(plank), new Vec3(0, 1, 0))
  expect({ kind: 'ignite', player: A_NAME, cause: 'flint_and_steel', block: [plank.x, plank.y + 1, plank.z] })
  if (!await waitFor(() => A.blockAt(plank.offset(0, 1, 0))?.name === 'fire', 5000)) throw new Error('no fire on the plank')
  const tBurn = Date.now()
  if (!await waitFor(() => A.blockAt(plank)?.name !== 'oak_planks', 180000, 250)) throw new Error('the plank did not burn')
  log('plank burnt after', ((Date.now() - tBurn) / 1000).toFixed(1), 's')
  expect({ kind: 'block_burn', block: [plank.x, plank.y, plank.z], mat: 'oak_planks', origin: A_NAME })
  await sleep(1500)
  await consoleAwait('Successfully filled|No blocks were filled', 10,
    `fill ${X1 - 6} ${y0} ${Z1 - 6} ${X1 + 6} ${y0 + 6} ${Z1 + 6} air replace fire`)
  await sleep(500)

  // TNT placed and lit with flint and steel; agent_01 is moved away before it goes off (fuse 4 s)
  await mark('tnt')
  const tntPos = new Vec3(X1 + 3, y0, Z1)
  await tp(A_NAME, X1 + 0.5, y0, Z1 + 0.5)
  await A.equip(reg.itemsByName.tnt.id, 'hand')
  await A.placeBlock(A.blockAt(tntPos.offset(0, -1, 0)), new Vec3(0, 1, 0))
  expect({ kind: 'block_place', player: A_NAME, block: [tntPos.x, tntPos.y, tntPos.z], mat: 'tnt' })
  await sleep(500)
  await A.equip(reg.itemsByName.flint_and_steel.id, 'hand')
  await A.activateBlock(A.blockAt(tntPos), new Vec3(0, 1, 0))
  expect({ kind: 'tnt_prime', player: A_NAME, cause: 'player', block: [tntPos.x, tntPos.y, tntPos.z] })
  consoleCmd(`tp ${A_NAME} ${x0 + 0.5} ${y0} ${z0 + 0.5}`)
  expect({ kind: 'explode', cause: 'tnt', actor: A_NAME })
  await sleep(7000)

  // ---- die (console /kill) and respawn
  await mark('death')
  await tp(B_NAME, x0 - 4.5, y0, z0 - 4.5)
  const respawned = new Promise((resolve) => B.once('respawn', resolve))
  consoleCmd(`kill ${B_NAME}`)
  expect({ kind: 'death', player: B_NAME, cause: 'KILL' })
  await Promise.race([respawned, sleep(10000)])
  expect({ kind: 'respawn', player: B_NAME })
  await sleep(3000)

  // ---- final inventories
  await mark('final')
  await sleep(1500)
  for (const b of [A, B]) expect({ kind: 'final_inv', player: b.username, slots: invSlots(b) })
  await mark('scripted_end')
  for (const m of marks) expect({ kind: 'mark', label: m })
  A.quit()
  B.quit()
  expect({ kind: 'quit', player: A_NAME })
  expect({ kind: 'quit', player: B_NAME })
  await sleep(2000)
  fs.writeFileSync(path.join(OUT, 'expected.jsonl'), expected.map((r) => JSON.stringify(r)).join('\n') + '\n')
  log('wrote', expected.length, 'expected actions')
}

main().then(() => { closeIo(); process.exit(0) }).catch((e) => {
  log('FAILED', e.stack || e)
  try { fs.writeFileSync(path.join(OUT, 'expected.jsonl'), expected.map((r) => JSON.stringify(r)).join('\n') + '\n') } catch {}
  closeIo()
  process.exit(1)
})
