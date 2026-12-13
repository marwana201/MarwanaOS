# WP-MARWANAOS-PREVIEW-01 · Readiness Report (combined)

## Repo A — MarwanaOS Desktop
- **State:** `main` @ `1c6f1d5`, 558 uncommitted paths (localization + features, all preserved).
- **Version:** `1.0.0-beta.5`; build tooling exists (`tools/build_release.ps1 -DistPath`, installer, arm64).
- **Built:** nothing this phase. **Tested:** static audit only; runtime items all NOT RUN.
- **Verdict: GO WITH LIMITATIONS** — preview build not produced; runtime verification incomplete; 558 paths uncommitted.

## Repo B — marwanaos-website
- **State:** `main` @ `f66a3a4`, 18 uncommitted paths (NEXT-01 mailto + feedback copy + reports).
- **Preview path prepared:** push work to `preview/next-01` branch → Cloudflare Pages branch preview URL; production `main` untouched.
- **Verdict: GO WITH LIMITATIONS** — content ready; deployment not executed.

## Publicatievoorstel (requires your explicit authorization)

### Website (lowest risk, do first)
1. `cd marwanaos-website`
2. `git checkout -b preview/next-01`
3. `git add -A && git commit` (18 paths: NEXT-01 + WP-WEB-04 leftovers + this report)
4. `git push -u origin preview/next-01`
5. Cloudflare Pages auto-builds branch preview → expected URL `https://<branch-hash>.marwanaos-website.pages.dev` (exact hash shown in Cloudflare dashboard).
6. Review preview; if good, merge to `main` later for production.

### Desktop
1. Decide: commit the 558 paths on `main` (or a `preview/desktop-next` branch) — required before any distributable build.
2. Decide preview version identifier (proposal: `1.0.0-preview.1` in `version.json`; keeps `beta.5` artifacts untouched, stable channel unchanged).
3. Run `tools/build_release.ps1 -DistPath dist_preview` (+ installer script if supported) locally.
4. Run remaining runtime checks (NL pass, persistence, WebView, Connected, pytest if installable).
5. Only then: GitHub preview release or Actions artifact on `marwana201/MarwanaOS`.

## Hard boundaries respected
No commits, pushes, releases, tags, deployments, or stable-channel changes in either repo. No cross-repo file copying. All pre-existing modifications preserved.

## What I need from you
1. Authorization to commit + push `preview/next-01` for the website.
2. Decision on desktop: commit strategy for 558 paths + preview version string.
3. Whether to install pytest for the regression suite.
