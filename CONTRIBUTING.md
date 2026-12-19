# Contributing

Bug reports, ideas, and pull requests are welcome. For anything larger than a small fix, open an issue first so we can agree on the approach.

## Test locally

The tests need no Switch, Bluetooth adapter, or capture card: the server runs against a fake NXBT and the web UI runs in Chromium.

```sh
pip install pytest playwright aiohttp==3.14.5
playwright install --with-deps chromium
python -m pytest tests -q
```

To try the whole stack on your own hardware: `docker compose up -d --build --remove-orphans`.

## Pull requests

- Branch from `main` and keep one topic per pull request.
- All checks must pass (`test`, the three `build` jobs, `gitleaks`). Pull requests are squash-merged by the maintainer.
- Fill in the template: what changed, how you tested it, and whether you tried it on a real console.
- If behavior or a setting changes, update the docs and their Korean pair (`*.ko.md`).

## Real hardware

Test only with your own console and adapter. Never commit or paste tokens, IP addresses, Bluetooth MAC addresses, or pairing data; the Diagnostics text from the web UI is safe to share.
