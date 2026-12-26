# RVM provisioning checkpoint — 2026-12-26

- Workspace: `/home/codex/Documents/Codex/2026-12-13/i-want-us-to-proceed-with`.
- Source: `build/backend`, `build/connector`, `build/rvm-frontend-next`.
- Git: extracted workspace, no local repository/commit. Do not initialize over
  another session or promote the older `build/frontend` tree.
- Private branch: `feature/provisioning-execution-20261225` in
  `mchadey/Rex-Voice-Manager`.
- Tested code pushed: `ce41ee3cbc3bcc73644b3e639c74634d4eab56a8`, under
  `candidates/provisioning-execution/`; repository root application unchanged.
- Completed: exact native source read grant verified; bounded IVR-option and
  ring-group-member native activation core, journal, SSH transport, migration
  0013, reviewed activation endpoints and capability-gated frontend controls.
  Fixed unfiltered request-list PostgreSQL parameter typing.
- Tests: three synthetic PHP suites passed on test PBX without native bootstrap;
  SQL/HTTP regression suite and 0013 isolated dump/restore passed; strict SSH
  transport and key tests passed; TypeScript/Vite and browser workflows at
  390/1280px passed. API image built; isolated SSH executable check passed.
- Image: `rvm-native-activation:20261226`, manifest
  `f560a992e9f0a6a05fbf0d3bfbe8e45aac9f2449efd3ba89c7b29b8c6ce51743`.
- Deployment: none. No live PBX writes/runtime reloads. Existing app URL
  `http://10.0.0.78:6050` not health-verified in this milestone.
- Pending: manager-side key enrollment/mounting; verified
  recovery point/isolated PBX restore; real native and telephone acceptance;
  remaining object generation and credentials. Full provisioning is incomplete.
- Access: source-read blocker resolved. No host runtime installation permission
  was added by that grant. Prepare and validate the scoped installer before
  requesting any administrator intervention; no unrestricted sudo.
- Next task: manager-side enrollment and remaining native provisioning handlers using
  `build/docs/NATIVE-ACTIVATION.md`. Keep activation disabled until installed
  and accepted on an isolated PBX. Preserve existing HTTPS/MFA controls.

## Priority and installer milestone

Full provisioning is the top RVM priority: object creation/update, protected
credentials, native configuration generation, runtime application, readback
and real telephone acceptance. Partial database success is not completion.

Implemented `build/scripts/rvm-native-install.py` and native payload enrollment
flags. One OS identity, root-owned code/key restrictions, one exact no-argument
sudo launcher as www-data, tenant-scoped configuration and a durable journal.
Installer refuses active-config replacement or unreviewed key/scope changes.
Private keys stay off the bundle; exact manager/VPN egress IP is required.

Verified shell syntax/ShellCheck, existing and native bundle tests, and a real
installation twice in a disposable networkless Docker container. Verified
root escalation/extra arguments/arbitrary forced commands are denied and a
disabled service never bootstraps FusionPBX. Test image:
`rvm-native-install-test:20261226`. Neither PBX was modified or restarted.
Prior pushed checkpoint: `afe9859d1f6b5c5b0fa91f62385c29d03a810dd1`.
This installer is a prerequisite; full provisioning remains incomplete.
