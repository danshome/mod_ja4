# Security policy

## Supported versions

| Version | Security fixes |
|---|---|
| 1.0.0-rc2 | Yes |
| Older candidates | No. Please upgrade |

Once 1.0.0 is released, the latest 1.x release will be supported.

## Report a vulnerability

**Please do not open a public issue.** Use [private vulnerability reporting](https://github.com/danshome/mod_ja4/security/advisories/new) on GitHub: open the Security tab, then select "Report a vulnerability".

Please include:

- what an attacker could do,
- steps or a small program that shows it,
- the versions of mod_ja4, Apache and OpenSSL, and the operating system.

We aim to reply within three days and to send an update within seven. We will agree a date for publication with you, and credit you unless you prefer otherwise.

## What counts

mod_ja4 reads untrusted bytes before any other request processing, so these matter most:

- **Memory safety:** reading or writing outside a buffer, or using freed memory, while handling a ClientHello.
- **Denial of service:** input that uses far more CPU or memory than a normal handshake, or memory that is never freed.
- **Forged fingerprints:** a client-supplied `X-JA4*` header that reaches another module or an application while the module is on.
- **Hidden fingerprints:** a handshake that OpenSSL completes, but for which mod_ja4 wrongly reports no value. One known limit is documented in [troubleshooting](docs/troubleshooting.md#known-limits).

A client that changes its TLS settings to get a different fingerprint is not a vulnerability. That is a limit of fingerprinting itself.

Report problems in Apache, OpenSSL or APR to those projects.

## Verify a download

Each release has a `SHA256SUMS` file. Compare it with the checksum of your download before you install:

```sh
sha256sum --check --ignore-missing SHA256SUMS
```

On Windows, use `Get-FileHash`. The package also has a `SHA256SUMS.txt` with the checksum of each file in it, and `BUILD_INFO.txt` names the exact source commit.
