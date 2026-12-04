# Nigeria Petrol Price Watch: web

Next.js (App Router, TypeScript) dashboard. It reads **only** the `mart.*` views, through the
read-only `web_reader` database role created by `python -m pipeline.setup`.

Use Node.js 26 LTS (`.nvmrc` pins the required major):

```bash
nvm install
nvm use
```

```bash
cp .env.example .env.local     # set DATABASE_URL_READONLY
npm ci
npm run dev                    # http://localhost:3000
```

| Command | What it does |
|---|---|
| `npm run typecheck` | TypeScript, no emit |
| `npm test` | Unit tests (offline) |
| `SMOKE_URL=http://localhost:3000 npm test` | Also checks a running site: pages, map, 404, CSV |
| `npm run build && npm start` | Production build (needs the database) and server |

Pages are built statically and refreshed daily (`revalidate = 86400`). `next build` queries the
database, so `DATABASE_URL_READONLY` must be set wherever you build.

Map boundaries: Natural Earth (public domain), simplified, in `data/ng-states.json`.
