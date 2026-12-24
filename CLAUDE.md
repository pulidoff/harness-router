# Project rules for Claude Code

- Language: Python 3.12, managed with uv.
- Secrets live only in .env (never commit, never print or read it).
- Keep a running cost log in COSTS.md; note every paid API or GPU session.
- Destroy any rented GPU instance when a session ends.
- Private data goes only through local or rented open models, never third-party APIs.
