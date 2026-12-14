# GitHub CI

The CI workflow runs on pull requests targeting main, pushes to main, and manual
dispatch. The bootstrap branch ci/github-actions also runs on push so the workflow
can be verified before it reaches main.

Required checks to configure in GitHub branch protection for main:

- Backend tests
- Frontend tests and build

Require a pull request and successful status checks before merging. Adding this
workflow does not itself enable branch protection; a repository administrator must
configure these checks in Settings > Branches (or Rules > Rulesets).

Backend uses Python 3.11 and requirements-dev.txt; frontend uses Node 22 and npm ci.
Backend JUnit results are available as an Actions artifact, including on failures.
The workflow has read-only repository permissions and uses no application secrets,
demo database, model checkpoints or real webcam. Optional vision/model integration
and Playwright browser tests are not covered by these two checks. Real hardware
verification remains separate; a green CI run does not establish AI accuracy.
