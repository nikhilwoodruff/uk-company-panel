# Next.js explorer

From the repo root, extract [v1.0](https://github.com/nikhilwoodruff/uk-company-panel/releases/tag/v1.0)'s `uk-company-panel-v1.0.zip` into `local/`. For name search, also extract `browser-39.zip` into `local/browser/`.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r explorer/requirements.txt
.venv/bin/python explorer/prepare.py
npm ci --prefix explorer
.venv/bin/python -m uvicorn api:app --app-dir explorer --host 127.0.0.1 --port 8087
```

In a second terminal run `npm --prefix explorer run dev -- --hostname 127.0.0.1 --port 3087`. Open [the explorer](http://127.0.0.1:3087) or [API docs](http://127.0.0.1:8087/docs). Rebuild the index with prepare.py when the files change.

GitHub Pages builds the same interface with `NEXT_PUBLIC_PAGES=true` and serves the v1 search indexes alongside it. See [deployment](../.github/workflows/pages.yml).
