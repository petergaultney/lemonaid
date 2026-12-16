/*! Penciled 0.5.3, dist/annotate-BF1Cq2Cg.js from https://registry.npmjs.org/penciled/-/penciled-0.5.3.tgz
 * (the file's sha256: 6c78f8d2ccdd4e7ba0cb6ed6f1644cb9c9da9be22f09e11a790b03fad0062386).
 * Changed here: its highlights are named lemonaid-comment-*, not penciled-*, so that a page
 * may use Penciled itself.
 *
 * MIT License
 *
 * Copyright (c) 2026 Marcel Losso
 *
 * Permission is hereby granted, free of charge, to any person obtaining a copy
 * of this software and associated documentation files (the "Software"), to deal
 * in the Software without restriction, including without limitation the rights
 * to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 * copies of the Software, and to permit persons to whom the Software is
 * furnished to do so, subject to the following conditions:
 *
 * The above copyright notice and this permission notice shall be included in all
 * copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 * FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 * AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 * LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 * OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 * SOFTWARE.
 */
//#region src/engine/anchoring/selector.ts
/** Characters of context stored on each side of the quote. */
const CONTEXT = 32;
/** A candidate's context must be at least this similar to the stored one… */
const MIN_CONTEXT = .5;
/** …unless it is the only exact match of a quote at least this long. */
const LONG_QUOTE = 20;
/** The stored position is trusted when the quote matches there and the context is this similar. */
const POSITION_CONTEXT = .8;
/** The best candidate must beat the runner-up by this much (score = quote + context, 0–2). */
const MARGIN = .15;
/** Fuzzy matches may differ from the quote in up to this share of its characters. */
const MAX_ERRORS = .25;
function describeRange(index, range) {
	const { text } = index;
	let start = index.offset(range.startContainer, range.startOffset);
	let end = index.offset(range.endContainer, range.endOffset);
	while (start < end && text[start] === " ") start++;
	while (end > start && text[end - 1] === " ") end--;
	return start < end ? selectorAt(text, start, end) : void 0;
}
function selectorAt(text, start, end) {
	return {
		quote: text.slice(start, end),
		prefix: text.slice(Math.max(0, start - CONTEXT), start),
		suffix: text.slice(end, end + CONTEXT),
		start,
		end
	};
}
/**
* Finds `selector` in `text`. Returns `null` when no location can be trusted: the annotation is
* then orphaned rather than risk highlighting the wrong text.
*/
function anchor(text, selector) {
	const { quote, start, end } = selector;
	if (!quote) return null;
	if (text.slice(start, end) === quote && context(text, selector, start, end) >= POSITION_CONTEXT) return [start, end];
	const exact = [];
	for (let i = text.indexOf(quote); i >= 0; i = text.indexOf(quote, i + 1)) exact.push([
		i,
		i + quote.length,
		0
	]);
	const found = pick(text, selector, exact, true);
	return found === void 0 ? pick(text, selector, fuzzy(text, selector), false) ?? null : found;
}
/** The best trustworthy candidate, `null` if the best ones are too close to call, or `undefined`. */
function pick(text, selector, candidates, exact) {
	const unique = exact && candidates.length === 1 && selector.quote.length >= LONG_QUOTE;
	let best;
	let first = -1;
	let second = -1;
	for (const [s, e, errors] of candidates) {
		const c = context(text, selector, s, e);
		if (c < MIN_CONTEXT && !unique) continue;
		const score = c + 1 - errors / selector.quote.length;
		if (score > first) {
			second = first;
			first = score;
			best = [s, e];
		} else if (score > second) second = score;
	}
	return best && first - second < MARGIN ? null : best;
}
/** How similar the text around `[s, e)` is to the stored prefix and suffix, from 0 to 1. */
function context(text, { prefix, suffix }, s, e) {
	const pl = Math.min(prefix.length, s);
	const sl = Math.min(suffix.length, text.length - e);
	if (!pl && !sl) return 1;
	return (similarity(prefix.slice(prefix.length - pl), text.slice(s - pl, s)) * pl + similarity(suffix.slice(0, sl), text.slice(e, e + sl)) * sl) / (pl + sl);
}
/** 1 minus the normalized Levenshtein distance. */
function similarity(a, b) {
	if (a === b) return 1;
	let row = Array.from({ length: b.length + 1 }, (_, j) => j);
	for (let i = 1; i <= a.length; i++) {
		const next = [i];
		for (let j = 1; j <= b.length; j++) next[j] = Math.min(row[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1), row[j] + 1, next[j - 1] + 1);
		row = next;
	}
	return 1 - row[b.length] / Math.max(a.length, b.length);
}
/**
* Approximate occurrences of the quote with at most `MAX_ERRORS` edits, best first and
* non-overlapping. With k errors, at least one of k + 1 chunks of the quote survives intact, so
* exact chunk hits vote for where the quote may start; the best-supported regions are then
* searched with Sellers' edit-distance algorithm.
*/
function fuzzy(text, { quote, prefix, suffix, start }) {
	const m = quote.length;
	const k = Math.min(Math.ceil(m * MAX_ERRORS), 64);
	const size = Math.floor(m / (k + 1));
	let windows = [[0, text.length]];
	if (size >= 4) {
		const hits = [];
		for (let c = 0; c <= k; c++) {
			const chunk = quote.substr(c * size, size);
			for (let i = text.indexOf(chunk); i >= 0; i = text.indexOf(chunk, i + 1)) hits.push(i - c * size);
		}
		hits.sort((a, b) => a - b);
		const clusters = [];
		for (const h of hits) {
			const last = clusters[clusters.length - 1];
			if (last && h - last[0] <= 2 * k) {
				last[1] = h;
				last[2]++;
			} else clusters.push([
				h,
				h,
				1
			]);
		}
		windows = clusters.sort((a, b) => b[2] - a[2]).slice(0, 8).map(([f, l]) => [Math.max(0, f - k), Math.min(text.length, l + m + k)]);
	}
	const found = [];
	for (const [a, b] of windows) {
		const n = b - a;
		let cost = new Int32Array(n + 1);
		let from = new Int32Array(n + 1).map((_, j) => j);
		let nextCost = new Int32Array(n + 1);
		let nextFrom = new Int32Array(n + 1);
		for (let i = 1; i <= m; i++) {
			const q = quote.charCodeAt(i - 1);
			nextCost[0] = i;
			nextFrom[0] = 0;
			for (let j = 1; j <= n; j++) {
				let best = cost[j - 1] + (q === text.charCodeAt(a + j - 1) ? 0 : 1);
				let s = from[j - 1];
				let x = cost[j] + 1;
				if (x < best || x === best && from[j] < s) {
					best = x;
					s = from[j];
				}
				x = nextCost[j - 1] + 1;
				if (x < best || x === best && nextFrom[j - 1] < s) {
					best = x;
					s = nextFrom[j - 1];
				}
				nextCost[j] = best;
				nextFrom[j] = s;
			}
			[cost, nextCost] = [nextCost, cost];
			[from, nextFrom] = [nextFrom, from];
		}
		cost.forEach((errors, j) => {
			if (errors <= k) found.push([
				a + from[j],
				a + j,
				errors
			]);
		});
	}
	const snap = (at, before) => {
		for (const n of [8, 5]) {
			const piece = before ? prefix.slice(-n) : suffix.slice(0, n);
			if (piece.length < n) continue;
			let best = -1;
			for (let i = text.indexOf(piece, Math.max(0, at - k - n)); i >= 0 && i <= at + k; i = text.indexOf(piece, i + 1)) {
				const edge = before ? i + n : i;
				if (best < 0 || Math.abs(edge - at) < Math.abs(best - at)) best = edge;
			}
			if (best >= 0) return best;
		}
		return at;
	};
	found.sort((x, y) => x[2] - y[2] || Math.abs(x[0] - start) - Math.abs(y[0] - start));
	const kept = [];
	for (const [s0, e0, errors] of found) {
		if (kept.some(([ks, ke]) => e0 > ks && s0 < ke)) continue;
		let s = snap(s0, true);
		let e = snap(e0, false);
		while (s < e && text[s] === " ") s++;
		while (e > s && text[e - 1] === " ") e--;
		if (s < e && kept.every(([ks, ke]) => e <= ks || s >= ke)) kept.push([
			s,
			e,
			errors
		]);
	}
	return kept;
}
//#endregion
//#region src/engine/anchoring/text.ts
const RUNS = /\s+/g;
const SPACE = /\s/;
const SKIP = /^(SCRIPT|STYLE|TEMPLATE|NOSCRIPT)$/;
function buildIndex(root) {
	const nodes = [];
	const starts = [];
	const position = /* @__PURE__ */ new Map();
	let text = "";
	let ws = true;
	const walker = document.createTreeWalker(root, 5, { acceptNode: (n) => n.nodeType === 1 && (SKIP.test(n.nodeName) || n.hasAttribute("data-penciled")) ? 2 : 1 });
	for (let n = walker.nextNode(); n; n = walker.nextNode()) {
		if (n.nodeType !== 3) continue;
		let s = n.data.replace(RUNS, " ");
		if (s[0] === " " && ws) s = s.slice(1);
		if (s) ws = s.endsWith(" ");
		position.set(n, nodes.length);
		nodes.push(n);
		starts.push(text.length);
		text += s;
	}
	const walk = (i, visit) => {
		const data = nodes[i].data;
		let k = starts[i];
		let ws = !k || text[k - 1] === " ";
		for (let j = 0; j < data.length; j++) {
			const w = SPACE.test(data[j]);
			if (!(w && ws)) {
				if (visit(j, k)) return k;
				k++;
			}
			ws = w;
		}
		return k;
	};
	const point = (o, end) => {
		const after = end && o > 0;
		if (after) o--;
		const last = nodes[nodes.length - 1];
		if (o >= text.length || !last) return last ? [last, last.data.length] : [root, 0];
		let lo = 0;
		let hi = nodes.length - 1;
		while (lo < hi) {
			const mid = lo + hi + 1 >> 1;
			if (starts[mid] <= o) lo = mid;
			else hi = mid - 1;
		}
		let at = 0;
		walk(lo, (j, k) => {
			at = j + (after ? 1 : 0);
			return k === o;
		});
		return [nodes[lo], at];
	};
	return {
		text,
		offset(node, offset) {
			const i = position.get(node);
			if (i !== void 0) return walk(i, (j) => j >= offset);
			const here = document.createRange();
			here.setStart(node, offset);
			let lo = 0;
			let hi = nodes.length;
			while (lo < hi) {
				const mid = lo + hi >> 1;
				if (here.comparePoint(nodes[mid], 0) < 0) lo = mid + 1;
				else hi = mid;
			}
			return lo < nodes.length ? starts[lo] : text.length;
		},
		range(start, end) {
			const r = document.createRange();
			r.setStart(...point(start, false));
			r.setEnd(...point(end, true));
			return r;
		}
	};
}
//#endregion
//#region src/engine/render.ts
/**
* Splits overlapping spans into non-overlapping segments, each owned by the innermost (shortest)
* span covering it, so the innermost annotation is always the one painted on top and the one a
* click opens. Later spans win ties.
*/
function segments(spans) {
	const edges = [...new Set(spans.flatMap((s) => [s.start, s.end]))].sort((a, b) => a - b);
	const out = [];
	for (let i = 1; i < edges.length; i++) {
		const from = edges[i - 1];
		const to = edges[i];
		const owner = innermost(spans, from, to);
		const last = out[out.length - 1];
		if (!owner) continue;
		if (last && last[2] === owner && last[1] === from) last[1] = to;
		else out.push([
			from,
			to,
			owner
		]);
	}
	return out;
}
function innermost(spans, from, to) {
	let best;
	for (const s of spans) if (s.start <= from && s.end >= to && (!best || s.end - s.start <= best.end - best.start)) best = s;
	return best;
}
const shared = /* @__PURE__ */ new Map();
function highlightRenderer() {
	const owned = /* @__PURE__ */ new Map();
	let destroyed = false;
	const put = (name, next = /* @__PURE__ */ new Set()) => {
		if (destroyed) return;
		const prev = owned.get(name) ?? /* @__PURE__ */ new Set();
		const gone = [...prev].filter((r) => !next.has(r));
		const added = [...next].filter((r) => !prev.has(r));
		if (!gone.length && !added.length) return;
		let entry = shared.get(name);
		if (!entry) {
			const h = new Highlight();
			h.priority = name === ACTIVE ? 1 : 0;
			CSS.highlights.set(name, h);
			entry = [h, 0];
			shared.set(name, entry);
		}
		const [h] = entry;
		if (gone.length > 8) {
			const drop = new Set(gone);
			const rest = [...h].filter((r) => !drop.has(r));
			h.clear();
			for (const r of rest) h.add(r);
		} else for (const r of gone) h.delete(r);
		for (const r of added) h.add(r);
		if (!prev.size) entry[1]++;
		if (next.size) owned.set(name, next);
		else {
			owned.delete(name);
			if (!--entry[1]) {
				CSS.highlights.delete(name);
				shared.delete(name);
			}
		}
	};
	return {
		paint(items) {
			const next = /* @__PURE__ */ new Map();
			for (const p of items) {
				const name = `lemonaid-comment-${p.color}${p.noted ? "-noted" : ""}`;
				next.set(name, (next.get(name) ?? /* @__PURE__ */ new Set()).add(p.range));
			}
			for (const name of [...owned.keys(), ...next.keys()]) if (name !== ACTIVE) put(name, next.get(name));
		},
		activate: (range) => put(ACTIVE, new Set(range ? [range] : [])),
		destroy() {
			for (const name of [...owned.keys()]) put(name);
			destroyed = true;
		}
	};
}
const ACTIVE = "lemonaid-comment-active";
//#endregion
//#region src/engine/storage.ts
function localStorageAdapter() {
	const key = (documentId) => `penciled:${documentId}`;
	return {
		async load(documentId) {
			const raw = localStorage.getItem(key(documentId));
			return raw ? JSON.parse(raw).annotations ?? [] : [];
		},
		async save(documentId, annotations) {
			localStorage.setItem(key(documentId), JSON.stringify({
				version: 1,
				annotations
			}));
		}
	};
}
function memoryAdapter() {
	return {
		load: async () => [],
		save: async () => {}
	};
}
/**
* Batches writes for `delay` ms. Repeated changes to one annotation collapse into one call
* (create then update is a create; create then delete is nothing). Failures go to `onError`.
*/
function persister(storage, documentId, snapshot, onError, delay) {
	const pending = /* @__PURE__ */ new Map();
	let timer;
	let started = false;
	const run = (write) => {
		try {
			write()?.catch(onError);
		} catch (e) {
			onError(e);
		}
	};
	const flush = () => {
		clearTimeout(timer);
		if (!started || !pending.size) return;
		const annotations = snapshot();
		const byId = new Map(annotations.map((a) => [a.id, a]));
		let save = false;
		for (const [id, op] of pending) {
			const annotation = byId.get(id);
			if (op === "delete" && storage.delete) run(() => storage.delete(documentId, id));
			else if (op !== "delete" && storage[op] && annotation) run(() => storage[op](documentId, annotation));
			else save = true;
		}
		pending.clear();
		if (save) run(() => storage.save(documentId, annotations));
	};
	return {
		queue(op, id) {
			const prev = pending.get(id);
			if (prev === "create" && op === "delete") pending.delete(id);
			else if (prev === "delete" && op === "create") pending.set(id, "update");
			else if (prev !== "create") pending.set(id, op);
			if (delay > 0) {
				clearTimeout(timer);
				timer = setTimeout(flush, delay);
			} else flush();
		},
		flush,
		start() {
			started = true;
			flush();
		}
	};
}
//#endregion
//#region src/engine/util.ts
/** True in development builds. Bundlers replace `process.env.NODE_ENV`; unbundled code is quiet. */
function dev() {
	try {
		return process.env.NODE_ENV !== "production";
	} catch {
		return false;
	}
}
const now = () => (/* @__PURE__ */ new Date()).toISOString();
function warn(message) {
	console.warn(`[penciled] ${message}`);
}
/** `crypto.randomUUID()` only exists in secure contexts, so plain-HTTP pages get a fallback. */
function uuid() {
	return crypto.randomUUID?.() ?? "10000000-1000-4000-8000-100000000000".replace(/[018]/g, (c) => (+c ^ crypto.getRandomValues(/* @__PURE__ */ new Uint8Array(1))[0] & 15 >> +c / 4).toString(16));
}
function emitter() {
	const listeners = /* @__PURE__ */ new Map();
	return {
		on(event, listener) {
			const set = listeners.get(event) ?? /* @__PURE__ */ new Set();
			listeners.set(event, set.add(listener));
			return () => void set.delete(listener);
		},
		emit(event, ...args) {
			for (const fn of [...listeners.get(event) ?? []]) try {
				fn(...args);
			} catch (e) {
				console.error(e);
			}
		},
		has: (event) => !!listeners.get(event)?.size,
		clear: () => listeners.clear()
	};
}
/**
* Checks and upgrades an annotation read from storage or a file: fills defaults, drops unknown
* fields and migrates older versions. Returns `undefined` for data that isn't an annotation.
* Annotations without a color get `color`.
*/
function normalize(data, color = "yellow") {
	const a = data;
	if (typeof a?.quote !== "string" || (a.version ?? 1) !== 1) return;
	const at = now();
	return {
		version: 1,
		id: a.id || uuid(),
		quote: a.quote,
		prefix: a.prefix ?? "",
		suffix: a.suffix ?? "",
		start: a.start ?? 0,
		end: a.end ?? 0,
		color: a.color || color,
		...a.note && { note: a.note },
		...a.editable !== void 0 && { editable: a.editable },
		...a.meta && { meta: a.meta },
		createdAt: a.createdAt || at,
		updatedAt: a.updatedAt || a.createdAt || at
	};
}
//#endregion
//#region src/engine/annotate.ts
const COLORS = [
	"yellow",
	"green",
	"blue",
	"pink",
	"purple"
];
/** A selection made without a pointer (keyboard, touch handles) counts once it rests this long. */
const SETTLE = 150;
/** Content changes are batched for at least this long before re-anchoring. */
const MUTATION_DELAY = 100;
/** Between re-anchors, wait this many times as long as the last one took. */
const BACKOFF = 10;
const OBSERVE = {
	childList: true,
	characterData: true,
	subtree: true
};
const EVENTS = [
	"create",
	"update",
	"delete",
	"orphan",
	"load",
	"error",
	"select"
];
const live = /* @__PURE__ */ new Set();
let warned = false;
/**
* Enables highlights and notes on `target`, with no UI. Without the CSS Custom Highlight API it
* warns and returns an instance that does nothing.
*/
function annotate(target, options = {}) {
	const container = typeof target === "string" ? document.querySelector(target) : target;
	if (!container) throw new Error(`[penciled] No element matches "${target}".`);
	if (typeof CSS === "undefined" || !CSS.highlights) {
		warn("This browser lacks the CSS Custom Highlight API, so annotations are disabled.");
		return inert(container, options.documentId ?? location.pathname);
	}
	const { readOnly = false, noteIndicator = false, observe = true, saveDelay = 300, colors = COLORS } = options;
	const defaultColor = options.defaultColor ?? colors[0] ?? "yellow";
	const documentId = options.documentId ?? defaultId(container);
	live.add(documentId);
	const events = emitter();
	for (const name of EVENTS) {
		const listener = options[`on${name[0].toUpperCase()}${name.slice(1)}`];
		if (listener) events.on(name, listener);
	}
	const error = (e) => events.has("error") ? events.emit("error", e) : console.error(e);
	const store = /* @__PURE__ */ new Map();
	const spans = /* @__PURE__ */ new Map();
	const orphans = /* @__PURE__ */ new Set();
	const renderer = highlightRenderer();
	const local = !options.storage || options.storage === "local";
	const storage = options.storage === "memory" ? memoryAdapter() : local ? localStorageAdapter() : options.storage;
	const position = (a) => spans.get(a.id)?.start ?? a.start;
	const getAll = () => [...store.values()].sort((a, b) => position(a) - position(b)).map((a) => ({ ...a }));
	const saver = persister(storage, documentId, getAll, error, saveDelay);
	let index;
	let painted = /* @__PURE__ */ new Map();
	let dirty = true;
	let destroyed = false;
	let current = null;
	let mutationTimer;
	let settleTimer;
	let pointerDown = false;
	let cost = 0;
	const fresh = () => {
		if (dirty) refresh();
		return index;
	};
	const refresh = () => {
		const t = performance.now();
		dirty = false;
		clearTimeout(mutationTimer);
		mutationTimer = void 0;
		index = buildIndex(container);
		painted.clear();
		place([...store.values()]);
		paint();
		cost = performance.now() - t;
	};
	const schedule = () => {
		if (mutationTimer || document.hidden) return;
		mutationTimer = setTimeout(() => idle(() => dirty && !destroyed && refresh()), Math.max(MUTATION_DELAY, cost * BACKOFF));
	};
	const place = (list) => {
		let shift = 0;
		for (const a of [...list].sort((x, y) => x.start - y.start)) {
			const at = anchor(index.text, {
				...a,
				start: a.start + shift,
				end: a.end + shift
			});
			if (at) {
				shift = at[0] - a.start;
				spans.set(a.id, {
					start: at[0],
					end: at[1],
					id: a.id
				});
				orphans.delete(a.id);
			} else {
				spans.delete(a.id);
				if (!orphans.has(a.id)) {
					orphans.add(a.id);
					events.emit("orphan", { ...a });
				}
			}
		}
	};
	const paint = () => {
		const next = /* @__PURE__ */ new Map();
		renderer.paint(segments([...spans.values()]).map(([start, end, { id }]) => {
			const a = store.get(id);
			const key = `${start} ${end}`;
			const range = painted.get(key) ?? index.range(start, end);
			next.set(key, range);
			return {
				range,
				color: colors.includes(a.color) ? a.color : defaultColor,
				noted: noteIndicator === "underline" && !!a.note
			};
		}));
		painted = next;
		activate();
	};
	const activate = () => {
		const s = current?.id && spans.get(current.id);
		renderer.activate(s ? index.range(s.start, s.end) : null);
	};
	const select = (next) => {
		if (next?.id === current?.id && next?.start === current?.start && next?.end === current?.end) return;
		current = next;
		activate();
		const a = next?.id ? store.get(next.id) : void 0;
		events.emit("select", next && {
			text: index.text.slice(next.start, next.end),
			range: index.range(next.start, next.end),
			...a && { annotation: { ...a } },
			editable: !readOnly && a?.editable !== false
		});
	};
	const spotOf = (range) => {
		const sel = describeRange(fresh(), range);
		if (!sel) return;
		for (const s of spans.values()) if (s.start === sel.start && s.end === sel.end) return s;
		return {
			start: sel.start,
			end: sel.end
		};
	};
	const hit = (x, y) => {
		if (!spans.size) return;
		const caret = caretAt(x, y);
		if (!caret) return;
		const idx = fresh();
		const o = idx.offset(caret[0], caret[1]);
		for (const c of [o, o - 1]) {
			if (c < 0 || c >= idx.text.length) continue;
			for (const r of idx.range(c, c + 1).getClientRects()) if (x >= r.left && x <= r.right && y >= r.top && y <= r.bottom) return innermost([...spans.values()], c, c + 1);
		}
	};
	const inside = (n) => !!n && container.contains(n);
	const readSelection = () => {
		const sel = getSelection();
		const range = sel?.rangeCount ? sel.getRangeAt(0) : null;
		if (!range || range.collapsed) return false;
		const ends = [range.startContainer, range.endContainer];
		const spot = ends.every(inside) && !ends.some(editable) ? spotOf(range) : void 0;
		select(spot && (spot.id || !readOnly) ? spot : null);
		return true;
	};
	const controller = new AbortController();
	const listen = (on, type, fn) => on.addEventListener(type, fn, { signal: controller.signal });
	for (const type of ["pointerdown", "pointercancel"]) listen(document, type, () => {
		pointerDown = type === "pointerdown";
	});
	listen(document, "pointerup", (e) => {
		pointerDown = false;
		clearTimeout(settleTimer);
		const { target, clientX, clientY } = e;
		if (own(target) || readSelection()) return;
		select(inside(target) && hit(clientX, clientY) || null);
	});
	listen(document, "selectionchange", () => {
		if (pointerDown || own(document.activeElement)) return;
		clearTimeout(settleTimer);
		settleTimer = setTimeout(() => {
			if (!readSelection() && current && !current.id) select(null);
		}, SETTLE);
	});
	listen(window, "pagehide", saver.flush);
	listen(document, "visibilitychange", () => dirty && store.size && observer && schedule());
	const observer = observe ? new MutationObserver((records) => {
		if (!records.some((r) => !own(r.target) && (r.type !== "childList" || ![...r.addedNodes, ...r.removedNodes].every(own)))) return;
		dirty = true;
		schedule();
	}) : void 0;
	const watch = () => {
		if (!observer) return;
		if (store.size) return observer.observe(container, OBSERVE);
		observer.disconnect();
		dirty = true;
	};
	const ready = (async () => {
		let loaded = true;
		try {
			for (const raw of await storage.load(documentId)) {
				const a = normalize(raw, defaultColor);
				if (a && !store.has(a.id)) store.set(a.id, a);
			}
		} catch (e) {
			loaded = local;
			error(e);
		}
		if (destroyed) return;
		if (store.size) refresh();
		watch();
		if (loaded) saver.start();
		events.emit("load", getAll());
	})();
	const remove = (id) => {
		const a = store.get(id);
		if (!a) return;
		fresh();
		store.delete(id);
		spans.delete(id);
		orphans.delete(id);
		if (current?.id === id) select(null);
		paint();
		watch();
		events.emit("delete", { ...a });
		saver.queue("delete", id);
	};
	return {
		documentId,
		container,
		ready,
		create(range, init = {}) {
			const spot = spotOf(range);
			if (!spot) return;
			if (spot.id) return { ...store.get(spot.id) };
			const a = normalize({
				...selectorAt(index.text, spot.start, spot.end),
				...init
			}, defaultColor);
			store.set(a.id, a);
			spans.set(a.id, {
				start: spot.start,
				end: spot.end,
				id: a.id
			});
			paint();
			watch();
			events.emit("create", { ...a });
			saver.queue("create", a.id);
			if (current && !current.id && current.start === spot.start && current.end === spot.end) select(spans.get(a.id));
			return { ...a };
		},
		get: (id) => {
			const a = store.get(id);
			return a && { ...a };
		},
		getAll,
		getRange(id) {
			const idx = fresh();
			const s = spans.get(id);
			return s ? idx.range(s.start, s.end) : null;
		},
		update(id, patch) {
			const a = store.get(id);
			if (!a) return;
			fresh();
			const next = {
				...a,
				updatedAt: now()
			};
			if (patch.color) next.color = patch.color;
			if (patch.editable !== void 0) next.editable = patch.editable;
			if (patch.meta) next.meta = patch.meta;
			if (patch.note) next.note = patch.note;
			else if (patch.note !== void 0) delete next.note;
			store.set(id, next);
			paint();
			events.emit("update", { ...next });
			saver.queue("update", id);
			return { ...next };
		},
		remove,
		clear() {
			for (const id of [...store.keys()]) remove(id);
		},
		focus(id) {
			const idx = fresh();
			const s = spans.get(id);
			if (!s) return;
			const start = idx.range(s.start, s.end).startContainer;
			(start instanceof Element ? start : start.parentElement)?.scrollIntoView({
				block: "center",
				behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"
			});
			select(s);
		},
		blur: () => select(null),
		annotationAt(x, y) {
			const s = hit(x, y);
			return s && { ...store.get(s.id) };
		},
		refresh,
		export: () => ({
			version: 1,
			documentId,
			annotations: getAll()
		}),
		import(data, { mode = "merge" } = {}) {
			const incoming = [];
			for (const raw of Array.isArray(data) ? data : data?.annotations ?? []) {
				const a = normalize(raw, defaultColor);
				if (a) incoming.push(a);
			}
			fresh();
			if (mode === "replace") {
				const keep = new Set(incoming.map((a) => a.id));
				for (const id of [...store.keys()]) if (!keep.has(id)) remove(id);
			}
			const existed = new Set(incoming.filter((a) => store.has(a.id)).map((a) => a.id));
			for (const a of incoming) store.set(a.id, a);
			place(incoming);
			paint();
			watch();
			for (const a of incoming) {
				const op = existed.has(a.id) ? "update" : "create";
				events.emit(op, { ...a });
				saver.queue(op, a.id);
			}
		},
		on: events.on,
		destroy() {
			if (destroyed) return;
			destroyed = true;
			saver.flush();
			controller.abort();
			observer?.disconnect();
			clearTimeout(mutationTimer);
			clearTimeout(settleTimer);
			renderer.destroy();
			events.clear();
			live.delete(documentId);
		}
	};
}
function defaultId(container) {
	const base = location.pathname + (container.id ? `#${container.id}` : "");
	let id = base;
	for (let n = 1; live.has(id); n++) id = `${base}#${n}`;
	if (dev() && !warned) {
		warned = true;
		warn(`No documentId given, so annotations are stored under "${id}". Set one explicitly in single-page apps, where the URL may not identify the content.`);
	}
	return id;
}
function own(node) {
	return !!(node && (node.nodeType === 1 ? node : node.parentElement))?.closest("[data-penciled]");
}
function idle(fn) {
	if (typeof requestIdleCallback === "function") requestIdleCallback(fn, { timeout: 1e3 });
	else fn();
}
function editable(node) {
	return !!(node.nodeType === 1 ? node : node.parentElement)?.isContentEditable;
}
function caretAt(x, y) {
	if (document.caretPositionFromPoint) {
		const p = document.caretPositionFromPoint(x, y);
		return p ? [p.offsetNode, p.offset] : void 0;
	}
	const r = document.caretRangeFromPoint?.(x, y);
	return r ? [r.startContainer, r.startOffset] : void 0;
}
function inert(container, documentId) {
	const none = () => {};
	const base = {
		documentId,
		container,
		ready: Promise.resolve(),
		getAll: () => [],
		getRange: () => null,
		export: () => ({
			version: 1,
			documentId,
			annotations: []
		}),
		on: () => none
	};
	return new Proxy(base, { get: (t, k) => t[k] ?? none });
}
//#endregion
export { normalize as n, annotate as t };
