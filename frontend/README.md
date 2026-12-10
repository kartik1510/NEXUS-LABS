# NEXUS LABS web app

The Next.js 14 front end (App Router, strict TypeScript, Tailwind CSS). It talks to the FastAPI
service in [`../backend`](../backend); see the [main README](../README.md) to run the two together.

```bash
npm ci
npm run dev          # http://localhost:3000, expects the API on http://127.0.0.1:8000
```

| Command | What it does |
| --- | --- |
| `npm test` | Vitest and Testing Library |
| `npm run lint` | ESLint |
| `npm run typecheck` | `tsc --noEmit` |
| `npm run build` | Production build |
| `npm run gen:api` | Regenerate `src/lib/api-types.ts` from the API's OpenAPI document |
| `npm run check:api-types` | Fail if those types are out of date |

Set `NEXT_PUBLIC_API_BASE` if the API runs somewhere else. It is read at build time.
