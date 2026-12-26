# careers-support

Private support tickets and transactional notification queue.

Ticket creation and replies store an outbox event in the same transaction. A separate worker runs python -m backend.relay, claims rows in order within each ticket, and posts minimal events to hiring. It backs off after failure and quarantines after twelve attempts. Replay with python -m backend.relay EVENT_ID. Each replay is logged. Reply text stays in support.

## Local development

Use Python 3.12. The following commands run from this repository root.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
make test
make contract
```

The Docker build context is this directory only. Run `docker build -t careers-support:dev .` for an isolated build. To run with other locally released images use `make dev SERVICE=support` in careers-platform. Use the same version of the contracts across development and CI. The provider contract lives in contracts/openapi.json. Run make contract after a deliberate interface change, review compatibility, then run make test. Supply environment variables through the runner. Do not use placeholder values as keys.

Owner group — candidate-operations. Review changes through a pull request with a passing test and build. Update CODEOWNERS with actual team handles before enabling hosted review rules. Keep synthetic test data separate from real applicant information.
