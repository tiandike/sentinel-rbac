import fs from 'node:fs';
import path from 'node:path';
import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
const here = path.dirname(fileURLToPath(import.meta.url)), root = path.dirname(here);
const keys = JSON.parse(fs.readFileSync(path.join(root, '.local/online-demo-secrets.json')));
if (process.argv[2] === 'gateway') {
  const child = spawn(path.join(root, '.venv/Scripts/python.exe'), ['-m', 'uvicorn', 'index:app', '--host', '127.0.0.1', '--port', '8791'], {
    cwd: here, stdio: 'inherit', env: {...process.env, ...keys, CORS_ORIGINS: '["http://127.0.0.1:8790"]'},
  });
  child.on('exit', code => process.exit(code || 0));
} else {
  const config = JSON.parse(fs.readFileSync(path.join(here, 'wrangler.jsonc')));
  delete config.$schema;
  config.main = '../online-demo/worker.mjs';
  config.vars = {PUBLIC_ORIGIN: 'http://127.0.0.1:8790', GATEWAY_URL: 'http://127.0.0.1:8791'};
  config.assets = {directory: '../online-demo/site', binding: 'ASSETS', not_found_handling: 'single-page-application', run_worker_first: ['/api/*', '/demo/*', '/ready', '/health']};
  fs.writeFileSync(path.join(root, '.local/wrangler-local.json'), JSON.stringify(config));
  fs.writeFileSync(path.join(root, '.local/.dev.vars'), Object.entries(keys).filter(([key]) => key !== 'JWT_SECRET').map(([key, value]) => `${key}=${value}`).join('\n'));
  const cli = process.env.WRANGLER_CLI;
  if (!cli || !fs.existsSync(cli)) throw new Error('Set WRANGLER_CLI to your installed wrangler/bin/wrangler.js');
  const child = spawn(process.execPath, [cli, 'dev', '--config', '.local/wrangler-local.json', '--port', '8790', '--persist-to', '.local/durable-state'], {cwd: root, stdio: 'inherit'});
  child.on('exit', code => process.exit(code || 0));
}
