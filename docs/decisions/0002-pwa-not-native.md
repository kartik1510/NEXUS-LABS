# 0002: A responsive web app installable as a PWA, not a native app

**Status:** accepted (from the implementation plan)

**Decision.** One Next.js codebase for phone and laptop, installable through a web manifest and
icons. A native app (Flutter or React Native) would add a second frontend, store or APK handling
and device testing, which costs weeks the ML evaluation needs.

**Consequences.** The valuable parts (parser, matcher, semantic tier, evaluation) live in the
backend and are identical either way. If a native app is wanted later, the FastAPI backend can
serve it unchanged. There is no service worker, so the app installs but does not work offline.
