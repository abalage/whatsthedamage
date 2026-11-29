---
name: frontend-testing
description: Load this skill when writing, running, or reviewing frontend tests in this repo. Covers the test layout and fixtures, coverage gate, and the mandatory quality gates.
---

# Frontend Testing (Vitest)

## Running tests
- Individually, from the `frontend/` directory:
  - `npm run test` — Vitest, single run (CI mode)
  - `npm run test:watch` — Vitest in watch mode for iteration
  - `npm run test:coverage` — Vitest with coverage (text, json, html reporters)
  - `npm run lint` — ESLint over `.ts`/`.js`/`.vue`
  - `npm run type-check` — `tsc --noEmit`
  - `npm run knip` — unused files/exports detection
- Vitest config lives in `frontend/vitest.config.js`: `globals: true` (no need to import describe/it/expect), `environment: 'jsdom'`, include pattern `test/**/*.{test,spec}.?(c|m)[jt]s?(x)`, setup file `test/setup`.

## Layout and setup
- Tests live in `frontend/test/` and mirror `src/`: `test/components/`, `test/composables/`, `test/pages/` for UI, plus top-level `*.test.ts` for stores (`authStore.test.ts`), the API client (`api.test.ts`, `csrf.test.ts`, `apiContract.test.ts`), the router (`router.test.ts`), and plain utilities (`resultsTransform.test.ts`, `tableAggregates.test.ts`). Shared JSON fixtures live in `test/fixtures/` (e.g. `api-contract-schemas.json`).
- `test/setup.ts` runs before every test file: it extends `expect` with a `toBeInDOM` matcher and installs a default `globalThis.fetch` mock returning an empty OK `Response`. Override fetch per test with `vi.stubGlobal('fetch', ...)` and restore with `vi.unstubAllGlobals()`. Do not replace the jsdom `window`/`document` globals with a separate JSDOM instance — elements created that way break `instanceof` checks in Vue Test Utils and `wrapper.find()`.
- `window.location.reload` cannot be mocked globally in setup (jsdom restriction) — mock it in the individual test that needs it. `window.matchMedia` is not implemented in jsdom — stub it with `Object.defineProperty(window, 'matchMedia', ...)` in tests for components that use it.

## Writing tests
- File header style: a module docstring like `/** Unit tests for the X component @module test/pages/X */`. Group related cases in nested `describe` blocks; prefer many small `it(...)` with descriptive names over few large ones.
- Pinia stores: in `beforeEach` call `setActivePinia(createPinia())` and `vi.clearAllMocks()`; in `afterEach` call `vi.unstubAllGlobals()`. Use the real store (`useAuthStore()`) and drive it through its actions — mock only the network with `vi.stubGlobal('fetch', fetchMock)` and a small `makeResponse(data, ok, status)` helper. Assert on state, not on implementation details; assert the request URL contains the `/api/v2/...` path and the HTTP method.
- Components and pages: `mount(Component, { global: { plugins: [createPinia()] } })` from `@vue/test-utils`. Common mocks:
  - `vi.mock('vue-router', ...)` to stub `useRoute()` / `useRouter()`; stub `RouterLink` (`stubs: { RouterLink: RouterLinkStub }`) and assert on `findAllComponents(RouterLinkStub).props('to')`.
  - `vi.mock('vue3-gettext', ...)` so `useGettext()` returns `$gettext: (key) => key` — assert on the gettext keys, never on translated text.
  - For router tests, mock `createWebHistory` to `createMemoryHistory` via `importOriginal` — the jsdom `about:blank` location cannot resolve URLs with web history.
- Cover all new features: happy path, edge cases, and error handling. Tests must cover what is implemented — do not preserve coverage of behavior that was intentionally removed. Nullability rule applies to tests too: model optional values with `undefined`, never `null`; the only `null` you will see is in API-boundary payloads (e.g. `created_at: null` on a user object returned by the backend).
- Never log or assert on secrets (passwords, session tokens, CSRF tokens, recovery codes).

## Quality gates (mandatory before finishing any change)
Fix every failure before considering the work done:
1. `npm run test` (from `frontend/`) — all Vitest tests pass.
2. `npm run lint` — ESLint clean.
3. `npm run type-check` — `tsc --noEmit` clean.
4. `npm run knip` — no unused files/exports. Every new source file must be exercised by a test (or listed in `frontend/knip.json` `ignore` with a reason); new test files for new code are expected, not optional.