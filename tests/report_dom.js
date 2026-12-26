// Runs the script of an HTML report against a minimal document: node report_dom.js report.html "<expression>"
// The expression sees the page's own names (TABS, go, render ...) and its value is printed as JSON.
'use strict';
const fs = require('fs'), vm = require('vm');
const [, , file, expression] = process.argv;
const html = fs.readFileSync(file, 'utf8');
const data = html.match(/id="data">([\s\S]*?)<\/script>/)[1];
const script = html.slice(html.lastIndexOf('<script>') + 8, html.lastIndexOf('</script>'));

class Text {
  constructor(text) { this.text = String(text); this.parentNode = null; }
  get textContent() { return this.text; }
  cloneNode() { return new Text(this.text); }
}
const matches = (e, selector) => selector.split(',').some((part) => {
  const last = part.trim().split(/\s+/).pop();
  const m = last.match(/^([a-z0-9]+)?(?:\.([\w-]+))?(?:#([\w-]+))?(?:\[([\w-]+)(?:=["']?([^\]"']*)["']?)?\])?$/i);
  if (!m) return false;
  const [, tag, cls, id, name, value] = m;
  return (!tag || e.tagName === tag.toUpperCase()) && (!cls || e.classList.contains(cls)) && (!id || e.id === id) &&
    (!name || (e.hasAttribute(name) && (value === undefined || e.getAttribute(name) === value)));
});
class Element {
  constructor(tag) {
    this.tagName = tag.toUpperCase(); this.childNodes = []; this.attributes = new Map(); this.listeners = {};
    this.parentNode = null; this.style = { setProperty() {} }; this.dataset = {}; this.scrollTop = 0; this._value = undefined;
    const names = () => (this.getAttribute('class') || '').split(/\s+/).filter(Boolean);
    this.classList = {
      contains: (n) => names().includes(n),
      add: (n) => this.setAttribute('class', [...new Set([...names(), n])].join(' ')),
      remove: (n) => this.setAttribute('class', names().filter((x) => x !== n).join(' ')),
      toggle: (n, on = !names().includes(n)) => (on ? this.classList.add(n) : this.classList.remove(n)),
    };
  }
  setAttribute(k, v) { this.attributes.set(k, String(v)); }
  getAttribute(k) { return this.attributes.has(k) ? this.attributes.get(k) : null; }
  hasAttribute(k) { return this.attributes.has(k); }
  removeAttribute(k) { this.attributes.delete(k); }
  get id() { return this.getAttribute('id') || ''; }
  set id(v) { this.setAttribute('id', v); }
  get hidden() { return this.hasAttribute('hidden'); }
  set hidden(v) { v ? this.setAttribute('hidden', '') : this.removeAttribute('hidden'); }
  get open() { return this.hasAttribute('open'); }
  set open(v) {
    if (!!v === this.open) return;
    v ? this.setAttribute('open', '') : this.removeAttribute('open');
    this.emit('toggle');
  }
  get value() {
    if (this._value !== undefined) return this._value;
    if (this.tagName === 'SELECT') {
      const options = this.querySelectorAll('option');
      const chosen = options.find((o) => o.hasAttribute('selected')) || options[0];
      return chosen ? chosen.getAttribute('value') ?? chosen.textContent : '';
    }
    return this.getAttribute('value') || '';
  }
  set value(v) { this._value = String(v); }
  adopt(nodes) {
    return nodes.map((n) => {
      const node = n instanceof Element || n instanceof Text ? n : new Text(n);
      if (node.parentNode) node.parentNode.childNodes.splice(node.parentNode.childNodes.indexOf(node), 1);
      node.parentNode = this;
      return node;
    });
  }
  append(...nodes) { this.childNodes.push(...this.adopt(nodes)); }
  appendChild(node) { this.append(node); return node; }
  insertBefore(node, next) {
    const [added] = this.adopt([node]), at = next ? this.childNodes.indexOf(next) : -1;
    this.childNodes.splice(at < 0 ? this.childNodes.length : at, 0, added);
    return added;
  }
  replaceChildren(...nodes) {
    const next = this.adopt(nodes);
    for (const old of this.childNodes) old.parentNode = null;
    this.childNodes = next;
    for (const n of next) n.parentNode = this;
  }
  remove() { if (this.parentNode) this.parentNode.childNodes.splice(this.parentNode.childNodes.indexOf(this), 1); this.parentNode = null; }
  get children() { return this.childNodes.filter((n) => n instanceof Element); }
  get firstChild() { return this.childNodes[0] || null; }
  get lastChild() { return this.childNodes[this.childNodes.length - 1] || null; }
  get textContent() { return this.childNodes.map((n) => n.textContent).join(''); }
  set textContent(v) { this.replaceChildren(String(v)); }
  querySelectorAll(selector) {
    const found = [];
    const walk = (e) => { for (const c of e.children) { if (matches(c, selector)) found.push(c); walk(c); } };
    walk(this);
    return found;
  }
  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
  closest(selector) { for (let e = this; e; e = e.parentNode) if (matches(e, selector)) return e; return null; }
  addEventListener(type, listener) { (this.listeners[type] ||= []).push(listener); }
  emit(type, more = {}) {
    const event = { type, target: this, preventDefault() {}, stopPropagation() {}, ...more };
    for (const listener of this.listeners[type] || []) listener(event);
  }
  click() { this.emit('click'); }
  cloneNode(deep) {
    const copy = new Element(this.tagName);
    copy.attributes = new Map(this.attributes);
    if (deep) copy.append(...this.childNodes.map((n) => n.cloneNode(true)));
    return copy;
  }
  showModal() { this.open = true; }
  close() { this.open = false; }
  scrollIntoView() {}
  focus() {}
  setPointerCapture() {}
  getBoundingClientRect() { return { left: 0, top: 0, width: 1200, height: 400 }; }
  get clientHeight() { return 560; }
  get offsetWidth() { return 100; }
  get offsetHeight() { return 20; }
}
const body = new Element('body'), root = new Element('html');
const byId = (id, tag = 'div') => {
  const e = new Element(tag);
  e.id = id;
  body.append(e);
  return e;
};
for (const id of ['meta', 'theme', 'tabs', 'main', 'tip']) byId(id);
byId('detail', 'dialog');
byId('logo', 'img').setAttribute('hidden', '');
byId('data', 'script').append(data);
const document = {
  body, documentElement: root, title: '',
  createElement: (tag) => new Element(tag),
  createElementNS: (_, tag) => new Element(tag),
  getElementById: (id) => (body.id === id ? body : body.querySelector('#' + id)),
  querySelectorAll: (s) => body.querySelectorAll(s),
  querySelector: (s) => body.querySelector(s),
  addEventListener() {},
};
const context = vm.createContext({
  document, console, innerWidth: 1400, innerHeight: 900, scrollY: 0, scrollTo() {}, requestAnimationFrame: (f) => f(),
  setTimeout: () => 0, clearTimeout() {}, Blob: class {}, URL: { createObjectURL: () => '', revokeObjectURL() {} },
  addEventListener() {},
});
// helpers for the expression
context.sections = () => document.getElementById('main').querySelectorAll('h2').map((h) => h.textContent);
context.text = () => document.getElementById('main').textContent;
context.$$ = (selector) => document.getElementById('main').querySelectorAll(selector);
context.button = (label) => document.body.querySelectorAll('button').find((b) => b.textContent === label);
context.dialogText = () => document.getElementById('detail').textContent;
const result = vm.runInContext(script + '\n;(() => (' + expression + '))()', context, { filename: 'page.js' });
process.stdout.write(JSON.stringify(result === undefined ? null : result));
