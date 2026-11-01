'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {createHash} = require('node:crypto');
const {parseHTML, collect} = require('./fixture_dom.cjs');

function main(args) {
  if (args.length !== 2) throw new Error('Usage: node collect_fixture.cjs <HTML path> <new output directory>');
  const sourcePath = path.resolve(args[0]);
  const output = path.resolve(args[1]);
  if (fs.existsSync(output)) throw new Error('Output directory already exists; choose a new run directory');
  const raw = fs.readFileSync(sourcePath);
  const document = parseHTML(raw);
  const result = collect(document, pathToFileURL(sourcePath).href);
  result.evidenceKind = 'fixture_dom';
  result.fixture = {sourcePath, sha256: createHash('sha256').update(raw).digest('hex'),
    parser: 'Python HTMLParser + read-only Node DOM subset', liveValidated: false};
  const inventory = document.querySelectorAll('*').filter(node =>
    ['BUTTON', 'INPUT'].includes(node.tagName) || node.hasAttribute('data-key')
  ).map(node => ({tag: node.tagName, id: node.getAttribute('id'),
    classes: node.getAttribute('class'), name: node.getAttribute('name'), type: node.getAttribute('type'),
    tab: node.getAttribute('data-nvs-ns-tab'), key: node.getAttribute('data-key'),
    target: node.getAttribute('data-target'), title: node.getAttribute('title'),
    disabled: node.disabled, checked: node.checked,
    text: node.tagName === 'INPUT' ? '' : node.textContent.replace(/\s+/g, ' ').trim()}));
  fs.mkdirSync(output, {recursive: true});
  fs.writeFileSync(path.join(output, 'source.html'), raw);
  fs.writeFileSync(path.join(output, 'collection.json'), JSON.stringify(result, null, 2) + '\n');
  fs.writeFileSync(path.join(output, 'inventory.json'), JSON.stringify(inventory, null, 2) + '\n');
  const summary = {evidenceKind: result.evidenceKind, query: result.query, tabs: result.tabs,
    counts: Object.fromEntries(Object.keys(result.panels).map(key => [key, result[key].length])),
    states: Object.fromEntries(Object.entries(result.panels).map(([key, value]) => [key, {state: value.state, availability: value.availability, reason: value.reason}])),
    fixture: result.fixture, output};
  const stdout = JSON.stringify(summary, null, 2) + '\n';
  fs.writeFileSync(path.join(output, 'stdout.json'), stdout);
  process.stdout.write(stdout);
}
try { main(process.argv.slice(2)); }
catch (error) { process.stderr.write(error.message + '\n'); process.exitCode = 1; }
