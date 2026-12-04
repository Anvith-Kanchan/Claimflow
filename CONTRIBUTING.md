# Contributing

Thanks for taking an interest in ClaimFlow.

## Development workflow

1. Create a focused branch from `main`.
2. Keep changes scoped and document any API contract changes.
3. Add or update tests for every business rule and permission change.
4. Run `pytest -q` in `backend/` and `npm run build` in `frontend/`.
5. Open a pull request with the problem, solution, test evidence and any trade-offs.

## Code expectations

- Keep HTTP concerns in route handlers and business rules explicit.
- Enforce authorization on the server; UI state is not a security boundary.
- Preserve claim history when changing workflow behavior.
- Never commit secrets, real customer data or local database files.
- Prefer simple solutions that can be explained and tested.
