---
title: Prevent Waterfall Chains in API Routes
impact: CRITICAL
impactDescription: 2-10× improvement
tags: api-routes, server-actions, waterfalls, parallelization
---

## Prevent Waterfall Chains in API Routes

In API routes and Server Actions, start independent operations immediately, even if you don't await them yet.
Only start reads allowed independently of authorization. Attach rejection handling immediately when starting multiple promises; if auth fails early, other work must not leave an unhandled rejection. An early awaited `Promise.all` is often simpler; retain permission checks before protected reads or mutations.

**Incorrect (config waits for auth, data waits for both):**

```typescript
export async function GET(request: Request) {
  const session = await auth();
  const config = await fetchConfig();
  const data = await fetchData(session.user.id);
  return Response.json({ data, config });
}
```

**Correct (auth and config start immediately):**

```typescript
export async function GET(request: Request) {
  // fetchConfig must be safe to read without user authorization.
  const [session, config] = await Promise.all([auth(), fetchConfig()]);
  if (!session?.user?.id) {
    return Response.json({ error: "Unauthorized" }, { status: 401 });
  }
  const data = await fetchData(session.user.id);
  return Response.json({ data, config });
}
```

For more complex dependency chains, chain promises as shown in Dependency-Based Parallelization; use `better-all` only if the project already adopts it.
