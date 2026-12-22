# AGENTS.md

Instructions for AI coding agents (and humans) working on this repository.

## Project

Asynchronous Python client for the local HTTP API (v1 and v2) of the
go-eCharger. No dependency on Home Assistant; used by the integration
[homeassistant-goecharger](https://github.com/cathiele/homeassistant-goecharger).
Published on PyPI.

## References

- go-e API v1: [goecharger/go-eCharger-API-v1](https://github.com/goecharger/go-eCharger-API-v1)
- go-e API v2: [goecharger/go-eCharger-API-v2](https://github.com/goecharger/go-eCharger-API-v2),
  keys per firmware in `API_KEYS_FIRMWARE/`
- [Integration Quality Scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/),
  rules that concern a library: `async-dependency`, `inject-websession`,
  `strict-typing`
- Home Assistant skill [`ha-integration-knowledge`](https://github.com/home-assistant/core/blob/dev/.claude/skills/ha-integration-knowledge/SKILL.md)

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
- Never commit personal data. Fixtures are real recordings, anonymized with
  `scripts/record_status.py`.
- Code comments, commits, PRs and docs are in English.

## Testing

- `ruff format --check`, `ruff check`, `mypy` (strict) and `pytest` with
  100 % coverage, as in CI.
- Change an existing test only when the change makes it fail on purpose.
- New keys or setters get parse and client tests (with `tests/fake_charger.py`).
- Check new values with a real charger when possible.

## Release

- Version in `pyproject.toml`; GitHub release with tag `v<version>`;
  PyPI publishes with Trusted Publishing. Release notes list the changes.
- The integration updates the library in its own `chore:` PR.

## Contributions

- One branch and one PR per feature or fix; branch `<type>/<kebab-case>`.
- PR title with a conventional prefix; body with `## Problem`, `## Change`,
  `## Compatibility`, `## Testing`.
