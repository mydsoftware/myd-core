# Release 0.1.0 acceptance checklist

## Repository and licensing policy

- [x] Repository visibility remains Public, as explicitly decided by the project owner.
- [x] The repository remains Proprietary; Public visibility does not grant redistribution, modification, or commercial-use rights.
- [ ] Confirm that no credentials, tokens, private customer data, or secret material are present in tracked files, commit history, or release artifacts.

## Required before publishing

- [ ] Full CI green on the exact release commit.
- [ ] SQLite and PostgreSQL migrations pass.
- [ ] Full API integration suite passes on SQLite and PostgreSQL.
- [ ] Docker image build and container startup smoke test pass.
- [ ] Production secret manager and credential rotation plan documented and operationally validated.
- [ ] Rate limiting and bootstrap/system-token abuse controls implemented or protected by a documented deployment control.
- [ ] Backup and restore of PostgreSQL plus object storage tested.
- [ ] Audit retention and tamper-evidence requirements approved and implemented or explicitly accepted as a release limitation.
- [ ] API compatibility and threat model reviewed.
- [ ] Git tag v0.1.0 and GitHub Release published with changelog.

## Known release constraints

The initial implementation is a foundation release, not a security-certified production platform. The open threat-model and deployment gaps must be resolved or explicitly accepted with compensating controls before production use.

Do not report a published release until the v0.1.0 tag and GitHub Release page are independently verified.
