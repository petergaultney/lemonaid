# Patch

#### Fixed

- **A lemon's page can save in Safari and on an iPhone.** `page.load`, `page.save`, `page.submit` and a page's `fetch` of its own files failed there, because WebKit doesn't count a sandboxed page's own address as its own. The stand now names that address in the page's security policy.
