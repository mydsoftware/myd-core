# Changelog

All notable changes to MYD Core are documented here.

## 0.1.0 — implementation baseline (unreleased)

- Added modular FastAPI Control Plane with versioned REST API and OpenAPI.
- Added tenant identity, principals, roles, bearer sessions, bootstrap and session revocation.
- Added tenant-scoped project registry and cursor pagination.
- Added system/tenant/project configuration scopes, precedence, secret references and optimistic concurrency.
- Added metadata-only module registry with manifest hashing.
- Added tenant-scoped content-addressed storage with integrity verification.
- Added idempotency records for retryable create/write operations.
- Added tenant-scoped audit events and owner-only audit listing.
- Added SQLite and PostgreSQL Alembic migration support.
- Added Dockerfile, PostgreSQL Compose baseline, CI and security tests.

This version is an implementation baseline, not a production security certification. A GitHub Release/Tag has not yet been published.
