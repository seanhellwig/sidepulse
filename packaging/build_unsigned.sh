#!/bin/bash
# Build a local verification PKG without Developer ID signing or notarization.
#
# The result is NOT distributable: Gatekeeper blocks it on any other Mac and it
# cannot be notarized. Use packaging/build_macos_pkg.sh with signing identities
# for a release build.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"

# Cleared so an unsigned build stays unsigned even when release identities are
# exported in the caller's environment.
unset APP_SIGN_IDENTITY INSTALLER_SIGN_IDENTITY NOTARY_PROFILE

ALLOW_UNSIGNED=1 exec "$ROOT_DIR/packaging/build_macos_pkg.sh" "$@"
