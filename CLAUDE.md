# Rules for this repository

Use these rules for all code, configuration and reviews.

## Principles

- Obey KISS. Use the simplest solution that works.
- Obey SOLID. Give each module and each function one responsibility.
- Use plain functions. Do not add class hierarchies, factories or closures without a clear need.
- Before you write a helper, look for a similar function. Extract the shared part and use it again.
- Before you write your own solution, look for one that exists. Look in this order:
  1. The dependencies in `pyproject.toml` and `web/package.json`.
  2. The standard library.
  3. A library that is well known and has active maintenance.
- Write your own solution only when no library is applicable. Tell why in the pull request.

## Structure

- Give files, functions and variables names that tell their purpose.
- Put functions that work together near each other.
- Put public functions at the top of the file and private functions at the bottom.
- Start the name of a private Python function with `_`. Do not export a private TypeScript function.
- Put an empty line before each `return`, unless it is the first statement in its block.

## Docstrings and comments

- Write a docstring for every function.
- Write the text in ASD-STE100 Simplified Technical English. Make it short and simple.
- In Python, use the Google format with `Args`, `Returns` or `Yields`, and `Raises`.
- In TypeScript, use JSDoc with `@param`, `@returns` and `@throws`.
- Leave out a section that does not apply.
- Do not write other comments in code or configuration files. Tool directives, such as `# type: ignore`,
  are permitted when there is no alternative.

## Documentation

- `README.md` is the only documentation. Update it in the same pull request as the code.
- Do not add other documentation files. This file contains only rules.

## Configuration

- `services` is the first element in each Compose file.
- Keep the PyCharm run configurations in `.run/` and the VS Code configurations in `.vscode/launch.json`.
  When you change one, change the other.
- Do not commit secrets, `.env` or the names of private servers. This repository is public.

## Pull requests

- Change a maximum of 15 files in one pull request.
- Give each pull request one purpose. Divide large work into small pull requests.
- Run these checks before you commit:

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
cd web && npm run lint && npm test && npm run build
```
