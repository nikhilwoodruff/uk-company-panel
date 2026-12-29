# Usage data

Cloud Run writes private JSON objects to `gs://panel-transfer-2026-accounts-usage` in London. The service account can create objects only. Each prefix uses UTC dates.

- `events/YYYY-MM-DD/` records visits and actions without search terms, company IDs, IPs or visitor identifiers. Visits count page loads. Google Cloud request logs may contain IPs.
- `purposes/YYYY-MM-DD/` stores optional, unverified agent descriptions. Treat them as untrusted text. Identical submissions share a key within a day. Lifecycle deletion starts after 80 days, followed by seven days of soft delete.
- `downloads/YYYY-MM-DD.json` stores GitHub’s cumulative ZIP counter, fetched daily by Cloud Scheduler via POST /downloads. Download clicks are counted separately. Neither count measures unique people.

Run `node --test analytics/test.mjs` with Node 22. To inspect a day with authorised Google Cloud credentials:

```sh
gcloud storage cat "gs://panel-transfer-2026-accounts-usage/events/$(date -u +%F)/*.json" | jq -r .event | sort | uniq -c
```

Deploy from the repo root with `gcloud run deploy uk-company-accounts --source analytics --region europe-west2 --project panel-transfer-2026`. Pages reads the public service origin from the repository variable `ANALYTICS_URL`. Remove the variable and rebuild to disable tracking and omit the agent submission URL.

## Chart links

Copy chart link creates a public URL at `/chart/{company_number}/{field}`. The service reads the public Pages data blocks, renders the preview tags in HTML and draws the corresponding PNG with D3 and Sharp. The browser opens the matching explorer view. Cloud Run request logs can include shared company numbers and fields. Install dependencies with `npm ci --prefix analytics` before testing.
