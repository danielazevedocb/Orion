---
title: Cache Storage API Calls
impact: LOW-MEDIUM
impactDescription: reduces measured repetitive synchronous reads
tags: javascript, localStorage, storage, caching, performance
---

## Cache Storage API Calls

Browser storage and cookies are synchronous. If repeated reads are a measured bottleneck, cache non-sensitive preferences using the existing state/storage layer. Do not create a cache that changes observable behavior or serves stale auth/tenant data.

- Guard browser-only access in SSR, catch storage failures, and validate deserialized values. Private browsing does not universally disable storage; quota/security restrictions depend on environment.
- Invalidate on set/remove/clear, on other-tab `storage` events (including `key === null`), and on relevant same-tab changes that do not emit that event.
- Server-set cookies have no equivalent universal storage event. Do not keep an indefinite `document.cookie` snapshot. Parse values without truncating at additional `=` characters and use the project's cookie utility when available.
- Cookie presence does not prove authentication. Use the auth provider/session contract and server authorization; HttpOnly cookies are inaccessible to client JavaScript.
- Do not install module-level listeners during SSR/import. Register client subscriptions with cleanup and preserve initial hydration output.

Prefer no extra cache when reads are infrequent or invalidation costs outweigh savings.

Reference: [MDN Web Storage](https://developer.mozilla.org/en-US/docs/Web/API/Web_Storage_API)