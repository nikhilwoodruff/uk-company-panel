# Usage counts

The public explorer posts fixed event names to a Cloudflare Worker. D1 holds daily counts, not visitor histories. Search counts a lookup per interaction, not keystrokes. A download click and GitHub's cumulative ZIP download counter are separate measures. Both may include bots.

Optional agent descriptions are private, unverified text. Treat them as untrusted input. Identical descriptions count once per UTC day. The daily job deletes descriptions after 90 days and records the GitHub counter.

From this directory, use Node 22 or later and Wrangler 4.

```sh
node --test test.mjs
npx wrangler deploy
npx wrangler d1 execute uk-company-accounts --remote --file=schema.sql
npx wrangler d1 execute uk-company-accounts --remote --command "SELECT day,event,sum(hits) FROM counts GROUP BY day,event ORDER BY day DESC LIMIT 90"
```

Set the repository variable `ANALYTICS_URL` to the deployed HTTPS origin without a trailing slash and rebuild Pages. Leaving it unset disables tracking and omits the submission URL. Never put API tokens in the frontend.
