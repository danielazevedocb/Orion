---
title: Use Lazy State Initialization
impact: MEDIUM
impactDescription: avoids recomputing an initializer on every render
tags: react, hooks, useState, performance, initialization
---

## Use Lazy State Initialization

Pass a pure function to `useState` when calculating the initial value is expensive. React may call it twice in development Strict Mode to detect impurities; it is not a once-ever side-effect hook.

**Incorrect (initializer expression runs on every render):**

```tsx
const [index, setIndex] = useState(buildSearchIndex(initialItems));
```

**Correct (pure lazy initializer):**

```tsx
const [index, setIndex] = useState(() => buildSearchIndex(initialItems));
```

This stores an initial snapshot; it does not recompute if `initialItems` changes. Derive during render/useMemo when the value must track props instead of creating redundant state.

Browser storage/DOM are not available during SSR, even in a Next Client Component's initial server render. Prefer a safe initial server-provided snapshot or reconcile browser-only preferences after mount with validation/error handling. A `typeof window` guard alone can still produce different initial server/client output.

Reference: [React useState](https://react.dev/reference/react/useState)