# Releasing

For maintainers.

1. On a branch from `develop`, set the version in `mod_ja4.c`, `configure.ac`, `windows/mod_ja4.rc`, `CHANGELOG.md` and `test/modules/ja4/test_200_ja4.py`. `python3 ci/check_version.py` fails until they agree.
2. Move the entries under "Unreleased" in `CHANGELOG.md` to the new version. That section becomes the release notes. Update the links at the end of the file too.
3. Open a pull request into `develop` and merge it.
4. Start the [Performance workflow](https://github.com/danshome/mod_ja4/actions/workflows/performance.yml) on `develop` and read the result.
5. Merge `develop` into `main` with a pull request.
6. Tag the merge commit on `main`:

   ```sh
   git switch main && git pull
   git tag -a v1.0.0 -m "mod_ja4 1.0.0"
   git push origin v1.0.0
   ```

The Release workflow builds and tests that commit on all platforms, then publishes the Windows package, the source and `SHA256SUMS`. A version with a hyphen, such as `1.0.0-rc2`, is marked as a pre-release.

Published versions and their tags never change. If a release is wrong, publish a new one.
