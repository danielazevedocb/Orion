---
title: Extract Default Non-primitive Parameter Value from Memoized Component to Constant
impact: MEDIUM
impactDescription: preserves stable defaults passed to memoized children
tags: rerender, memo, optimization
---

## Extract Default Non-primitive Parameter Value from Memoized Component to Constant

A default callback/object created inside a wrapper changes identity whenever that wrapper renders. If it is passed to a memoized child or used as a dependency, it can trigger avoidable work. Hoist a shared immutable default only when that identity matters.

**Incorrect (wrapper passes a fresh callback):**

```tsx
const MemoAvatar = memo(Avatar);

function AvatarWrapper({ onClick = () => {} }: { onClick?: () => void }) {
  return <MemoAvatar onClick={onClick} />;
}
```

**Correct (stable default passed to child):**

```tsx
const NOOP = () => {};
const MemoAvatar = memo(Avatar);

function AvatarWrapper({ onClick = NOOP }: { onClick?: () => void }) {
  return <MemoAvatar onClick={onClick} />;
}
```

An omitted prop on a memoized component itself is still compared as an omitted/undefined incoming prop. Its internal default does not by itself break that component's `memo` comparison. Do not claim it does. Preserve React Compiler behavior and measure before adding manual memoization.

Reference: [React memo](https://react.dev/reference/react/memo)