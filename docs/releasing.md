# Releasing

Versioning follows [SemVer](https://semver.org/). The version lives in `apps/api/app/__init__.py` (the API reports it in `/openapi.json`) and, for the apps, in `apps/web/package.json` and `apps/mobile/app.json` (+ `android.versionCode`, which must increase on every Play Store upload).

## Cut a release
1. Move the `[Unreleased]` notes in `CHANGELOG.md` under a new `## [X.Y.Z] - YYYY-MM-DD` heading and update the compare links at the bottom.
2. Bump `__version__` in `apps/api/app/__init__.py`, then `make openapi` (the version is part of the OpenAPI snapshot) and commit.
3. Merge to `main` with CI green.
4. Tag and push:
   ```bash
   git tag vX.Y.Z && git push origin vX.Y.Z
   ```
   `release.yml` refuses to publish if the tag differs from `__version__` or the changelog has no section, runs the API and web tests, and publishes a GitHub release with the changelog text and a zip of the web build.
5. Vercel deploys `main` automatically. Run database migrations **before** the deploy that needs them ([operations.md](operations.md#database)).

## Android app
Prerequisites: an Expo account, `npm i -g eas-cli`, `eas login`. The EAS project id and owner are in `apps/mobile/app.json`.
```bash
cd apps/mobile
eas build -p android --profile preview        # installable .apk for the shop phones
eas build -p android --profile production     # .aab for the Play Store
```
Or run the **Mobile build (manual)** workflow from the GitHub Actions tab (needs the `EXPO_TOKEN` repository secret).

Before a store upload: the application id (`android.package` in `app.json`) cannot change after the first upload; replace the 196px logo-derived icon/splash with 1024px artwork; test one full bill on a real device (scanner and PDF share are not covered by automated tests).

## Hotfix
Branch from the tag, fix with a test, bump the patch version, tag. Don't skip CI.
