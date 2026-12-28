#!/usr/bin/env bash
# Install or update rea-artk into an omp/Claude-style agent directory.
# Usage:
#   bash install.sh [--dest DIR] [--source DIR] [--dry-run]
#   curl -fsSL https://raw.githubusercontent.com/tranvietanh0/rea-artk/main/install.sh | bash
set -euo pipefail

REPO="tranvietanh0/rea-artk"
ARCHIVE_URL="${REA_ARTK_ARCHIVE_URL:-https://github.com/${REPO}/releases/latest/download/rea-artk.tar.gz}"
default_home="${HOME:-}"
if [ -z "${default_home}" ] && [ -n "${USERPROFILE:-}" ]; then
  if command -v cygpath >/dev/null 2>&1; then
    default_home="$(cygpath -u "${USERPROFILE}")"
  else
    default_home="${USERPROFILE}"
  fi
fi
if [ -z "${default_home}" ]; then
  echo "error: cannot determine home directory; set OMP_AGENT_DIR or pass --dest" >&2
  exit 1
fi
DEST="${OMP_AGENT_DIR:-${default_home}/.omp/agent}"
SOURCE=""
DRY_RUN=0

usage() {
  cat <<'EOF'
Install rea-artk skills, redteam-toolkit and rights-granted rule.

Options:
  --dest DIR       Agent directory (default: $OMP_AGENT_DIR or ~/.omp/agent)
  --source DIR     Install from an already extracted/cloned directory
  --dry-run        Print what would be installed without writing files
  -h, --help       Show this help

When the script is run from a release archive or git clone it installs its own
files; otherwise it downloads the latest GitHub release archive.
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --dest)
      [ "$#" -ge 2 ] || { echo "error: --dest needs a directory" >&2; exit 2; }
      DEST="$2"
      shift 2
      ;;
    --source)
      [ "$#" -ge 2 ] || { echo "error: --source needs a directory" >&2; exit 2; }
      SOURCE="$2"
      shift 2
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "error: unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

SCRIPT_DIR=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi

TMP_DIR=""
cleanup() {
  if [ -n "${TMP_DIR}" ] && [ -d "${TMP_DIR}" ]; then
    rm -rf "${TMP_DIR}"
  fi
}
trap cleanup EXIT

if [ -n "${SOURCE}" ]; then
  SRC_ROOT="${SOURCE}"
elif [ -n "${SCRIPT_DIR}" ] && [ -d "${SCRIPT_DIR}/skills" ] \
  && [ -d "${SCRIPT_DIR}/redteam-toolkit" ] && [ -d "${SCRIPT_DIR}/rules" ]; then
  SRC_ROOT="${SCRIPT_DIR}"
else
  TMP_DIR="$(mktemp -d)"
  ARCHIVE="${TMP_DIR}/rea-artk.tar.gz"
  echo "Downloading ${ARCHIVE_URL}"
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL "${ARCHIVE_URL}" -o "${ARCHIVE}"
  elif command -v wget >/dev/null 2>&1; then
    wget -qO "${ARCHIVE}" "${ARCHIVE_URL}"
  else
    echo "error: curl or wget is required for remote install" >&2
    exit 1
  fi
  if ! tar -xzf "${ARCHIVE}" -C "${TMP_DIR}"; then
    echo "error: failed to extract release archive" >&2
    exit 1
  fi
  if [ ! -d "${TMP_DIR}/rea-artk" ]; then
    echo "error: release archive did not contain rea-artk/" >&2
    exit 1
  fi
  SRC_ROOT="${TMP_DIR}/rea-artk"
fi

for dir in skills redteam-toolkit rules; do
  if [ ! -d "${SRC_ROOT}/${dir}" ]; then
    echo "error: ${SRC_ROOT}/${dir} not found" >&2
    exit 1
  fi
done
if [ ! -f "${SRC_ROOT}/skills/artk-master-assessment/SKILL.md" ]; then
  echo "error: source is missing artk-master-assessment" >&2
  exit 1
fi

if [ "${DRY_RUN}" -eq 1 ]; then
  echo "[dry-run] source: ${SRC_ROOT}"
  echo "[dry-run] destination: ${DEST}"
  echo "[dry-run] would install skills/, redteam-toolkit/ and rules/"
  exit 0
fi

mkdir -p "${DEST}/skills" "${DEST}/redteam-toolkit" "${DEST}/rules"
cp -a "${SRC_ROOT}/skills/." "${DEST}/skills/"
cp -a "${SRC_ROOT}/redteam-toolkit/." "${DEST}/redteam-toolkit/"
cp -a "${SRC_ROOT}/rules/." "${DEST}/rules/"

SKILL_COUNT="$(find "${DEST}/skills" -mindepth 1 -maxdepth 1 -type d | wc -l | tr -d ' ')"
echo "Installed rea-artk into ${DEST}"
echo "Skills available: ${SKILL_COUNT}"
echo "Next: configure the REA MCP server (rea / npm rea-agents) in ${DEST}/mcp.json if needed, then invoke artk-master-assessment."
