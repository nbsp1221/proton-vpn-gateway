#!/usr/bin/env bash
set -euo pipefail

version=$(jq -er .version package.json)
number='(0|[1-9][0-9]*)'
identifier='(0|[1-9][0-9]*|[0-9]*[a-zA-Z-][0-9a-zA-Z-]*)'
if [[ ! $version =~ ^${number}\.${number}\.${number}(-${identifier}(\.${identifier})*)?$ || ${#version} -gt 128 ]]; then
  echo "Invalid container release version: $version" >&2
  exit 1
fi
previous=$(git show HEAD^1:package.json | jq -er .version)
[[ $previous != "$version" ]] || { echo "The release PR must change the gateway version" >&2; exit 1; }

revision=$(git rev-parse HEAD)
tag="v$version"
image="ghcr.io/${GITHUB_REPOSITORY,,}"
unset GATEWAY_IMAGE
if ! docker compose --env-file /dev/null -f compose.yaml config --format json |
  jq -e --arg image "$image:$version" '.services.web.image == $image and .services.egress.image == $image' >/dev/null; then
  echo "compose.yaml must select $image:$version for both web and egress" >&2
  exit 1
fi
if git show-ref --verify --quiet "refs/tags/$tag"; then
  [[ $(git rev-parse "$tag^{commit}") == "$revision" ]] || { echo "Conflicting tag: $tag" >&2; exit 1; }
fi

temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
awk -v title="## $version" '$0 == title { found=1; next } /^## / && found { exit } found { print }' CHANGELOG.md > "$temp/notes.md"
grep -q '[^[:space:]]' "$temp/notes.md" || { echo "Missing changelog for $tag" >&2; exit 1; }

# A successful version push may precede a failed release or latest update.
# Reuse that image only when its source revision matches the merged PR.
release=$(gh api graphql -F owner="${GITHUB_REPOSITORY%/*}" -F repo="${GITHUB_REPOSITORY#*/}" -F tag="$tag" \
  -f query='query($owner:String!, $repo:String!, $tag:String!) { repository(owner:$owner,name:$repo) { release(tagName:$tag) { isDraft } latestRelease { tagName } } }' --jq '.data.repository')
if [[ $(jq -r .release.isDraft <<< "$release") == true ]]; then
  echo "A draft already exists for $tag" >&2
  exit 1
fi
push_image=false
if docker pull "$image:$version" 2>"$temp/pull.log"; then
  actual=$(docker image inspect --format '{{ index .Config.Labels "org.opencontainers.image.revision" }}' "$image:$version")
  [[ $actual == "$revision" ]] || { echo "Conflicting image: $image:$version" >&2; exit 1; }
else
  missing=false
  if grep -Eiq 'manifest unknown|name unknown|manifest for .* not found|: not found$' "$temp/pull.log"; then
    missing=true
  elif grep -Eiq 'denied' "$temp/pull.log"; then
    # GHCR may hide a package that has never been created behind a denial.
    owner=${GITHUB_REPOSITORY%/*}
    kind=$(gh api "users/$owner" --jq .type)
    scope=users
    if [[ $kind == Organization ]]; then scope=orgs; fi
    packages=$(gh api --paginate "$scope/$owner/packages?package_type=container&per_page=100" --jq '.[].name')
    if ! grep -Fxq "${image##*/}" <<< "$packages"; then missing=true; fi
  fi
  if [[ $missing != true || $(jq -r '.release != null' <<< "$release") == true ]]; then
    cat "$temp/pull.log" >&2
    exit 1
  fi
  GITHUB_SHA="$revision" bash scripts/verify-image.sh
  docker tag proton-vpn-gateway:ci "$image:$version"
  push_image=true
fi

# Exercise the release file's defaults, including when resuming a partial publish.
bash scripts/verify-install.sh
if [[ $push_image == true ]]; then
  docker push "$image:$version"
fi

if [[ $(jq -r '.release == null' <<< "$release") == true ]]; then
  latest=$(jq -r '.latestRelease.tagName // ""' <<< "$release")
  flags=(--latest=false)
  if [[ $version == *-* ]]; then
    flags+=(--prerelease)
  elif [[ -z $latest || $(printf '%s\n' "$tag" "$latest" | sort -V | tail -1) == "$tag" ]]; then
    flags=(--latest)
  fi
  gh release create "$tag" compose.yaml --target "$revision" --title "$tag" --notes-file "$temp/notes.md" "${flags[@]}"
fi

if ! gh release download "$tag" --pattern compose.yaml --dir "$temp/assets"; then
  echo "Could not download compose.yaml from $tag to verify the release" >&2
  exit 1
fi
if ! cmp -s compose.yaml "$temp/assets/compose.yaml"; then
  echo "Release $tag contains a different compose.yaml; inspect the published asset" >&2
  exit 1
fi

if [[ $version != *-* ]]; then
  latest=$(gh repo view "$GITHUB_REPOSITORY" --json latestRelease --jq '.latestRelease.tagName // ""')
  if [[ $latest == "$tag" ]]; then
    docker buildx imagetools create --prefer-index=false --tag "$image:latest" "$image:$version"
  fi
fi
