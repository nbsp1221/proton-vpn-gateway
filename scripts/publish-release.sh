#!/usr/bin/env bash
set -euo pipefail

digests=${1:?Pass the directory containing the native image digests}
version=$(jq -er .version package.json)
tag="v$version"
image="ghcr.io/${GITHUB_REPOSITORY,,}"
revision=$(git rev-parse HEAD)

[[ "$version" =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]]
[[ $(git show HEAD^1:package.json | jq -r .version) != "$version" ]]
[[ $(jq -r .version web/package.json) == "$version" ]]
[[ $(python3 -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"])') == "$version" ]]

if git show-ref --verify --quiet "refs/tags/$tag"; then
  [[ $(git rev-parse "$tag^{commit}") == "$revision" ]] || {
    echo "Conflicting Git tag $tag" >&2
    exit 1
  }
fi

unset GATEWAY_VERSION

for service in console tailscale; do
  name=$image
  if [[ $service == tailscale ]]; then
    name="$image-tailscale"
  fi
  ref="$name:$version"

  docker compose config --format json \
    | jq -e --arg name "$ref" --arg s "$service" '.services[$s].image == $name' >/dev/null

  sources=()
  for arch in amd64 arm64; do
    digest=$(jq -er --arg s "$service" '.[$s]["containerimage.digest"]' "$digests/digests-$arch/images.json")
    sources+=("$name@$digest")
  done

  # A retry can resume a partially completed release. Never replace a version tag.
  if ! docker buildx imagetools inspect "$ref" >/dev/null 2>"$digests/inspect-error"; then
    grep -Eiq 'manifest unknown|not found|no such manifest' "$digests/inspect-error" || {
      cat "$digests/inspect-error" >&2
      exit 1
    }
    docker buildx imagetools create --tag "$ref" "${sources[@]}"
  fi

  docker buildx imagetools inspect "$ref" --format '{{json .Image}}' \
    | jq -e --arg rev "$revision" '
        ["linux/amd64", "linux/arm64"] - keys == [] and
        all(.["linux/amd64", "linux/arm64"]; .config.Labels["org.opencontainers.image.revision"] == $rev)
      ' >/dev/null
done

# The package owner must allow anonymous pulls for each GHCR package.
# An empty Docker config proves a new installer has access to the public release.
anon=$(mktemp -d)
trap 'rm -rf "$anon"' EXIT

for name in "$image" "$image-tailscale"; do
  docker --config "$anon" pull "$name:$version"
done

bash scripts/verify-install.sh

if ! gh release view "$tag" >/dev/null 2>&1; then
  awk -v title="## $version" \
    '$0 == title {found=1; next} /^## / && found {exit} found {print}' \
    CHANGELOG.md > "$digests/notes.md"
  grep -q '[^[:space:]]' "$digests/notes.md"
  gh release create "$tag" --draft --title "$tag" --target "$revision" --notes-file "$digests/notes.md"
fi

release=$(gh release view "$tag" --json isDraft,assets,targetCommitish)
if [[ $(jq -r .isDraft <<< "$release") == true ]]; then
  [[ $(jq -r .targetCommitish <<< "$release") == "$revision" ]] || {
    echo "Conflicting draft $tag" >&2
    exit 1
  }
  if ! jq -e 'any(.assets[]; .name == "compose.yaml")' <<< "$release" >/dev/null; then
    gh release upload "$tag" compose.yaml
  fi
fi

gh release download "$tag" --pattern compose.yaml --dir "$digests"
cmp compose.yaml "$digests/compose.yaml"

# Do not move latest backwards when retrying an older release.
old=$(gh repo view --json latestRelease --jq '.latestRelease.tagName // ""')
if [[ $(printf '%s\n' "$tag" "$old" | sort -V | tail -1) == "$tag" ]]; then
  gh release edit "$tag" --draft=false --latest
  for name in "$image" "$image-tailscale"; do
    docker buildx imagetools create --tag "$name:latest" "$name:$version"
  done
elif [[ $(jq -r .isDraft <<< "$release") == true ]]; then
  gh release edit "$tag" --draft=false --latest=false
fi
