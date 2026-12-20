#!/usr/bin/env bash
# 由 CI / deploy.sh / rollback.sh 在后端目录 source；不启动待发布镜像。
validate_release_static() {
  local root=$1 app dir
  for app in frontend admin; do
    dir="$root/ai-interview-$app/dist"
    test -s "$dir/index.html" || return 1
    if [[ ${2:-} != legacy ]]; then
      test -s "$dir/voice-capture.worklet.js" || return 1
    fi
  done
}

# 临时目录和目标同盘，校验通过才发布。旧容器仍挂载原镜像对应的目录。
extract_release_static() (
  set -Eeuo pipefail
  local image_id=$1 root=$2 tmp cid='' app
  mkdir -p .releases
  tmp=$(mktemp -d .releases/stage.XXXXXXXX)
  trap 'if [[ -n $cid ]]; then docker rm -v "$cid" >/dev/null || true; fi; rm -rf -- "$tmp"' EXIT
  cid=$(docker create "$image_id")
  for app in frontend admin; do
    mkdir -p "$tmp/ai-interview-$app/dist"
    docker cp "$cid:/app/release-static/$app/." "$tmp/ai-interview-$app/dist/"
  done
  validate_release_static "$tmp"
  chmod -R a+rX "$tmp"
  mv -T "$tmp" "$root"
)

prepare_release_static() {
  local id root
  id=$(docker image inspect --format '{{.Id}}' "$1")
  [[ $id =~ ^sha256:[a-f0-9]{64}$ ]] || return 1
  root="./.releases/${id#sha256:}"
  if [[ ! -d $root ]]; then
    extract_release_static "$id" "$root"
  fi
  validate_release_static "$root"
  export RELEASE_STATIC_ROOT="$root"
}

# 不用 HTTP 200 代替版本校验：SPA 兜底页也可能返回 200。
verify_release_static() {
  local url=$1 app prefix file
  local -a files=(index.html)
  if [[ ${2:-0} != 1 ]]; then files+=(voice-capture.worklet.js); fi
  for app in frontend admin; do
    prefix=/
    if [[ $app == admin ]]; then prefix=/admin/; fi
    for file in "${files[@]}"; do
      curl --retry 3 --retry-connrefused --max-time 10 -kfSs "${url}${prefix}${file}" \
        | cmp - "$RELEASE_STATIC_ROOT/ai-interview-$app/dist/$file" || return 1
    done
  done
}

# 让日后直接执行 docker compose up 仍能取到已验收的一对镜像和页面。
persist_release() (
  set -Eeuo pipefail
  local tmp
  tmp=$(mktemp .env.release.XXXXXXXX)
  trap 'rm -f -- "$tmp"' EXIT
  awk '!/^(BACKEND_IMAGE|RELEASE_STATIC_ROOT)=/' .env > "$tmp"
  printf 'BACKEND_IMAGE=%s\nRELEASE_STATIC_ROOT=%s\n' "${BACKEND_IMAGE:?}" "${RELEASE_STATIC_ROOT:?}" >> "$tmp"
  mv -f "$tmp" .env
)
