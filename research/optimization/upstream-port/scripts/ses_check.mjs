// Checks that the corner fix installs after SES lockdown (the agent calls lockdown() in Coder before initBot).
import path from 'path'; import { pathToFileURL } from 'url';
const MC = process.argv[2];
const u = p => pathToFileURL(path.join(MC, p)).href;
const { lockdown } = await import(u('src/agent/library/lockdown.js'));
lockdown();
const up = await import(u('src/utils/upstream_fixes.js'));
console.log('installed after lockdown:', up.installDiagonalCornerFix(), up.diagonalCornerFixInstalled());
console.log('uninstalled:', up.uninstallDiagonalCornerFix(), up.diagonalCornerFixInstalled());
