---
title: Defer Non-Critical Third-Party Libraries
impact: MEDIUM
impactDescription: reduces unnecessary initial work
tags: bundle, third-party, analytics, defer
---

## Defer Non-Critical Third-Party Libraries

Delay optional third-party work when it materially affects startup, respecting consent and observability requirements. A Client Component import in a Server Layout does not automatically mean the library blocks hydration; inspect actual loading behavior before changing it.

In Next App Router, `ssr: false` must be declared inside a Client Component. Rendering a dynamic component immediately still starts loading immediately; mount it only after the intended trigger when a real delay is needed.

```tsx
// optional-analytics.tsx
"use client";

import dynamic from 'next/dynamic';

const Analytics = dynamic(
  () => import('@vercel/analytics/react').then((m) => m.Analytics),
  { ssr: false },
);

export function OptionalAnalytics({ enabled }: { enabled: boolean }) {
  return enabled ? <Analytics /> : null;
}
```

A Server Layout can render this wrapper, passing `enabled` according to the project's consent/loading flow. Keep required error reporting and security telemetry available when needed. Preserve existing script strategy unless profiling justifies change.

Reference: [Next.js lazy loading](https://nextjs.org/docs/app/guides/lazy-loading)