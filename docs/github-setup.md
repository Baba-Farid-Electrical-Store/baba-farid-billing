# GitHub repository setup (one time)

Do these in the repository's **Settings** after pushing. Names assume the repo is `baba-farid-electrical-store/baba-farid-billing`; adjust if different.

## 1. CODEOWNERS
`.github/CODEOWNERS` assigns all files to `@manpinder-singh`. Make sure this account has access to the repository; update the entry if maintainers change.

## 2. Branch protection for `main` (Settings -> Branches -> Add rule)
- Require a pull request before merging; require review from Code Owners.
- Require status checks: **CI passed** (the aggregate job in `ci.yml`), and **Analyze** jobs from CodeQL once they have run.
- Require branches to be up to date; block force pushes and deletions.

## 3. Security (Settings -> Code security)
Enable: Dependency graph, Dependabot alerts, Dependabot security updates, **Secret scanning and Push protection**, Private vulnerability reporting (needed for the `SECURITY.md` flow). Code scanning is provided by `codeql.yml`.

## 4. Secrets (only if you use the optional workflow)
`EXPO_TOKEN` (Settings -> Secrets and variables -> Actions) for `mobile-build.yml`. Production secrets live in Vercel, **not** in GitHub.

## 5. Vercel
Import the repo twice if you host the web app: Root Directory `apps/api` and `apps/web` ([deployment.md](deployment.md)). Turn on "Require approval for deployments from forks" and keep Production env vars out of Preview unless you need them.

## 6. Labels and templates
Issue/PR templates are in `.github/`. Create the `bug` and `enhancement` labels they use, if they don't exist.
