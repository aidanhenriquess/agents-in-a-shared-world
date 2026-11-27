import { pathToFileURL } from 'url';
const a = (await import(pathToFileURL(process.argv[2]).href)).default;
const b = (await import(pathToFileURL(process.argv[3]).href)).default;
const base = (await import(pathToFileURL(process.argv[4]).href)).default;
console.log('REPO == pre-Part-1:', JSON.stringify(a) === JSON.stringify(b));
console.log('REPO == pre-Tier-1 baseline:', JSON.stringify(a) === JSON.stringify(base), Object.keys(a).filter(k => JSON.stringify(a[k]) !== JSON.stringify(base[k])));
