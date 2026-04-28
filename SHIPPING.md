# Shipping ClipFactory Without Cloud CI Costs

GitHub Actions is free for public repos, but **account-level billing locks block all workflows**.
ClipFactory ships through three free, billing-independent channels:

## 1. Public source (free, unlimited)
- Repository: https://github.com/atherion005-byte/clip-factory
- License: MIT
- Anyone can `git clone` or download a tarball at zero cost to anyone.

## 2. Tagged Release artifacts (free, unmetered)
GitHub Releases are not billed against Actions minutes or storage quotas for public repos.
- v1.0.0: https://github.com/atherion005-byte/clip-factory/releases/tag/v1.0.0
- Drop-in zip with `src/`, `ui/`, `tests/`, Dockerfile, docker-compose.yml, README.

## 3. Local pre-push verification (free, offline)
A git `pre-push` hook runs the full pytest suite before every push. This replaces a cloud CI runner with a developer-machine gate. Install:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install-hooks.ps1
```

Bypass (not recommended):
```bash
git push --no-verify
```

## Optional: free cloud CI alternatives
If you want remote CI without GitHub Actions billing:
- **Codeberg + Woodpecker CI** — free, FOSS, unlimited.
- **GitLab.com** — 400 free CI minutes/month.
- **Cirrus CI** — free for public repos, integrates with GitHub.

A Cirrus config (`.cirrus.yml`) is included; just install the Cirrus GitHub App on your account when billing is restored.

## End-user installation (no billing required)
```powershell
# Download release zip
Invoke-WebRequest -Uri https://github.com/atherion005-byte/clip-factory/releases/download/v1.0.0/clipfactory-v1.0.0.zip -OutFile clipfactory.zip
Expand-Archive clipfactory.zip -DestinationPath clipfactory
cd clipfactory
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python src\api\app.py
```

Browse to http://localhost:5000.
