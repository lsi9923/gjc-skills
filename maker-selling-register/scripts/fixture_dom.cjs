'use strict';
const {spawnSync} = require('node:child_process');
const {join} = require('node:path');
const {readFileSync} = require('node:fs');
const vm = require('node:vm');

function matches(node, selector) {
  if (selector === '*') return true;
  const parts = selector.match(/^[a-zA-Z][\w-]*|[.#][\w-]+|\[[\w-]+(?:="[^"]*")?\]/g) || [];
  if (parts.join('') !== selector) throw new Error('Unsupported fixture selector: ' + selector);
  return parts.every(part => {
    if (part[0] === '.') return (node.getAttribute('class') || '').split(/\s+/).includes(part.slice(1));
    if (part[0] === '#') return node.getAttribute('id') === part.slice(1);
    if (part[0] === '[') {
      const [, name, value] = part.match(/^\[([\w-]+)(?:="([^"]*)")?\]$/);
      return value === undefined ? node.hasAttribute(name) : node.getAttribute(name) === value;
    }
    return node.tagName === part.toUpperCase();
  });
}

function makeNode(data) {
  if ('text' in data) return Object.freeze({nodeType: 3, textContent: data.text});
  const attributes = Object.freeze({...data.attrs});
  const childNodes = Object.freeze((data.children || []).map(makeNode));
  const node = {
    nodeType: data.tag === '#document' ? 9 : 1,
    tagName: data.tag.toUpperCase(), childNodes,
    children: Object.freeze(childNodes.filter(child => child.nodeType === 1)),
    getAttribute: name => Object.hasOwn(attributes, name) ? (attributes[name] ?? '') : null,
    hasAttribute: name => Object.hasOwn(attributes, name),
    checked: Object.hasOwn(attributes, 'checked'),
    disabled: Object.hasOwn(attributes, 'disabled'),
    shadowRoot: data.shadow ? makeNode(data.shadow) : null,
    get textContent() { return childNodes.map(child => child.textContent).join(''); },
    querySelectorAll(selector) {
      const found = [];
      function walk(parent) {
        for (const child of parent.children) {
          if (matches(child, selector)) found.push(child);
          walk(child);
        }
      }
      walk(this);
      return found;
    }
  };
  return Object.freeze(node);
}

function parseHTML(html) {
  const result = spawnSync(process.env.PYTHON || 'python', [join(__dirname, 'fixture_tree.py')], {
    input: html, encoding: 'utf8', maxBuffer: 32 * 1024 * 1024, timeout: 30000
  });
  if (result.error || result.status !== 0) throw new Error(result.error?.message || result.stderr);
  return makeNode(JSON.parse(result.stdout));
}

function collect(document, pageUrl = 'file:///fixture.html') {
  const source = readFileSync(join(__dirname, 'maker_ui_extract.js'), 'utf8');
  const result = vm.runInNewContext(source, {document, location: Object.freeze({href: pageUrl}), URL, Date}, {
    timeout: 10000, contextCodeGeneration: {strings: false, wasm: false}
  });
  return JSON.parse(JSON.stringify(result));
}

module.exports = {makeNode, parseHTML, collect};
