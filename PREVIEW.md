# Preview the website locally

From this folder, one command:

```bash
python3 deploy/web/build-tools.py && python3 deploy/web/build-pages.py && /home/nkls/Schreibtisch/Home-Lab/werkzeuge/catknows/.venv/bin/python -m uvicorn catknows.dashboard:app --host 127.0.0.1 --port 8771
```

Then open http://127.0.0.1:8771/ (also `/skool-mcp`, `/skool-api`, `/tools`, `/faq`,
`/sitemap.xml`, `/llms.txt`). Stop with Ctrl+C.

- It uses the Python of the existing local catknows install and only reads
  from it. Any Python with `starlette` and `uvicorn` works too.
- Only the public pages work. Sign-in and "Connect Skool" need Keycloak and
  are not part of the preview.
- The landing shows the numbers it was published with (no
  `/var/lib/catknows-web/numbers.json` here).
- Port 8771 was free on 20.12.2026; any free port works.
