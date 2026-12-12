---
title: Cache Repeated Function Calls
impact: MEDIUM
impactDescription: avoids measured repeated pure computation
tags: javascript, cache, memoization, performance
---

## Cache Repeated Function Calls

Cache expensive pure computations only when repeated inputs and profiling justify the memory/invalidation cost. Prefer local render memoization or the existing cache mechanism. A shared cache needs bounded size and keys covering every input that affects the result.

Do not mutate module-level caches during React render as a default pattern; keep render pure. Server module scope is shared between requests and must not hold unscoped private data. Apply request/render-scoped memoization for private computations, and authorize independently of cache hits.

For non-render utilities processing non-sensitive deterministic data, a bounded cache can help. Define eviction/invalidation and behavior on missing values/errors before using it.

Do not cache authentication by testing `document.cookie.includes('auth=')`. Cookie presence does not validate identity, HttpOnly cookies are inaccessible, and auth state changes require the actual auth provider/session contract.

Reference: [React render purity](https://react.dev/reference/rules/components-and-hooks-must-be-pure)