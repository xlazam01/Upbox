#!/usr/bin/env bash
# Sets up the self-hosted GitHub Actions runners for this repo inside WSL Ubuntu (systemd on).
# Run it inside WSL as your normal user: bash .github/runner/setup-wsl.sh [count]
# It asks for your sudo password (Docker install, runner services). The registration token comes from the
# Windows gh CLI, so `gh auth status` must pass on Windows. Safe to run again: it skips what is already set up.
set -euo pipefail

REPO=xlazam01/Upbox
COUNT=${1:-2}              # runners run jobs in parallel; CI has 6 jobs
VERSION=2.338.2            # https://github.com/actions/runner/releases
LABELS=self-hosted,linux,x64
GH="gh.exe"

# host compiler for the firmware job's native tests (GitHub's hosted images ship it)
sudo apt-get update -qq && sudo apt-get install -y -qq build-essential

# Docker: the KiCad jobs run in the kicad/kicad container
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sudo sh
fi
sudo usermod -aG docker "$USER"
sudo systemctl enable --now docker

tarball="$HOME/actions-runner-$VERSION.tar.gz"
[ -f "$tarball" ] || curl -fsSL -o "$tarball" \
  "https://github.com/actions/runner/releases/download/v$VERSION/actions-runner-linux-x64-$VERSION.tar.gz"

for i in $(seq 1 "$COUNT"); do
  dir="$HOME/actions-runner-$i"
  if [ -f "$dir/.runner" ]; then echo "== runner $i already configured"; continue; fi
  mkdir -p "$dir" && tar -xzf "$tarball" -C "$dir"
  ( cd "$dir"
    sudo ./bin/installdependencies.sh >/dev/null
    # setup-dotnet installs to /usr/share/dotnet by default, which the runner user can't write
    printf 'DOTNET_INSTALL_DIR=%s\nACTIONS_RUNNER_HOOK_JOB_COMPLETED=%s\n' \
      "$HOME/.dotnet" "$dir/job-completed.sh" >> .env
    # container jobs run as root and leave root-owned files in the workspace, which breaks the next checkout
    cat > job-completed.sh <<'EOF'
#!/usr/bin/env bash
[ -d "$GITHUB_WORKSPACE" ] && docker run --rm -v "$GITHUB_WORKSPACE:/w" alpine chown -R "$(id -u):$(id -g)" /w || true
EOF
    chmod +x job-completed.sh
    token=$($GH api -X POST "repos/$REPO/actions/runners/registration-token" --jq .token | tr -d '\r')
    ./config.sh --unattended --url "https://github.com/$REPO" --token "$token" \
      --name "$(hostname)-wsl-$i" --labels "$LABELS" --work _work --replace
    sudo ./svc.sh install "$USER"
    sudo ./svc.sh start
  )
done

echo "Runners registered:"
$GH api "repos/$REPO/actions/runners" --jq '.runners[] | "\(.name)  \(.status)  \(.labels | map(.name) | join(","))"'
