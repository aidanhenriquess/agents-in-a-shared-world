// Shared helpers for the McRec live tests: harness protocol (stdout/stdin), mineflayer from mindcraft-ce/node_modules.
import { createRequire } from 'module'
import path from 'path'
import readline from 'readline'
import crypto from 'crypto'

const BENCH = process.env.MCREC_BENCH || path.resolve(path.dirname(new URL(import.meta.url).pathname), '..', '..')
export const require = createRequire(path.join(BENCH, 'mindcraft-ce', 'package.json'))
export const mineflayer = require('mineflayer')
export const { Vec3 } = require('vec3')

export const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
export function log (...a) { process.stdout.write(a.join(' ') + '\n') }

export function arg (name, dflt) {
  const i = process.argv.indexOf('--' + name)
  return i >= 0 ? process.argv[i + 1] : dflt
}

// ---- harness protocol
const waiters = new Map()
let rid = 0
const rl = readline.createInterface({ input: process.stdin })
rl.on('line', (line) => {
  const m = line.match(/^@(ok|timeout) (\d+)(?: (.*))?$/)
  if (!m) return
  const w = waiters.get(m[2])
  if (!w) return
  waiters.delete(m[2])
  w(m[1] === 'ok' ? (m[3] ?? '') : null)
})
export function consoleCmd (cmd) { process.stdout.write('@console ' + cmd + '\n') }
/** Register a wait for a console line (only lines printed after this call count), then run cmd. */
export function consoleAwait (regex, timeoutS, cmd) {
  const id = String(++rid)
  const p = new Promise((resolve) => waiters.set(id, resolve))
  process.stdout.write(`@await ${id} ${timeoutS} ${regex}\n`)
  if (cmd) setTimeout(() => consoleCmd(cmd), 150)
  return p
}
export const marks = []
export async function mark (label, data) {
  const line = await consoleAwait('MARK ' + label, 5, `mcrec mark ${label}${data ? ' ' + JSON.stringify(data) : ''}`)
  if (line === null) throw new Error(`mcrec mark ${label} was not confirmed by the server`)
  marks.push(label)
}
export function closeIo () { rl.close() }

// ---- bots
export function makeBot (username, extra = {}) {
  return new Promise((resolve, reject) => {
    const bot = mineflayer.createBot({
      host: '127.0.0.1', port: 25565, username, version: '1.21.11', auth: 'offline',
      checkTimeoutInterval: 300000, ...extra
    })
    const t = setTimeout(() => reject(new Error('spawn timeout ' + username)), 60000)
    bot.once('spawn', () => { clearTimeout(t); resolve(bot) })
    bot.once('kicked', (r) => { clearTimeout(t); reject(new Error(username + ' kicked: ' + JSON.stringify(r))) })
    bot.once('error', (e) => { clearTimeout(t); reject(e) })
  })
}

export function count (bot, name) {
  return bot.inventory.items().filter((i) => i.name === name).reduce((s, i) => s + i.count, 0)
}

export async function waitFor (fn, timeoutMs = 10000, step = 100) {
  const t0 = Date.now()
  while (Date.now() - t0 < timeoutMs) {
    if (await fn()) return true
    await sleep(step)
  }
  return false
}

export function invSlots (bot) {
  const out = {}
  bot.inventory.slots.forEach((it, i) => { if (it && i >= 5 && i <= 45) out[i] = `${it.name}:${it.count}` })
  return out
}

/** Offline-mode UUID (v3 of "OfflinePlayer:<name>"), as the server computes it. */
export function offlineUuid (name) {
  const h = crypto.createHash('md5').update('OfflinePlayer:' + name).digest()
  h[6] = (h[6] & 0x0f) | 0x30
  h[8] = (h[8] & 0x3f) | 0x80
  const x = h.toString('hex')
  return `${x.slice(0, 8)}-${x.slice(8, 12)}-${x.slice(12, 16)}-${x.slice(16, 20)}-${x.slice(20)}`
}
