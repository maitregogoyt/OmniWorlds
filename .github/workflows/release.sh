#!/usr/bin/env bash
# Les anciennes releases ne sont jamais supprimées, et une release ne redevient jamais une pré-release.
# Tag : <plugin>-v<version>. Notes : section "## <version>" du CHANGELOG.md du plugin.
set -euo pipefail

existing=$(gh api --paginate "repos/$GITHUB_REPOSITORY/releases" --jq '.[] | "\(.tag_name) \(.prerelease)"')
failed=0

for project in plugins/*/pyproject.toml; do
  dir=$(dirname "$project")
  plugin=$(basename "$dir"); plugin=${plugin#endstone-}
  version=$(python3 -c 'import sys, tomllib; print(tomllib.load(open(sys.argv[1], "rb"))["project"]["version"])' "$project")
  tag="$plugin-v$version"

  read -r stable _ < "$dir/STABLE"  # "<version> <sha256 du .whl>", lu aussi par la mise à jour automatique

  if grep -qxF "$plugin-v$stable true" <<< "$existing"; then
    gh release edit "$plugin-v$stable" --repo "$GITHUB_REPOSITORY" --prerelease=false
  fi

  if grep -qE "^${tag//./\\.} " <<< "$existing"; then
    echo "$tag: already published"
    continue
  fi

  wheel="$dir/dist/endstone_$plugin-$version-py3-none-any.whl"
  if [ ! -f "$wheel" ]; then
    echo "::error::$tag: missing $wheel"
    failed=1
    continue
  fi

  notes=""
  if [ -f "$dir/CHANGELOG.md" ]; then
    notes=$(tr -d '\r' < "$dir/CHANGELOG.md" | awk -v v="## $version" '$0 == v {on = 1; next} /^## / {on = 0} on')
  fi
  [ -n "$notes" ] || notes="Version $version de $plugin."

  prerelease=true
  [ "$version" != "$stable" ] || prerelease=false
  gh release create "$tag" "$wheel" --prerelease="$prerelease" --repo "$GITHUB_REPOSITORY" --target "$GITHUB_SHA" --title "$plugin $version" --notes "$notes"
done

exit "$failed"
