// Shared helpers for the crafting-bug reproductions (scratch only).
import fs from 'fs';
import path from 'path';
import { createRequire } from 'module';

export const SERVER = '<SCRATCH>/opt/crafting-bug/server';
export const PORT = 25640;
export const CONSOLE = path.join(SERVER, 'console_in.txt');
export const LOG = path.join(SERVER, 'server_out.log');
export const sleep = ms => new Promise(r => setTimeout(r, ms));

export function con(cmd) { fs.appendFileSync(CONSOLE, cmd + '\n'); }
export async function conAll(cmds, gap = 120) { for (const c of cmds) { con(c); await sleep(gap); } }

// Server-side truth: "data get entity <name> Inventory" -> {item: count}
export async function serverInv(name, wait = 600) {
    const before = fs.statSync(LOG).size;
    con(`data get entity ${name} Inventory`);
    const t0 = Date.now();
    while (Date.now() - t0 < 4000) {
        await sleep(100);
        const size = fs.statSync(LOG).size;
        if (size <= before) continue;
        const fd = fs.openSync(LOG, 'r');
        const buf = Buffer.alloc(size - before);
        fs.readSync(fd, buf, 0, buf.length, before);
        fs.closeSync(fd);
        const text = buf.toString('utf8').replace(/\x1b\[[0-9;]*m/g, '');
        const line = text.split('\n').find(l => l.includes(`${name} has the following entity data`));
        if (!line) continue;
        const counts = {};
        const re = /\{([^{}]*)\}/g; let m;
        const body = line.slice(line.indexOf('data:') + 5);
        while ((m = re.exec(body))) {
            const id = /id: "minecraft:([a-z0-9_]+)"/.exec(m[1]);
            const c = /count: (\d+)/.exec(m[1]);
            if (id) counts[id[1]] = (counts[id[1]] || 0) + (c ? parseInt(c[1]) : 1);
        }
        return counts;
    }
    return { __error: 'no data line' };
}

export function clientInv(bot) {
    const counts = {};
    for (const i of bot.inventory.items()) counts[i.name] = (counts[i.name] || 0) + i.count;
    return counts;
}

export function diffInv(a, b) {
    const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
    const d = {};
    for (const k of keys) if ((a[k] || 0) !== (b[k] || 0)) d[k] = [a[k] || 0, b[k] || 0];
    return d;
}

export function logTail(fromSize) {
    const size = fs.statSync(LOG).size;
    const fd = fs.openSync(LOG, 'r');
    const buf = Buffer.alloc(size - fromSize);
    fs.readSync(fd, buf, 0, buf.length, fromSize);
    fs.closeSync(fd);
    return buf.toString('utf8');
}
export function logSize() { return fs.statSync(LOG).size; }

export function mcRequire(mcDir) { return createRequire(path.join(mcDir, 'package.json')); }

export function waitSpawn(bot, label) {
    return new Promise((resolve, reject) => {
        const t = setTimeout(() => reject(new Error(label + ' spawn timeout')), 30000);
        bot.once('spawn', () => { clearTimeout(t); resolve(); });
        bot.once('error', e => { clearTimeout(t); reject(e); });
        bot.once('kicked', r => { clearTimeout(t); reject(new Error('kicked ' + JSON.stringify(r))); });
    });
}

export async function withTimeout(p, ms) {
    let t; const to = new Promise(r => { t = setTimeout(() => r({ __timeout: true }), ms); });
    const v = await Promise.race([p, to]); clearTimeout(t); return v;
}

// Packet trace for window traffic (debug)
export function tracePackets(bot, sink) {
    const t0 = Date.now();
    const rec = (dir, name, data) => sink.push(`${String(Date.now() - t0).padStart(6)} ${dir} ${name} ${data}`);
    const short = it => it && it.itemCount ? `${it.itemId}x${it.itemCount}` : (it && it.present ? `${it.itemId}x${it.itemCount}` : '-');
    bot._client.on('open_window', p => rec('<', 'open_window', `id=${p.windowId} type=${p.inventoryType}`));
    bot._client.on('close_window', p => rec('<', 'close_window', `id=${p.windowId}`));
    bot._client.on('window_items', p => rec('<', 'window_items', `id=${p.windowId} state=${p.stateId} n=${p.items.length} carried=${short(p.carriedItem)} first10=${p.items.slice(0, 10).map(short).join(',')}`));
    bot._client.on('set_slot', p => rec('<', 'set_slot', `id=${p.windowId} state=${p.stateId} slot=${p.slot} item=${short(p.item)}`));
    bot._client.on('set_player_inventory', p => rec('<', 'set_player_inventory', `slot=${p.slotId} item=${short(p.contents)}`));
    bot._client.on('set_cursor_item', p => rec('<', 'set_cursor_item', `item=${short(p.contents)}`));
    const origWrite = bot._client.write.bind(bot._client);
    bot._client.write = (name, params) => {
        if (['window_click', 'close_window', 'block_place', 'use_item', 'craft_recipe_request'].includes(name)) {
            if (name === 'window_click') rec('>', name, `id=${params.windowId} state=${params.stateId} slot=${params.slot} btn=${params.mouseButton} mode=${params.mode} changed=${(params.changedSlots || []).length} cursor=${params.cursorItem ? (params.cursorItem.itemId ?? JSON.stringify(params.cursorItem).slice(0, 60)) : '-'}`);
            else rec('>', name, JSON.stringify(params).slice(0, 160));
        }
        return origWrite(name, params);
    };
}
