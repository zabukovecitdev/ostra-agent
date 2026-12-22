# Agent instructions

## Prefer existing solutions

Before writing helper logic such as a validator, parser or formatter, look for an existing solution, in this order:

1. The project's dependencies (`pyproject.toml`, `web/package.json`). For example, validate URLs with pydantic's `HttpUrl`, not by hand with `urllib.parse`.
2. The standard library.
3. A well-known package. Ask before adding a new dependency.

Write custom logic only when nothing fits, and say why in the code or the PR.
