# GitHub Project Page — Concept (for owner review)

Suggested content for the repository's GitHub page (About section, pinned
description, and release notes template). Nothing here is published yet.

## Repository "About" / short description

> MarwanaOS — a professional Windows desktop environment with specialized
> tools for mathematics teachers: interactive whiteboard, math studio,
> lesson planner, classroom utilities, and more. Public beta.

Topics suggestion: `windows`, `desktop`, `education`, `mathematics`,
`whiteboard`, `python`, `pyinstaller`

## Release notes template (per release)

```markdown
## MarwanaOS <version> — <channel>

**Download:**
- Installer (recommended): `MarwanaOS-Setup-<version>-win-x64.exe`
- Portable: `MarwanaOS-<version>-win-x64.zip`
- SHA-256 checksums are attached for every file.

### Highlights
- …

### Installation
- **Installer:** run `MarwanaOS-Setup-…exe`; installs to Program Files or a
  per-user folder, creates Start Menu / optional desktop shortcuts, and
  registers in Apps & Features for clean uninstall.
- **Portable:** extract the ZIP anywhere and run `MarwanaOS.exe`. No Python
  or admin rights required.

### System requirements
- Windows 10 (64-bit, 1903+) or Windows 11 (64-bit), x64.
- Windows ARM64 runs via x64 emulation (no native ARM64 build).
- 4 GB RAM, ~300 MB disk (installer ~63 MB, ZIP ~90 MB).

### Updating
Signed in-app updates: Settings → Check for Updates → INSTALL UPDATE.
Ed25519-signed manifest + SHA-256-verified package, automatic backup and
rollback. User data in `%LOCALAPPDATA%\MarwanaOS` is never touched.

### Known limitations (beta)
- Public beta — expect rough edges; report issues via GitHub Issues.
- Installer is not Authenticode-signed; Windows SmartScreen may warn.
- Automatic updates require the signed manifest published on `main`;
  until then updates are notification/manual only.

### Data & privacy
All data stays local in `%LOCALAPPDATA%\MarwanaOS`. No telemetry. Network
access is limited to HTTPS update checks against github.com.

### Security
Update manifests are Ed25519-signed; packages verified by SHA-256. Report
security issues privately per SECURITY.md (if added) or via Issues.
```

## Website/download-page checklist (if a page is added later)

- [ ] Prominent "Public Beta" banner
- [ ] Direct links to latest GitHub Release assets (installer + ZIP + checksums)
- [ ] System requirements table (x64; ARM64 = emulation only)
- [ ] Update policy summary + link to docs/release_pipeline.md
- [ ] Beta disclaimer + issue-reporting link
- [ ] Privacy statement (local-only data)
