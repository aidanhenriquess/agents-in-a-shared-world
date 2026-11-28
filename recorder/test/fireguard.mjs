// Fire flood-guard test (run with record.fire_max_per_s = 0): a 5x3x5 block of oak planks set alight by the console
// burns for about a minute (natural fire: no player origin, so every record is only counted in fire_dropped), while
// agent_01 lights a plank of its own with flint and steel (player origin: must always be written).
// Writes <out>/expected.json for harness.py's fireguard checks.
import fs from 'fs'
import path from 'path'
import { makeBot, consoleCmd, consoleAwait, mark, sleep, log, arg, count, waitFor, Vec3, closeIo } from './lib.mjs'

const OUT = arg('out', '.')
const NAME = 'agent_01'

async function give (item, n, bot) {
  const before = count(bot, item)
  const line = await consoleAwait(`Gave ${n} `, 10, `give ${NAME} ${item} ${n}`)
  if (!line || !await waitFor(() => count(bot, item) >= before + n, 10000)) throw new Error(`give ${item} failed`)
}

async function main () {
  const A = await makeBot(NAME)
  A.on('error', (e) => log('error', e.message))
  await sleep(2000)
  await mark('fireguard_start')
  consoleCmd('weather clear')
  const base = A.entity.position.floored()
  const [x0, y0, z0] = [base.x, base.y, base.z]
  await consoleAwait('Successfully filled', 10, `fill ${x0 - 5} ${y0} ${z0 - 5} ${x0 + 19} ${y0 + 6} ${z0 + 5} air`)
  await consoleAwait('Successfully filled', 10, `fill ${x0 - 5} ${y0 - 1} ${z0 - 5} ${x0 + 19} ${y0 - 1} ${z0 + 5} stone`)
  await consoleAwait('Teleported ', 10, `tp ${NAME} ${x0 + 0.5} ${y0} ${z0 + 0.5}`)
  await sleep(800)
  // natural fire, 12+ blocks away from the bot: console blocks and a console-placed fire are no player's
  const pile = [x0 + 12, y0, z0 - 2, x0 + 16, y0 + 2, z0 + 2]
  await consoleAwait('Successfully filled', 10, `fill ${pile.join(' ')} oak_planks`)
  await consoleAwait('Changed the block', 10, `setblock ${x0 + 14} ${y0 + 3} ${z0} fire`)
  const tFire = Date.now()
  // the bot's own fire
  await give('oak_planks', 1, A)
  await give('flint_and_steel', 1, A)
  const plank = new Vec3(x0 - 2, y0, z0)
  await A.equip(A.registry.itemsByName.oak_planks.id, 'hand')
  await A.placeBlock(A.blockAt(plank.offset(0, -1, 0)), new Vec3(0, 1, 0))
  await sleep(400)
  await A.equip(A.registry.itemsByName.flint_and_steel.id, 'hand')
  await A.activateBlock(A.blockAt(plank), new Vec3(0, 1, 0))
  if (!await waitFor(() => A.blockAt(plank)?.name !== 'oak_planks', 150000, 250)) throw new Error('the plank did not burn')
  log('player plank burnt after', ((Date.now() - tFire) / 1000).toFixed(1), 's')
  const left = 60000 - (Date.now() - tFire)
  if (left > 0) await sleep(left)
  await consoleAwait('Successfully filled|No blocks were filled', 10,
    `fill ${x0 - 5} ${y0} ${z0 - 5} ${x0 + 19} ${y0 + 6} ${z0 + 5} air replace fire`)
  await sleep(12000) // one more 10 s summary window
  await mark('fireguard_end')
  const exp = { player: NAME, plank: [plank.x, plank.y, plank.z], fire: [plank.x, plank.y + 1, plank.z], pile }
  fs.writeFileSync(path.join(OUT, 'expected.json'), JSON.stringify(exp) + '\n')
  A.quit()
  await sleep(1500)
}

main().then(() => { closeIo(); process.exit(0) }).catch((e) => {
  log('FAILED', e.stack || e)
  closeIo()
  process.exit(1)
})
