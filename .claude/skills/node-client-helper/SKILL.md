---
name: node-client-helper
description: Conventions for client development in client/ (React + TypeScript + Vite) — structure, routing, styling, and where client unit tests live and how they are named. Invoke before writing or modifying any code or test under client/.
triggers:
  - user
  - model
---

# Node-Client Helper Skill

Use together with the `feature-workflow` skill (plan → tests → implement →
validate through `make`).

## Client Structure Overview
This skill helps navigate and understand the React client components of the Japanese frequency analyzer. Key elements include:

### 1. Core Architecture
- Built with React 18 + TypeScript
- Uses React Router for client-side navigation  
- Lazy-loaded components for efficient loading
- Managed via Vite for fast development builds

### 2. Key Components
- **WelcomeCard**: Main landing page component (`client/src/components/WelcomeCard/WelcomeCard.tsx`)
- **MineMenu**: Mining hub: processing, Word Check, progress, video, Anki settings (`client/src/components/MineMenu/MineMenu.tsx`)
- **Chat**: LLM chat over REST (`client/src/components/Chat/Chat.tsx`)
- **VideoPlayer**: Handles media playback (`client/src/components/VideoPlayer/VideoPlayer.tsx`)
- **ProcessSettings**: Input and processing options (`client/src/components/ProcessSettings/ProcessSettings.tsx`)
- **WordCheckForm**: Known-word prompts (`client/src/components/WordCheckForm.tsx`)
- **AnkiCard**: Anki card configuration (`client/src/components/AnkiCard/AnkiCard.tsx`)
- **TTS**: Voice clone and voice design, with `VoiceProfileEditor` and `WaveformEditor` (`client/src/components/TTS/`)
- **CapabilityGate**: Gates Chat and TTS on server capabilities (`client/src/features/`)
- **API layer**: One module per server domain (`client/src/api/`); see `client/spec.md`

### 3. Routing Setup
- Centralized routing in `App.tsx` (`client/src/App.tsx`)
- Uses React Router's `Routes` + `Route` API
- Lazy loading via `lazy(() => import(...))` pattern with `Suspense` fallback

### 4. Common Patterns
- CSS Modules: e.g. `Chat.module.css`, `CommonConfigs.module.css`
- TypeScript strict mode with ESLint rules for React
- Socket.IO client for real-time updates
- Axios for REST API calls
- Type-safe component props with TypeScript interfaces

### 5. Development Stack
- **Core**: React 18.2, ReactDOM 18.2, React Router 7
- **Build**: Vite 6.2, TypeScript 4.9
- **Testing**: Vitest + Testing Library (jsdom; setup in `client/test/setup.ts`)
- **Styling**: CSS Modules, global `index.css`
- **Tooling**: ESLint 9.x, Prettier, `npm-run-all`
- **Runtime**: `type: "module"` ES modules

### 6. Project Conventions
- Colocate component-specific `.module.css` files with their `.tsx` components
- Routes defined in App.tsx only — no nested routers
- `Suspense` boundary around lazy-loaded routes
- Type declarations in `client/src/types/` directory

### 7. Unit Test Location and Naming
The client follows the colocated `__tests__` convention used by Jest,
Create React App and Vitest projects: tests sit in a `__tests__/`
directory next to the code they test, so imports stay short and each test
is easy to find from its source file.

- **Location:** put the test in the `__tests__/` directory that is a
  sibling of the file under test (create it if missing). Never put client
  tests in a top-level `client/tests/` tree or loose next to the source.
- **Name:** `<SourceFileName>.test.ts` for `.ts` sources and
  `<SourceFileName>.test.tsx` for `.tsx` sources, keeping the source
  file's exact base name and casing. Use `.test.`, not `.spec.`. The
  `.test.` suffix is required: Vitest's default `include` glob
  (`**/*.{test,spec}.?(c|m)[jt]s?(x)`) does not pick up other files, even
  inside `__tests__/`.
- **One test file per source file.** Tests that cover a module's
  behavior together (e.g. routing driven through `App`) go in the test
  file of the entry module they render.
- **Non-test helpers:** shared setup lives in `client/test/setup.ts`
  (wired in `vitest.config.ts`); don't add non-test files inside
  `__tests__/`.

| Source | Test |
|--------|------|
| `client/src/App.tsx` | `client/src/__tests__/App.test.tsx` |
| `client/src/api/generate.ts` | `client/src/api/__tests__/generate.test.ts` |
| `client/src/components/WordCheckForm.tsx` | `client/src/components/__tests__/WordCheckForm.test.tsx` |
| `client/src/components/Chat/Chat.tsx` | `client/src/components/Chat/__tests__/Chat.test.tsx` |

Inside a test, import the subject relatively (`import App from "../App"`)
and mock external modules (e.g. `socket.io-client`, `axios`) with
`vi.mock` / `vi.spyOn`.

References: [Vitest `include`](https://vitest.dev/config/include),
[Jest `testMatch`](https://jestjs.io/docs/configuration#testmatch-arraystring),
[Create React App: filename conventions](https://create-react-app.dev/docs/running-tests/#filename-conventions).

### 8. Testing Requirements
- **When modifying any `.ts`/`.tsx` file in `client/src/`, add or update its test per section 7 and run the client tests**
- Run tests with `make client/test` (never `npm test`/`vitest` directly)
- Lint/format with `make client/lint` and `make client/format`
