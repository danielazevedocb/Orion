---
title: Use Activity Component for Show/Hide
impact: MEDIUM
impactDescription: preserves state/DOM
tags: rendering, activity, visibility, state-preservation
---

## Use Activity Component for Show/Hide

In React 19.2+ with a compatible framework, use `<Activity>` when hidden content should preserve state/DOM. Hidden mode cleans up Effects and recreates them when visible; it does not preserve active subscriptions or guarantee no re-renders. Check resource/memory cost and intended lifecycle before replacing conditional mounting.

**Usage:**

```tsx
import { Activity } from "react";

function Dropdown({ isOpen }: Props) {
  return (
    <Activity mode={isOpen ? "visible" : "hidden"}>
      <ExpensiveMenu />
    </Activity>
  );
}
```

Preserves state while controlling visibility and Effect lifecycle.

Reference: [React Activity](https://react.dev/reference/react/Activity)
