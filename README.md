# YouTube info API (Vercel, Mumbai region)

Endpoints
- GET /api/health            -> status + deployed yt-dlp version
- GET /api/info?url=<yt url> -> title, thumbnail, direct video/audio links

Optional env vars: API_KEY, ALLOWED_ORIGIN, YT_COOKIES
GitHub secrets for auto-update: API_URL, VERCEL_DEPLOY_HOOK
