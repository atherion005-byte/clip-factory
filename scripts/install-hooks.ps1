# Install ClipFactory git hooks.
# Usage: powershell -ExecutionPolicy Bypass -File scripts\install-hooks.ps1
$ErrorActionPreference = 'Stop'
$repo = git rev-parse --show-toplevel
$src = Join-Path $repo 'scripts\hooks\pre-push'
$dst = Join-Path $repo '.git\hooks\pre-push'
Copy-Item -Path $src -Destination $dst -Force
Write-Host "Installed pre-push hook at $dst"
Write-Host "It will run pytest before every push. Bypass with `git push --no-verify`."
