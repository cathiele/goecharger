# AGENTS.md

Instructions for AI coding agents (and humans) working on this repository.
Explicit instructions of the user in the chat take precedence.

## Project

Asynchronous Python client for the local HTTP API (v1 and v2) of the
go-eCharger. No dependency on Home Assistant; used by the integration
[homeassistant-goecharger](https://github.com/cathiele/homeassistant-goecharger).
Published on PyPI.

## References

- go-e API v1: [goecharger/go-eCharger-API-v1](https://github.com/goecharger/go-eCharger-API-v1)
- go-e API v2: [goecharger/go-eCharger-API-v2](https://github.com/goecharger/go-eCharger-API-v2),
  keys per firmware in `API_KEYS_FIRMWARE/`
- [Integration Quality Scale](https://contributors.home-assistant.io/core/quality-scale/),
  rules that concern a library: `async-dependency`, `inject-websession`,
  `strict-typing`
- Home Assistant skill [`ha-integration-knowledge`](https://github.com/home-assistant/core/blob/dev/.claude/skills/ha-integration-knowledge/SKILL.md)

## Commands

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e . --group dev
ruff format --check src tests scripts
ruff check src tests scripts
mypy                                       # strict
pytest --cov --cov-report=term-missing     # 100 % coverage
python -m build && twine check --strict dist/*   # needs: pip install build twine
```

## Principles

- Typed results: `ChargerStatus` and enums, not raw values.
- A key the charger does not send is `None`: older firmware keeps working.
- The caller passes the `aiohttp` session.
- Values and requests stay stable; the integration checks its values with
  its own tests.
- **No breaking changes (preferred).** Public fields, methods, enums and
  their values stay. A breaking change needs a specific reason and explicit
  approval; it then needs a new major version (minor while below 1.0) and
  MUST be named in the PR title (e.g. `feat!: BREAKING CHANGE - rename
  ChargerStatus.current`), in a `## Breaking change` section of the PR
  description and in the release notes.
- Semantic versioning.
- Supported versions follow Home Assistant: the Python versions and the
  lowest `aiohttp` of the Home Assistant releases of about the last year.
  Raise them in their own PR and remove code for older versions.
- **No drive-by fixes.** An unrelated problem found on the way is reported
  and fixed, if at all, in its own commit and PR.
- Docs follow the code in the same change: README (methods, fields) and
  this file.
- Code comments, commits, PRs and docs are in English.

## Code

- Comments are short and explain why, not what.
- Keep `try` blocks small: only the call that can fail.
- No `# pragma: no cover`: remove code that cannot be reached, test the rest.

## Security and privacy

- Never commit secrets or personal data (serial number, SSID, MAC, IP,
  RFID cards, cloud tokens).
- Fixtures are real recordings, anonymized with `scripts/record_status.py`,
  never invented; note when and from which firmware they were recorded.
- Check values before they are sent to the charger (range, finite
  numbers); raise `ValueError` without sending anything.

## Testing

- `ruff format --check`, `ruff check`, `mypy` (strict) and `pytest` with
  100 % coverage, as in CI (see Commands).
- Every fix and feature gets a test that fails without the change; check
  that it does.
- Tests guard against breaking things. Change an existing test only when
  the change makes it fail on purpose, and say so in the commit. Never
  delete, skip or weaken a test to get green.
- Think of the edge cases: charger unreachable, timeout, an answer that is
  not JSON, missing or `None` values, unknown values of newer firmware,
  values out of range, API v1 and v2.
- No branches in tests: split them or use `pytest.mark.parametrize`.
- New keys or setters get parse and client tests (with `tests/fake_charger.py`).
- Check new values with a real charger when possible.

## Release

- Version in `pyproject.toml`; GitHub release with tag `v<version>`;
  PyPI publishes with Trusted Publishing. Release notes list the changes.
- The integration updates the library in its own `chore:` PR.

## Contributions

- AI agents do not open PRs or issues and do not post comments on their
  own: they prepare the branch and the text, a human reviews and sends it.
- One branch and one PR per feature or fix; branch `<type>/<kebab-case>`.
- PR title with a conventional prefix; body with `## Problem`, `## Change`,
  `## Compatibility`, `## Testing`.
