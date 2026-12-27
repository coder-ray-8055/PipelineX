#!/usr/bin/env bash
set -euo pipefail
# Run only after explicit registry publication approval and release review.
if [[ $# != 2 || ! "$1" =~ ^[0-9a-f]{40}$ || "${PIPELINEX_PUBLISH_APPROVED:-}" != yes ]]; then
    echo 'Usage: PIPELINEX_PUBLISH_APPROVED=yes publish-candidate.sh COMMIT_SHA VERIFIED_ARCHIVE_DIRECTORY' >&2
    exit 2
fi
sha=$1
archive_dir=$(realpath "$2")
cd "$archive_dir"
# Reject symlinks and verify only the expected candidate archive.
[[ -f images.tar.gz && ! -L images.tar.gz && -f images.sha256 && ! -L images.sha256 ]]
read -r expected filename < images.sha256
[[ "$expected" =~ ^[0-9a-f]{64}$ && "$filename" == reports/images.tar.gz ]]
printf '%s  images.tar.gz\n' "$expected" | sha256sum --check --status
docker load -i images.tar.gz
mapfile -t expected_ids < image-ids.txt
[[ ${#expected_ids[@]} == 2 ]]
for index in 0 1; do
    services=(backend frontend)
    [[ "${expected_ids[$index]}" =~ ^sha256:[0-9a-f]{64}$ ]]
    [[ "$(docker image inspect --format '{{.Id}}' "pipelinex-${services[$index]}:$sha")" == "${expected_ids[$index]}" ]]
done
registry=ghcr.io/coder-ray-8055/pipelinex
for service in backend frontend; do
    tag="$registry-$service:$sha"
    docker tag "pipelinex-$service:$sha" "$tag"
    docker push "$tag"
    docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$tag" | grep -F "$registry-$service@sha256:"
done
