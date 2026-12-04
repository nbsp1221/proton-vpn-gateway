import { execFileSync } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';

const { version } = JSON.parse(readFileSync('package.json', 'utf8'));
const web = JSON.parse(readFileSync('web/package.json', 'utf8'));
web.version = version;
writeFileSync('web/package.json', JSON.stringify(web, null, 2) + '\n');
execFileSync('uv', ['version', version, '--no-sync'], { stdio: 'inherit' });

const compose = readFileSync('compose.yaml', 'utf8');
const defaultVersion = /\$\{GATEWAY_VERSION:-[^}]+\}/g;
if (Array.from(compose.matchAll(defaultVersion)).length !== 2) {
  throw new Error('Expected both release images to use GATEWAY_VERSION in compose.yaml');
}
writeFileSync('compose.yaml', compose.replace(defaultVersion, '${GATEWAY_VERSION:-' + version + '}'));
