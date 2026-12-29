# phys.csv Frontend

React + TypeScript + Vite workbench for generating and inspecting physics-grounded datasets.

## Local Development

```bash
npm ci
npm run dev
```

Vite runs on port `3000` and proxies `/api` and `/health` to `http://127.0.0.1:8765` (see `vite.config.ts`).

## Production Build

```bash
npm run build
```

Outputs static files to `dist/`, which `backend/app.py` automatically serves at `/` for single-origin deployment.
