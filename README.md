# mod_ja4

[![Build and test](https://github.com/danshome/mod_ja4/actions/workflows/build.yml/badge.svg?branch=develop)](https://github.com/danshome/mod_ja4/actions/workflows/build.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-1a7f37)](LICENSE)
![Platforms](https://img.shields.io/badge/platforms-Windows%20%7C%20Linux%20%7C%20macOS-0969da)
![Apache httpd](https://img.shields.io/badge/httpd-2.4.72%2B-8250df)

**JA4 TLS client fingerprints for the Apache HTTP Server.**

mod_ja4 reads the first message of each TLS handshake and calculates the client's [JA4](https://github.com/FoxIO-LLC/ja4) fingerprint, for example `t13d1516h2_8daaf6152771_e5627efa2ab1`. Every request on that connection gets the value as `SSL_JA4`, ready for your access log, ModSecurity, mod_rewrite and other modules.

- **Available early.** The value is set before ModSecurity phase 1, whatever order the modules are loaded in.
- **Passive.** It never changes the TLS handshake and never blocks a request. Your own rules decide what to do.
- **Hard to forge.** It removes `X-JA4*` request headers sent by clients before any other module sees them.
- **Light.** It calculates once per connection. Requests only receive the stored value. See [performance](docs/performance.md).
- **Easy to watch.** Counters appear in mod_status, and the log explains each missing fingerprint.

## Quick start

1. Install the module: [Windows](docs/windows.md), [Linux](docs/unix.md#linux) or [macOS](docs/unix.md#macos).
2. Load it once, after `mod_ssl`:

   ```apache
   LoadModule ja4_module modules/mod_ja4.so
   JA4Enable On
   ```

3. Log the fingerprint in your HTTPS virtual host:

   ```apache
   CustomLog "logs/ja4.log" "%t %a \"%r\" %>s %{SSL_JA4}e"
   ```

4. Check the configuration with `httpd -t`, restart Apache and open a page over HTTPS. The last field in `ja4.log` is the fingerprint. A dash means there was none.

Windows builds are on the [releases page](https://github.com/danshome/mod_ja4/releases) as `mod_ja4-1.0.0-rc2-win64-VS18.zip`. On Linux and macOS, build from source with one command.

> [!NOTE]
> 1.0.0-rc2 is a release candidate. Try it on a test server first.

## Requirements

| Component | Minimum |
|---|---|
| Apache HTTP Server | 2.4.72, with mod_ssl |
| APR and APR-util | 1.7.6 and 1.6.6 |
| OpenSSL | 3.5.10 |
| Windows | Server 2019 x64, with the Visual C++ runtime 14.52.37025 or newer |

The build stops with a clear message if Apache, APR or OpenSSL is older.

## Directives

| Directive | Default | Effect |
|---|---|---|
| `JA4Enable` | `On` | Turns fingerprinting on or off |
| `JA4InjectHeaders` | `Off` | Also sends the fingerprint to applications, as a request header |
| `JA4HeaderPrefix` | `X-` | The text before `JA4` in that header's name |

The [configuration reference](docs/configuration.md) explains each one, and how they work with several virtual hosts.

## Before you block anything

- **Many people share one fingerprint.** It identifies TLS software, not a person. Everyone with the same browser version can have the same value.
- **One client can have several.** A browser update changes the value, and so can resuming an earlier TLS session.
- **A missing value proves nothing.** Plain HTTP never has one.
- **A proxy hides the client.** If a CDN or load balancer ends the TLS connection, you see the proxy's fingerprint.

Log first. Then combine the fingerprint with the path, the request rate and the headers. The [recipes](docs/recipes.md) show how.

## Documentation

| Guide | Contents |
|---|---|
| [Windows](docs/windows.md) | Install, verify, upgrade and roll back with Apache Lounge |
| [Linux and macOS](docs/unix.md) | Build and install from source |
| [Configuration](docs/configuration.md) | Directives, variables and virtual hosts |
| [Recipes](docs/recipes.md) | Logging, ModSecurity, mod_rewrite, mod_qos, Tomcat |
| [Troubleshooting](docs/troubleshooting.md) | Status counters, log messages and common problems |
| [Performance](docs/performance.md) | Limits, measurements and how to repeat them |
| [Design](docs/design.md) | How the module works and why it calculates only JA4 |
| [Releasing](docs/releasing.md) | For maintainers |

## Project

- **Questions and bugs:** [SUPPORT.md](SUPPORT.md)
- **Vulnerabilities:** [SECURITY.md](SECURITY.md). Please report them privately.
- **Contributing:** [CONTRIBUTING.md](CONTRIBUTING.md) and the [code of conduct](CODE_OF_CONDUCT.md)
- **Changes:** [CHANGELOG.md](CHANGELOG.md)

## License

mod_ja4 is available under the [Apache License 2.0](LICENSE). The JA4 method is copyright FoxIO, under the [BSD 3-Clause license](LICENSE-JA4). See also [NOTICE](NOTICE).

JA4 is a trademark of FoxIO. This is an independent project. It is not part of, or endorsed by, the Apache Software Foundation or FoxIO.
