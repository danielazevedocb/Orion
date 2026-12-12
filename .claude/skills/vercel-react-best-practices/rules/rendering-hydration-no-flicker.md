---
title: Prevent Hydration Mismatch Without Flickering
impact: MEDIUM
impactDescription: keeps server and initial client output consistent
tags: rendering, ssr, hydration, localStorage, flicker
---

## Prevent Hydration Mismatch Without Flickering

The server HTML and initial client render must match. Reading browser storage during render breaks SSR; changing React-owned DOM before hydration does not automatically avoid mismatches.

Prefer the project's existing theme implementation. When the preference is available from a cookie, render the same safe value on the server and pass it as the initial client snapshot, respecting private cache boundaries. For browser-only preferences, use a deterministic initial snapshot and reconcile after mount, or a theme provider designed for that framework.

A pre-hydration script may be appropriate for a narrow document-level theme attribute, but needs an allowlisted value, error handling, compatible CSP nonce/hash, and tested integration with the root HTML and hydration. It is not a general solution for client-only data or authentication. `suppressHydrationWarning` is a limited escape hatch and does not correct DOM/state mismatches.

Do not derive authorization or private server content from localStorage or a pre-hydration script.

References: [React hydrateRoot](https://react.dev/reference/react-dom/client/hydrateRoot), [Next.js hydration errors](https://nextjs.org/docs/messages/react-hydration-error)