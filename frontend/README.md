# IntelliCareX Frontend

## Requirements

- Node.js
- npm
- A running IntelliCareX backend

## Development

```bash
npm install
npm run dev
```

Set `VITE_API_BASE_URL` to the backend origin. The default is
`http://127.0.0.1:8000`.

## Validation

```bash
npm run lint
npm run build
```

Feature pages are route-level lazy loaded by `src/App.tsx`. The resource
inventory module uses browser-local demonstration data; it is not tenant-shared
operational inventory. Backend APIs remain authoritative for operational
records and hospital authorization.
