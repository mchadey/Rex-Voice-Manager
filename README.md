# Rex Voice Manager

Standalone voice infrastructure management application.

## Development scope

Dedicated application LXC: 10.0.0.78. Dedicated FusionPBX test server: 10.0.0.9. Other PBX systems are out of scope. No PBX connectivity or writes in Phase 1.

## Phase 1 acceptance criteria

- Docker Compose with independent PostgreSQL and application health checks.
- Secure first administrator setup, password hashing, session management and authenticated dashboard.
- React/TypeScript frontend and FastAPI backend with database migrations.
- Official supplied Rex logo, responsive navigation, light and dark themes.
- No default credentials, committed secrets or publicly exposed database.
- Automated tests and installation documentation.

Status: project charter only; application implementation pending.
