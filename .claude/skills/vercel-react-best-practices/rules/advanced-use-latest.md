---
title: Read Latest Values from Local Effects
impact: LOW
impactDescription: prevents effect re-runs
tags: advanced, hooks, useEffectEvent, refs, optimization
---

## Read Latest Values from Local Effects

In React 19.2+, use an Effect Event to read latest non-reactive values from an Effect or a callback created by that Effect. Keep actual reactive values in dependencies. This is not a general stable callback API and must not be passed to children/other hooks or used from UI event handlers.

**Incorrect (effect re-runs on every callback change):**

```tsx
function SearchInput({ onSearch }: { onSearch: (q: string) => void }) {
  const [query, setQuery] = useState("");

  useEffect(() => {
    const timeout = setTimeout(() => onSearch(query), 300);
    return () => clearTimeout(timeout);
  }, [query, onSearch]);
}
```

**Correct (using React's useEffectEvent):**

```tsx
import { useEffect, useEffectEvent, useState } from "react";

function SearchInput({ onSearch }: { onSearch: (q: string) => void }) {
  const [query, setQuery] = useState("");
  const onSearchEvent = useEffectEvent(onSearch);

  useEffect(() => {
    const timeout = setTimeout(() => onSearchEvent(query), 300);
    return () => clearTimeout(timeout);
  }, [query]);
}
```

Use this only when changing `onSearch` should not restart the debounce. Otherwise `[query, onSearch]` correctly expresses the intended synchronization.

Reference: [React useEffectEvent](https://react.dev/reference/react/useEffectEvent)
