# Changelog

Changes that matter to people who use mod_ja4. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.0.0-rc2] - 2026-12-13

The first public release candidate. Try it on a test server before you use it in production.

### Features

- Calculates the JA4 fingerprint of each TLS client and publishes it as `SSL_JA4` to every request on the connection, including HTTP/2.
- Sets the value before ModSecurity phase 1, whatever order the modules are loaded in.
- Can also send the value to applications as a request header.
- Reads handshakes split over several TLS records or network packets, with a fixed amount of memory.
- Shows counters in mod_status and logs why a fingerprint is missing.
- Warns at startup when the default virtual host prevents capture for another one.

### Security

- Removes `X-JA4*` headers sent by clients before other modules read them, with header injection on or off.
- An empty TLS record before or inside the handshake does not hide the fingerprint.

### Downloads

- `mod_ja4-1.0.0-rc2-win64-VS18.zip`: Windows x64 module for Apache Lounge, with installation steps in `INSTALL.md`.
- `mod_ja4-1.0.0-rc2.tar.gz`: source for Linux, macOS and Windows.
- `SHA256SUMS`: checksums of both files.

[Unreleased]: https://github.com/danshome/mod_ja4/compare/v1.0.0-rc2...develop
[1.0.0-rc2]: https://github.com/danshome/mod_ja4/releases/tag/v1.0.0-rc2
