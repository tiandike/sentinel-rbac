import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {fileURLToPath} from 'node:url';
const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.dirname(here), local = path.join(root, '.local');
fs.mkdirSync(local, {recursive: true});
const keysFile = path.join(local, 'online-demo-secrets.json');
if (!fs.existsSync(keysFile)) fs.writeFileSync(keysFile, JSON.stringify({
  DEMO_GATEWAY_KEY: crypto.randomBytes(32).toString('hex'),
  WORKSPACE_KEY: crypto.randomBytes(32).toString('hex'),
  JWT_SECRET: crypto.randomBytes(48).toString('hex'),
}, null, 2));
const target = path.join(local, 'vercel-source');
fs.mkdirSync(path.join(target, 'backend'), {recursive: true});
fs.cpSync(path.join(root, 'backend/app'), path.join(target, 'backend/app'), {
  recursive: true, filter: source => !source.includes('__pycache__'),
});
fs.copyFileSync(path.join(here, 'index.py'), path.join(target, 'index.py'));
fs.writeFileSync(path.join(target, 'requirements.txt'), fs.readFileSync(path.join(root, 'backend/requirements.txt'), 'utf8') + '\nhttpx>=0.28,<1\n');
fs.writeFileSync(path.join(target, 'vercel.json'), JSON.stringify({
  $schema: 'https://openapi.vercel.sh/vercel.json',
  framework: 'fastapi',
  functions: {'index.py': {maxDuration: 30, includeFiles: 'backend/app/**'}},
}));
fs.writeFileSync(path.join(target, '.vercelignore'), '.env*\n__pycache__\n*.pyc\n');
const site = path.join(here, 'site');
fs.mkdirSync(site, {recursive: true});
fs.cpSync(path.join(root, 'frontend/dist'), site, {recursive: true});
fs.copyFileSync(path.join(here, 'pages/_worker.js'), path.join(site, '_worker.js'));
fs.writeFileSync(path.join(site, '_headers'), '/*\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: strict-origin-when-cross-origin\n  X-Frame-Options: DENY\n/assets/*\n  Cache-Control: public, max-age=31536000, immutable\n');
console.log(JSON.stringify({source: target, site, secrets: 'generated locally; values omitted'}));
