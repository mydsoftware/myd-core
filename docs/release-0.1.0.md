# Release 0.1.0 acceptance checklist

## Required before publishing

- [ ] Repository visibility changed to Private if that remains the intended policy.
- [ ] Full CI green on the exact release commit.
- [ ] SQLite and PostgreSQL migrations pass.
- [ ] Full API integration suite passes on SQLite and PostgreSQL.
- [ ] Docker image build and container startup smoke test pass.
- [ ] Production secret manager and credential rotation plan documented.
- [ ] Rate limiting and bootstrap/system-token abuse controls reviewed.
- [ ] Backup and restore of PostgreSQL plus object storage tested.
- [ ] Audit retention and tamper-evidence requirements approved.
- [ ] API compatibility and threat model reviewed.
- [ ] Git tag v0.1.0 and GitHub Release published with changelog.

## Known release constraints

The current GitHub connector supports repository content and workflow operations but does not expose create-tag or create-release actions in this session. Do not report a published release until the tag and release page are verified.
