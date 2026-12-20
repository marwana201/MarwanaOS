# MS-06b — Package Manifest and Identity

## Identity status: BLOCKED — awaiting Partner Center

The publisher CN (`CN=...`) is explicitly unavailable. No placeholder,
temporary or fictional identity is used anywhere in production config.

## Configuration surface

`release-config.json` → `store` section (all optional until registration):

| Key | Purpose | Current value |
|---|---|---|
| `package_name` | Identity Name / family prefix | `MarwanaOS` (default) |
| `publisher_cn` | Identity Publisher | **MISSING → blocker** |
| `publisher_display_name` | PublisherDisplayName | **MISSING → blocker** |
| `display_name` | DisplayName | `MarwanaOS` |
| `description` | VisualElements description | default text |
| `package_family` | Expected family for channel detection | unset → all packaged = `unknown` |
| `min_os_version` / `max_os_tested` | TargetDeviceFamily | `10.0.17763.0` / `10.0.26300.0` |

Env overrides: `MARWANAOS_MSIX_PUBLISHER`,
`MARWANAOS_STORE_PACKAGE_FAMILY`, `MARWANAOS_STORE_PACKAGE_NAME`.

## Manifest content (when identity present)

- `Identity`: Name=`MarwanaOS`, Publisher=CN, Version=Appx 4-part,
  ProcessorArchitecture=x64|arm64|x86
- `Properties`: DisplayName, PublisherDisplayName,
  Logo=Assets/StoreLogo.png
  (`AllowExternalContent` was removed in MS-06y: the package is fully
  self-contained — all payload ships inside the `.msix` — and the
  declaration marks it as an external-location/sparse package that
  standard `Add-AppxPackage` refuses with `0x80073CF9`, observed in
  MS-06x run 50651912611. The flag originated in the MS-04 prototype,
  which was only ever installed via `Add-AppxPackage -Register
  -ExternalLocation`; it was never needed for the final package.)
- `Resources`: `<Resource Language="nl-NL" />` then
  `<Resource Language="en-US" />` (see "Resource languages" below)
- `Dependencies`: Windows.Desktop 10.0.17763.0 → 10.0.26300.0
- `Application`: MarwanaOS.exe, `Windows.FullTrustApplication`,
  VisualElements + `desktop:windows.startupTask` (Enabled=false —
  startup integration deferred to packaged validation)
- `Capabilities`: runFullTrust, internetClient, internetClientServer,
  privateNetworkClientServer (same set proven in MS-04)

### Resource languages (MS-06aa/MS-06ab)

The generated manifest declares concrete BCP-47 resource languages:
`<Resource Language="nl-NL" />` followed by
`<Resource Language="en-US" />`. `x-generate` was removed in MS-06ab:
it is a Visual Studio *source-manifest* token that VS expands at
build time; MarwanaOS generates `AppxManifest.xml` directly and feeds
it to makeappx, so the token shipped literally and Windows package
registration rejected it (`0x80070057`, MS-06z run 50653135133).

`nl-NL` is listed first because it is the package default resource
language and matches the application's canonical default (`nl` —
`DEFAULT_LANGUAGE` in `core/i18n.py`, Dutch-first locale policy). The
first `<Resource>` entry is what Windows uses as the package's default
language; `en-US` is included second so English is covered as an
additional supported resource language. This covers both application
locales (`nl`, `en` in `SUPPORTED_LANGUAGES`).

Note the distinction: package `<Resource>` declarations govern
**Windows-level resource resolution** (which language resources the OS
selects for the package). They do not drive the application's runtime
UI localization, which is handled by `core/i18n.py` loading
`locales/*.json` and is unaffected by this declaration.

See `docs/MS06AA_*` audit reports for the full investigation.

## Validation

`validate_manifest_file()` runs the MS-06a static gate:
XML parse, Identity attrs, arch sanity, Properties/DisplayName,
Dependencies/TargetDeviceFamily. Errors block; warnings inform.
`check_package_assets()` verifies the three required PNGs exist.

## What unblocks it

1. Owner registers publisher in Partner Center → obtains CN +
   PublisherDisplayName + package family name.
2. Owner sets `store.*` in release-config.json (or env vars).
3. `tools/msix_build.py --bundle <dist> --out <dir>` then renders,
   validates and stages the full layout; `makeappx pack` is a later,
   separately authorized step.
