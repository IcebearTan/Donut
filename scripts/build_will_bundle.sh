#!/usr/bin/env bash
set -euo pipefail

# Dedicated Will Campus Edition builder.
# Physically isolated from Donut (`~/portal-fe-build`, `portal-release.tar.gz`,
# and `couple-portal.service` are NEVER touched by this script).

export PATH="$HOME/.npm-global/bin:$PATH"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
BUILD_DIR="$HOME/will-portal-fe-build"
WEBSITE_BUILD_DIR="$HOME/will-website-build"
STAGE="$HOME/will-release-stage"
OUT_BUNDLE="${1:-/mnt/d/My Projects/Will/will-release.tar.gz}"

echo "=== [1/3] Building Will Campus frontend (VITE_EDITION=will, tsc + vite) ==="
mkdir -p "$BUILD_DIR"

NEED_INSTALL=0
if [ ! -d "$BUILD_DIR/node_modules" ]; then
  if [ -d "$HOME/portal-fe-build/node_modules" ] && cmp -s "$REPO_DIR/frontend/package.json" "$HOME/portal-fe-build/package.json"; then
    echo "Copying cached node_modules from portal-fe-build (read-only)..."
    cp -a "$HOME/portal-fe-build/node_modules" "$BUILD_DIR/node_modules"
  else
    NEED_INSTALL=1
  fi
elif ! cmp -s "$REPO_DIR/frontend/package.json" "$BUILD_DIR/package.json"; then
  NEED_INSTALL=1
fi

cp "$REPO_DIR/frontend/package.json" "$BUILD_DIR/"
cp "$REPO_DIR/frontend/tsconfig.json" "$BUILD_DIR/"
cp "$REPO_DIR/frontend/vite.config.ts" "$BUILD_DIR/"
cp "$REPO_DIR/frontend/index.html" "$BUILD_DIR/"
rm -rf "$BUILD_DIR/src" "$BUILD_DIR/public"
cp -r "$REPO_DIR/frontend/src" "$BUILD_DIR/src"
cp -r "$REPO_DIR/frontend/public" "$BUILD_DIR/public"

cd "$BUILD_DIR"
if [ "$NEED_INSTALL" -eq 1 ]; then
  echo "Installing frontend dependencies..."
  pnpm install
fi

VITE_EDITION=will pnpm build

if [ -d "$REPO_DIR/website" ]; then
  echo "=== [2/3] Building Will Official Website (website/, tsc + vite) ==="
  mkdir -p "$WEBSITE_BUILD_DIR"
  if [ ! -d "$WEBSITE_BUILD_DIR/node_modules" ]; then
    if [ -d "$BUILD_DIR/node_modules" ]; then
      echo "Reusing cached node_modules from will-portal-fe-build..."
      cp -a "$BUILD_DIR/node_modules" "$WEBSITE_BUILD_DIR/node_modules"
    else
      cp "$REPO_DIR/website/package.json" "$WEBSITE_BUILD_DIR/"
      (cd "$WEBSITE_BUILD_DIR" && pnpm install)
    fi
  fi
  cp "$REPO_DIR/website/package.json" "$WEBSITE_BUILD_DIR/"
  cp "$REPO_DIR/website/tsconfig.json" "$WEBSITE_BUILD_DIR/"
  cp "$REPO_DIR/website/vite.config.ts" "$WEBSITE_BUILD_DIR/"
  cp "$REPO_DIR/website/index.html" "$WEBSITE_BUILD_DIR/"
  rm -rf "$WEBSITE_BUILD_DIR/src" "$WEBSITE_BUILD_DIR/public"
  cp -r "$REPO_DIR/website/src" "$WEBSITE_BUILD_DIR/src"
  cp -r "$REPO_DIR/website/public" "$WEBSITE_BUILD_DIR/public"
  (cd "$WEBSITE_BUILD_DIR" && pnpm build)
fi

echo "=== [3/3] Packing clean Will Campus release bundle (no Donut-only skills/data/secrets) ==="
rm -rf "$STAGE"
mkdir -p "$STAGE/frontend"
cp -r "$REPO_DIR/backend" "$STAGE/backend"
rm -rf "$STAGE/backend/data" "$STAGE/backend/tests" "$STAGE/backend/__pycache__" "$STAGE/backend/app/__pycache__"
find "$STAGE/backend" -type d -name '__pycache__' -exec rm -rf {} +
find "$STAGE/backend" -type f -name '*.pyc' -delete
find "$STAGE/backend" -type f \( -name '*.py' -o -name '*.txt' \) -exec sed -i 's/\r$//' {} +

if [ -d "$REPO_DIR/openclaw-skills" ]; then
  cp -r "$REPO_DIR/openclaw-skills" "$STAGE/openclaw-skills"
  rm -rf "$STAGE/openclaw-skills/reimbursement-manager"
  rm -f "$STAGE/openclaw-skills/workbench-builder/tools/reimbursement_cli.py"
  find "$STAGE/openclaw-skills" -type d -name '__pycache__' -exec rm -rf {} +
  find "$STAGE/openclaw-skills" -type f -name '*.pyc' -delete
  find "$STAGE/openclaw-skills" -type f \( -name '*.py' -o -name '*.md' \) -exec sed -i 's/\r$//' {} +
fi
if [ -f "$REPO_DIR/scripts/sync_openclaw_skills.py" ]; then
  mkdir -p "$STAGE/scripts"
  cp "$REPO_DIR/scripts/sync_openclaw_skills.py" "$STAGE/scripts/sync_openclaw_skills.py"
  sed -i 's/\r$//' "$STAGE/scripts/sync_openclaw_skills.py"
fi

cp -r "$BUILD_DIR/dist" "$STAGE/frontend/dist"
if [ -d "$WEBSITE_BUILD_DIR/dist" ]; then
  mkdir -p "$STAGE/website"
  cp -r "$WEBSITE_BUILD_DIR/dist" "$STAGE/website/dist"
fi
# Strip Donut-only manifest & icons from Will static bundle
rm -f "$STAGE/frontend/dist/manifest.webmanifest"
# Update sw.js cache name & precache URLs for Will edition so it never collides with Donut
if [ -f "$STAGE/frontend/dist/sw.js" ]; then
  sed -i 's/donut-portal-shell-/will-portal-shell-/g' "$STAGE/frontend/dist/sw.js"
  sed -i "s|'/manifest.webmanifest'|'/manifest-will.webmanifest'|g" "$STAGE/frontend/dist/sw.js"
  sed -i "s|'/icons/icon-192.png'|'/brand/icon-192.png'|g" "$STAGE/frontend/dist/sw.js"
  sed -i "s|'/icons/icon-512.png'|'/brand/icon-512.png'|g" "$STAGE/frontend/dist/sw.js"
  sed -i "s|'/icons/apple-touch-icon.png'|'/brand/apple-touch-icon.png'|g" "$STAGE/frontend/dist/sw.js"
  sed -i 's/\r$//' "$STAGE/frontend/dist/sw.js"
fi

mkdir -p "$(dirname "$OUT_BUNDLE")"
tar -czf "$OUT_BUNDLE" -C "$STAGE" .
ls -lh "$OUT_BUNDLE"
