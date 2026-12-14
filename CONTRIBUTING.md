# Contributing to mod_ja4

Thank you for helping. Bug reports, tests, documentation and code are all welcome. By taking part you agree to the [code of conduct](CODE_OF_CONDUCT.md).

Report vulnerabilities privately, as described in [SECURITY.md](SECURITY.md). Never open a public issue for one.

## What fits the project

mod_ja4 calculates JA4 and passes it on. Two limits keep it small and free to use:

- **JA4 only.** Other methods of the JA4+ family, such as JA4S, JA4H, JA4X, JA4L and JA4T, are under the FoxIO License 1.1, which does not allow unrestricted commercial use. Code, tests or data for them cannot be accepted, even switched off.
- **No decisions.** The module never blocks, limits or redirects a request. ModSecurity, mod_qos and mod_rewrite already do that well.

For anything larger than a small fix, open an issue first so that we can agree on the approach.

## Set up

You need Apache 2.4.72, APR 1.7.6, APR-util 1.6.6 and OpenSSL 3.5.10 or newer with their development files, a C compiler, and Python 3.10 or newer.

```sh
git clone https://github.com/danshome/mod_ja4.git
cd mod_ja4
git config core.hooksPath .githooks
python3 -m pip install -r test/requirements.txt
export PATH=/path/to/apache/bin:$PATH
make -f Makefile.apxs test
```

Put the Apache you want to test first on your `PATH`. The build and the tests both find `apxs` there.

On Windows, `ci\windows.cmd Release` builds the module against `C:\Apache24` and runs the tests.

The hooks check the source, the version and the commit message before each commit, and run the unit tests before each push. CI repeats the source, version and unit checks on every pull request, and also runs the server tests.

## Make a change

1. Create a branch from `develop`, such as `fix/empty-record` or `docs/recipes`.
2. Add a test that fails without your change.
3. Make the change. Update the documentation, and add a line under "Unreleased" in [CHANGELOG.md](CHANGELOG.md) if users will notice it.
4. Open a pull request into `develop`. It can merge once the Linux, macOS, Windows and source checks pass.

`develop` holds the next version, and `main` holds the latest release. Neither accepts direct pushes.

### Code style

- C99, four spaces, no tabs, lines up to 80 columns, and no new compiler warnings. The [Apache style guide](https://httpd.apache.org/dev/styleguide.html) settles anything else.
- Treat every byte from the network as hostile. Check lengths before reading.
- Never log or display a fingerprint, address or header outside the settings a user chose for that.
- Comments explain why, not what.

### Commit messages

A subject line of up to 72 characters in the imperative, such as "Reject an oversized record", then a blank line and the reason for the change.

## Licensing

Contributions are accepted under the [Apache License 2.0](LICENSE), as its section 5 describes. Submit only work that you have the right to contribute. Keep existing copyright and license notices, and start new source files with:

```c
/* SPDX-License-Identifier: Apache-2.0 */
```

`ci/check_scope.py` fails the build if another fingerprint method or an unapproved license appears.
