# Plan — pycoolbot

Python client library for CoolBot, published to PyPI. Used by
[ha-coolbot](https://github.com/strulock/ha-coolbot), which pins an exact
version.

## CI today

- `ci.yml` on every push and PR: pytest on Python 3.11, 3.12 and 3.13, and a
  build job that uploads `dist/`.
- `publish.yml` on a published GitHub release: builds and uploads to PyPI with
  trusted publishing (`id-token: write`, environment `pypi`). It runs no tests.

## CI and repo gates (recommended 2026-12-10)

- [ ] **Gate the publish on tests.** Add a test job to `publish.yml` that the
      publish job `needs`, so a release cut from an untested commit can't reach
      PyPI. A PyPI release can't be replaced, only yanked.
- [ ] **Check the version against the tag** in `publish.yml` before uploading.
- [ ] **Require a reviewer on the `pypi` environment** (free on a public
      repo), so publishing needs one click after the release is created.
- [ ] **Lint and type-check** like ha-coolbot: `ruff check`, `ruff format
      --check` and `mypy` in CI.
- [ ] **Dependabot.** Add `.github/dependabot.yml` for `pip` and
      `github-actions`. `actions/upload-artifact@v4` runs on the deprecated
      Node 20 runtime. Pin actions (including
      `pypa/gh-action-pypi-publish@release/v1`) to commit SHAs.
- [ ] **Ruleset on `main`** requiring the test and build jobs, with an admin
      bypass (free on a public repo). Turn on Dependabot security updates.
