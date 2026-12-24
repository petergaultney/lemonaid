// Colors the code blocks that name their language, once they are on the page. The rendered HTML itself
// stays plain, because vault_comments.js places a comment by rendering the note again and needs code in
// one element. Coloring only wraps words in spans, so the page's text stays the same.
window.groveCodeColors = (hljs = window.hljs) => {
  const LONGEST = 50000;  // a block longer than this, in characters, takes a phone too long
  const kept = new Map();  // the page redraws its whole log, with the same blocks again
  const colored = (language, code) => {
    const key = `${language}\n${code}`;
    if (!kept.has(key)) {
      if (kept.size >= 500) kept.clear();
      kept.set(key, hljs.highlight(code, {language, ignoreIllegals: true}).value);
    }
    return kept.get(key);
  };
  return root => {
    if (!hljs) return;  // the browser couldn't reach the library: the code stays plain

    for (const block of root.querySelectorAll('pre > code[class*="language-"]')) {
      const language = /(?:^|\s)language-(\S+)/.exec(block.className)?.[1].toLowerCase();
      const code = block.textContent;
      if (language && hljs.getLanguage(language) && code.length <= LONGEST) block.innerHTML = colored(language, code);
    }
  };
};
