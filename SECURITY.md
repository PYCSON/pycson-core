# Security Boundary

PYCSON uses a three-layer secret-protection rule.

## Storage

Authentication material must not be stored in source code or in
user-specific absolute paths inside the repository.

Use environment variables or explicitly local, ignored secret storage.

## Git

Secrets and authentication artifacts must not enter Git history.

The repository includes:

- restrictive ignore rules
- a tracked pre-commit secret scanner

## Persistence / Provenance

Provenance must never persist raw authentication secrets.

A raw payload reference may identify a persisted response artifact,
but authentication material must be removed before persistence.

Do not persist:

- authentication cookies
- authorization tokens
- session secrets
- private keys
- complete authentication request headers

Authentication mode may be recorded as metadata, for example:

- anonymous
- authenticated_session

without storing the credential itself.