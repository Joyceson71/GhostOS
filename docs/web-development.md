# GhostOS web development

GhostOS includes Node.js, npm, Git, GitHub CLI, Python, build tools and Firefox.
The optional user-local toolkit adds pnpm, TypeScript, formatting, linting,
Vite/Next.js scaffolders, Supabase CLI, Vitest, Playwright and TSX.
Install explicitly from a trusted checkout:

    bash scripts/setup-webdev.sh --extensions

The installation lives under `~/.local/share/ghostos/webdev` (or XDG_DATA_HOME)
with command links in ~/.local/bin. Existing command paths are not overwritten.
Supabase CLI is an npm project dependency, not an unsupported npm global install.
The toolkit does not include database credentials or perform account login.

## Project-local dependencies

    create-next-app ~/Projects/my-app --ts --tailwind --eslint --app --src-dir --use-npm --yes
    cd ~/Projects/my-app
    npm install @supabase/supabase-js
    npm run dev

For a lightweight React-only project:

    create-vite ~/Projects/my-react-app --template react-ts
    cd ~/Projects/my-react-app
    npm install
    npm run dev

Install project-specific ESLint, Prettier, Vitest or Playwright versions as
dev dependencies rather than relying on a machine-wide configuration.
Use `npx playwright install chromium` when browser automation is needed.
Arch is not an officially supported Playwright host; missing system
libraries may require manual installation. Do not disable browser sandboxing
to work around errors. Hosted Supabase can be used without Docker. The full
local Supabase stack requires a supported container runtime and is not
installed by this setup. No database or server is started at login.

VS Code includes built-in HTML/CSS/JavaScript/TypeScript support. Optional
extensions add ESLint, Prettier, Tailwind IntelliSense, REST Client, GitLens,
path completion and HTML tag renaming. GhostOS colors/icons remain active.

## Reproducible toolkit

The optional toolkit now installs from committed exact versions and an npm
lockfile using npm ci on a fresh directory. Existing manifests are preserved;
a different local toolkit requires manual review rather than silent upgrades.
Inspect the installed versions and launcher links without invoking scaffolders:

    bash scripts/setup-webdev.sh --check

In particular, create-vite is not executed as a version probe because that
can create a project in the working directory. Lockfile integrity metadata
is checked offline; this is not a vulnerability audit of the dependencies.

## Toolkit 1.1.0 security remediation

The shared toolkit temporarily excludes Vercel CLI. The previous
68.6.0 pin, registry release 68.9.0 (including a freshly resolved lock)
and npm-suggested 65.2.0 all retained critical/high findings. The
ten remaining direct pins are unchanged, with a freshly resolved
227-entry lock and zero findings in the observed npm advisory response.
Vercel deployment through its web dashboard remains independent of
the local shared toolkit. Reintroduce the CLI only after a compatible
version passes the audit and smoke tests; do not install it through
this toolkit in the meantime.

New setup uses a fresh staging directory, a clean npm environment,
npm ci with lifecycle scripts disabled, then executes only the pinned
pnpm and esbuild native setup entry points in a network-isolated
Bubblewrap environment. An unsupported sandbox or failed setup
aborts; no unsandboxed fallback. The staged metadata and launcher
inventory are checked before publication. This is not proof that
dependency code is benign; version and advisory checks are limited.

Existing toolkits and command links are not automatically migrated,
and may still contain the vulnerable Vercel tree. Do not use the
old Vercel CLI on untrusted inputs. Review and back up the old
toolkit and its launcher links before replacing it. A different
existing manifest is deliberately refused by setup; this avoids
silently removing an existing deployment workflow.
