#!/usr/bin/env bash
# Tag : <plugin>-v<version>. Notes : section "## <version>" du CHANGELOG.md du plugin.
set -euo pipefail

existing=$(gh api --paginate "repos/$GITHUB_REPOSITORY/releases" --jq '.[].tag_name')
failed=0

for project in plugins/*/pyproject.toml; do
  dir=$(dirname "$project")
  plugin=$(basename "$dir"); plugin=${plugin#endstone-}
  version=$(python3 -c 'import sys, tomllib; print(tomllib.load(open(sys.argv[1], "rb"))["project"]["version"])' "$project")
  tag="$plugin-v$version"

  if grep -qxF "$tag" <<< "$existing"; then
    echo "$tag: already released"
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

  gh release create "$tag" "$wheel" --repo "$GITHUB_REPOSITORY" --target "$GITHUB_SHA" --title "$plugin $version" --notes "$notes"
done

exit "$failed"
