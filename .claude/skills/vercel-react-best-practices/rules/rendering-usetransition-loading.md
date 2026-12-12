---
title: Use useTransition Over Manual Loading States
impact: LOW
impactDescription: reduces re-renders and improves code clarity
tags: rendering, transitions, useTransition, loading, state
---

## Use useTransition Over Manual Loading States

In React 19+, `useTransition` can track pending async Actions. Use it when non-urgent rendering and pending state fit the interaction; it does not replace every loading state or the project's query library. React 18 transitions do not track async work in this way.

**Incorrect (manual loading state):**

```tsx
function SearchResults() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState([]);
  const [isLoading, setIsLoading] = useState(false);

  const handleSearch = async (value: string) => {
    setIsLoading(true);
    setQuery(value);
    const data = await fetchResults(value);
    setResults(data);
    setIsLoading(false);
  };

  return (
    <>
      <input onChange={(e) => handleSearch(e.target.value)} />
      {isLoading && <Spinner />}
      <ResultsList results={results} />
    </>
  );
}
```

**Correct (useTransition with built-in pending state):**

```tsx
import { useTransition, useState, useRef } from "react";

function SearchResults() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState([]);
  const [isPending, startTransition] = useTransition();
  const requestSequence = useRef(0);

  const handleSearch = (value: string) => {
    setQuery(value); // Update input immediately
    const sequence = ++requestSequence.current;

    startTransition(async () => {
      // Fetch and update results
      const data = await fetchResults(value);
      if (sequence === requestSequence.current) {
        startTransition(() => setResults(data));
      }
    });
  };

  return (
    <>
      <input aria-label="Search" value={query} onChange={(e) => handleSearch(e.target.value)} />
      {isPending && <Spinner />}
      <ResultsList results={results} />
    </>
  );
}
```

**Benefits:**

- **Automatic pending state**: No need to manually manage `setIsLoading(true/false)`
- **Error resilience**: Pending state correctly resets even if the transition throws
- **Better responsiveness**: Keeps the UI responsive during updates
- **Interrupt handling**: React can interrupt rendering; it does not cancel requests or guarantee response order. Use cancellation/request identity or a data library to prevent stale results overwriting newer ones.

Updates after `await` currently need another `startTransition`. Keep controlled input updates synchronous. Handle errors through the existing error boundary/action contract and avoid a bare concurrent search example in production without ordering safeguards.

Reference: [useTransition](https://react.dev/reference/react/useTransition)
