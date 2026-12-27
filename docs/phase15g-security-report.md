# Phase 15G security report

Local inspection found Pillow 13.0.0 installed transitively through Matplotlib. GitHub's reviewed advisory CVE-2026-137940 (GHSA-rr9w-vmjp-9cg9) currently lists versions through 13.0.0 as affected and no patched version. It describes a crash when performing integer ImageMath division or modulo on crafted mode-I pixels. The existing application accepts spreadsheet inputs and the historical source assessment found no ImageMath or TIFF-upload execution path. This is a dependency finding, and the release gate remains open until a supported patch is available and verified. [Reviewed advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)

The CI security job fails on Python advisories or scanner failure, and npm audit fails at moderate or above. The local pip consistency check passed, but pip-audit is absent from the active backend virtual environment. No new package versions were installed. The previous zero npm production findings are historical. Container scanning requires a Docker-enabled host. Existing file-based credentials, same-origin TLS, secure cookies, allowed host/origin validation, request limits and sanitized error handling continue under the 15F production profile. No publishing token, production credential, private storage or runtime artifact is included in the new workflow definitions.

Fresh npm audit failed with DNS ENOTFOUND registry.npmjs.org. No current npm vulnerability count can be reported.

## Hosted security audit correction follow-up

Hosted run 52066191222 reported Pillow 13.0.0 and CVE-2026-137940. The reviewed advisory still lists no patched version. Installed Matplotlib 3.10.8 declares a required dependency on `pillow>=8`; deleting Pillow would leave the environment inconsistent and could break chart rendering and exports. No safe released remediation has been established. Preserve the existing dependency, strict audit and release gate. Reassess once a compatible, supported patched distribution is available. The application source contains no production ImageMath import, and the only direct PIL import is in a chart-output test.

A fresh Python package-index query returned installed and latest Pillow 13.0.0. No dependency version or scanner exception was changed.
