// Tick-cost load: N plain bots random-walk (and chat now and then) for --seconds; the harness then reads the
// recorder's own `stats` records (listener ns per family, ticks, tps, mspt) for the marked window.
import { makeBot, mark, sleep, log, arg, closeIo } from './lib.mjs'

const N = Number(arg('bots', '4'))
const SECONDS = Number(arg('seconds', '120'))

async function walker (bot, until) {
  let k = 0
  while (Date.now() < until) {
    const yaw = Math.random() * Math.PI * 2
    await bot.look(yaw, 0, true)
    bot.setControlState('forward', true)
    bot.setControlState('sprint', Math.random() < 0.5)
    bot.setControlState('jump', Math.random() < 0.3)
    await sleep(1500 + Math.random() * 2000)
    bot.clearControlStates()
    if (++k % 10 === 0) bot.chat(`walking ${k}`)
    await sleep(200)
  }
  bot.clearControlStates()
}

async function main () {
  const bots = []
  for (let i = 1; i <= N; i++) {
    const b = await makeBot(`agent_${String(i).padStart(2, '0')}`)
    b.on('error', (e) => log(b.username, 'error', e.message))
    bots.push(b)
    await sleep(1000)
  }
  await sleep(5000)
  await mark('moving_start', { bots: N, seconds: SECONDS })
  const until = Date.now() + SECONDS * 1000
  await Promise.all(bots.map((b) => walker(b, until)))
  await mark('moving_end')
  // let the next stats interval close inside the server before quitting
  await sleep(31000)
  for (const b of bots) b.quit()
  await sleep(1500)
}

main().then(() => { closeIo(); process.exit(0) }).catch((e) => { log('FAILED', e.stack || e); closeIo(); process.exit(1) })
