# Threat model — initial

## Assets

Tenant records, principal/session credentials, project metadata, configuration values and references, module manifests, and stored objects.

## Threats and controls

- Missing authentication: domain endpoints use a fail-closed bearer dependency.
- Token disclosure: only SHA-256 token digests are persisted; raw tokens are returned once at issuance.
- Cross-tenant access: principal tenant is applied to resource queries; foreign resources should be indistinguishable from absent resources.
- Bootstrap abuse: bootstrap requires a separately configured secret and is disabled when absent; bootstrap is one-time.
- Secret leakage: secret configuration stores references only and suppresses value output. System-scope writes additionally require a separate system token.
- Path traversal: storage paths use server-generated tenant IDs and content hashes, never user filenames.
- Oversized uploads: request bytes are capped by configuration.
- Malicious module manifests: manifests are metadata only and are never imported or executed.
- Audit data leakage: audit reads are owner-only and tenant-scoped; event metadata excludes secret values, secret references, bearer tokens, and file contents.

## Known gaps before production

No rate limiting or lockout for bootstrap/authentication; system-token rotation and dual-control procedures are not implemented; no dedicated service-principal authorization model; no storage encryption-at-rest/key management; no external immutable audit sink or tamper-evident retention controls; no concurrency-safe bootstrap transaction across multiple workers; no hardened PostgreSQL deployment profile; no complete cross-tenant security test matrix. Production deployment must not treat this initial release as security-certified.
