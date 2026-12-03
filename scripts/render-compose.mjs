import { readFileSync, writeFileSync } from 'node:fs';
import { parseDocument } from 'yaml';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8').replaceAll('\r\n', '\n');
const { version } = JSON.parse(read('../package.json'));
const doc = parseDocument(read('../deploy/compose.yaml'));
if (doc.errors.length) throw doc.errors[0];

const image = doc.get('x-gateway-image', true);
image.value = '${GATEWAY_IMAGE:-' + image.value + ':' + version + '}';
for (const [name, config] of Object.entries(doc.get('configs').toJSON())) {
  if (!config.file) continue;
  // Compose interpolates inline configs before mounting them. Preserve shell dollars.
  const content = read('../deploy/' + config.file).replaceAll('$', () => '$$');
  doc.setIn(['configs', name], { content });
}
const output = '# Generated from deploy/compose.yaml with npm run compose.\n' + doc.toString({ lineWidth: 0 });
if (process.argv.includes('--check')) {
  if (read('../compose.yaml') !== output) throw new Error('Run npm run compose and commit compose.yaml');
} else {
  writeFileSync(new URL('../compose.yaml', import.meta.url), output);
}
