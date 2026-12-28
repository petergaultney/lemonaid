// What the window's keys reach, as the terminal grove works it out (tui/keys.py). Pure, so node can
// test it; the page inlines this file ahead of its own script.

// A lemon's place on its tree, typed after `.` and the tree's letter: 1 to 9, then 0 and a letter
// from the eleventh on (`0a`), as draw/lemon_list.py's `lemon_index`.
function lemonIndex(typed) {
  if (/^[1-9]$/.test(typed)) return Number(typed);
  if (/^0[a-z]$/.test(typed)) return 10 + typed.charCodeAt(1) - 97;
  return null;
}

// The key shown for the lemon at *place* on tree *letter*, which `lemonIndex` reads back: the letter alone
// for its first, and "" past the last place a key reaches.
function lemonKey(letter, place) {
  if (!place) return letter;
  if (place > 35) return "";
  return `.${letter}${place < 10 ? place : "0" + String.fromCharCode(87 + place)}`;
}

// Held to type another key, so no key of their own.
const MODIFIERS = ["Shift", "Control", "Alt", "AltGraph", "Meta", "CapsLock"];

// A digit typed after *typed*, toward one of the blocks numbered *digits*: what's typed now, the block
// it names or "", whether any block's number begins with it, and whether it began afresh.
function blockNumber(typed, key, digits) {
  const begins = text => digits.some(d => d.startsWith(text));
  const next = (typed + key).slice(-2), fresh = !begins(next), now = fresh ? key : next;
  return {typed: now, block: digits.includes(now) ? now : "", begins: begins(now), fresh: fresh && typed !== ""};
}

// What a typed key makes of a tree's key under way, {sigil, comma, letter, number}, among trees of
// `lemons[letter]` lemons, as the terminal grove's tui/tree_key.py reads it, and tests/grove/key_cases.json
// holds both to: {pending} to type more, {choice: {letter, place}} with a null place for the whole tree,
// {refused: why}, or null for a key that is no part of one. *sigils* are those that may start a key.
function treeKey(pending, key, lemons, sigils) {
  const {sigil = "", comma = false, letter = "", number = ""} = pending, single = key.length === 1;
  const state = {sigil, comma, letter, number}, none = {sigil: "", comma: false, letter: "", number: ""};
  if (comma) {
    if (!/^[a-z]$/.test(key)) return {refused: "a comma takes a tree's letter"};
    key = "," + key;
  } else if (single && sigils.includes(key)) return {pending: {...none, sigil: key}};
  else if (letter && (number || /^[0-9]$/.test(key))) {
    const count = lemons[letter] || 0;
    if (key === "0" && count > 10 && !number) return {pending: {...state, number: "0"}};

    const typed = number + key, place = lemonIndex(typed);
    if (place === null || place >= count) return {refused: `no lemon ${typed} on this tree`};
    return {choice: {letter, place}};
  } else if (key === "," && !letter) return {pending: {...state, comma: true}};

  if (!/^,?[a-zA-Z]$/.test(key)) return sigil ? {refused: `${sigil === "." ? "a dot" : "$"} takes a tree's letter`} : null;
  if (key !== key.toLowerCase()) return {refused: "another lemon is a dot, its tree's letter, a place"};
  if (!(key in lemons)) return {refused: `no tree ${key}`};
  if (sigil === ".") {
    if (lemons[key] < 2) return {refused: "that tree has one lemon: its letter alone chooses it"};
    return {pending: {...none, letter: key}};
  }
  return {choice: {letter: key, place: sigil === "$" ? null : 0}};
}

// How many lemons stand on each of a block's trees, by the tree's letter.
const lemonCounts = block => Object.fromEntries(block.trees.map(t => [t.letter, t.lemons.length]));

// The block every match of a search stands in, which the view zooms to, or "" when they're spread
// across blocks or there are none.
function searchBlock(found) {
  const digits = new Set(found.map(m => m.digit));
  return digits.size === 1 ? [...digits][0] : "";
}

// What a typed key does while a search is open: its new text and chosen match, and whether it
// closes the search, jumps to the chosen match, or asks Python for matches again.
function searchStep(search, key) {
  const n = search.found.length + (search.elsewhere || []).length;  // this grove's matches, then the others'
  if (key === "Escape") return {...search, close: true};
  if (key === "Enter") return search.chosen < 0 ? search : {...search, close: true, jump: n > 0};  // -1: the chosen one has gone
  if (key === "ArrowDown" || key === "ArrowUp") return {...search, chosen: n ? (Math.max(search.chosen, key === "ArrowDown" ? -1 : 0) + (key === "ArrowDown" ? 1 : n - 1)) % n : 0};
  if (key === "Backspace") return search.text ? {...search, text: search.text.slice(0, -1), chosen: 0, ask: true} : {...search, close: true};
  if (key.length === 1) return {...search, text: search.text + key, chosen: 0, ask: true};
  return search;
}

if (typeof module !== "undefined") module.exports = {MODIFIERS, lemonIndex, lemonKey, blockNumber, treeKey, lemonCounts, searchBlock, searchStep};
