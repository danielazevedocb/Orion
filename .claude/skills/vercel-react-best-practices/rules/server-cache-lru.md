---
title: Cross-Request LRU Caching
impact: HIGH
impactDescription: caches across requests
tags: server, cache, lru, cross-request
---

## Cross-Request LRU Caching

`React.cache()` deduplicates within a server render. Cross-request caching is a separate choice: prefer the existing framework/data cache; use a bounded process-local LRU only when appropriate.

Authorize access independently of cache hits. Keys for private data must include tenant/user and other authorization dimensions as needed; invalidate on writes or membership changes. TTL alone does not protect against cross-tenant leaks or stale authorization. Never cache sessions/secrets as a substitute for verification.

**Implementation:**

```typescript
import { LRUCache } from "lru-cache";

const cache = new LRUCache<string, any>({
  max: 1000,
  ttl: 5 * 60 * 1000, // 5 minutes
});

export async function getUser(id: string) {
  const cached = cache.get(id);
  if (cached) return cached;

  const user = await db.user.findUnique({ where: { id } });
  cache.set(id, user);
  return user;
}

// Request 1: DB query, result cached
// Request 2: cache hit, no DB query
```

Use when sequential user actions hit multiple endpoints needing the same data within seconds.

**With Vercel's [Fluid Compute](https://vercel.com/docs/fluid-compute):** LRU caching is especially effective because multiple concurrent requests can share the same function instance and cache. This means the cache persists across requests without needing external storage like Redis.

**In serverless:** Warm invocations may reuse an instance, but cache is not shared across all instances/regions and can disappear at any time. Use a shared cache only when consistency/reuse requirements justify it.

Reference: [https://github.com/isaacs/node-lru-cache](https://github.com/isaacs/node-lru-cache)
