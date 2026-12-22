# MYD Core architecture

MYD Core is a modular monolith. The API layer depends on domain services and repositories; product runtimes remain separate and integrate through versioned APIs/adapters.

## Modules

- Identity: tenants, principals, opaque sessions and token hashing.
- Projects: tenant-scoped project metadata and soft deletion.
- Configuration: tenant/project scopes, version checks and external secret references.
- Modules: validated manifest metadata only; registration never loads or executes module code.
- Storage: tenant namespace, SHA-256 content addressing and authorization on every read.
- Audit: tenant-scoped, append-only-by-API event records; sensitive values and credentials are excluded.

## Persistence

SQLAlchemy 2 is the persistence boundary. SQLite is the local default. PostgreSQL is enabled with the postgres extra. Alembic owns schema evolution; create_all is development-only and disabled in production.

## Trust boundaries

The authenticated session determines tenant_id. Client-supplied tenant identifiers are never used as authorization context. Cross-tenant identifiers should resolve to 404. Secret values are not stored in configuration records.
