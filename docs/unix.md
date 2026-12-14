# Install on Linux and macOS

Build mod_ja4 from source with `apxs`, Apache's own tool for building modules. Use the `apxs` that belongs to the Apache you run.

## Before you start

Check your versions:

```sh
httpd -V            # apache2 -V on Debian and Ubuntu
openssl version
```

You need Apache 2.4.72, APR 1.7.6, APR-util 1.6.6 and OpenSSL 3.5.10, or newer, with their development files. Many distributions ship older versions. The build then stops with a message that names the component.

Download `mod_ja4-<version>.tar.gz` and `SHA256SUMS` from the [releases page](https://github.com/danshome/mod_ja4/releases), then:

```sh
sha256sum --check --ignore-missing SHA256SUMS
# macOS: shasum -a 256 --ignore-missing -c SHA256SUMS
tar xzf mod_ja4-*.tar.gz
cd mod_ja4-*/
```

## Linux

```sh
make -f Makefile.apxs APXS=apxs
sudo make -f Makefile.apxs APXS=apxs install
```

On Debian and Ubuntu the tool is called `apxs2`.

## macOS

With Apache and OpenSSL from Homebrew:

```sh
export PKG_CONFIG_PATH="$(brew --prefix openssl@3)/lib/pkgconfig"
make -f Makefile.apxs APXS="$(brew --prefix httpd)/bin/apxs" install
```

## Turn it on

`install` copies the module and adds a `LoadModule` line. Make sure that line comes after the one for `mod_ssl`, then check and restart:

```sh
apachectl -t
apachectl -M | grep -E 'ssl_module|ja4_module'
sudo apachectl graceful
```

The error log shows a line such as `mod_ja4 <version> enabled`.

## Verify

Add a log to your HTTPS virtual host:

```apache
CustomLog "logs/ja4.log" "%t %a \"%r\" %>s %{SSL_JA4}e"
```

After a restart, run `curl -sk -H "X-JA4: forged" https://localhost/ -o /dev/null`. The last field in `ja4.log` must be a 36-character fingerprint, not a dash and not `forged`.

## With configure

A `configure` script is available for packagers. It needs autoconf, automake, libtool and pkg-config:

```sh
./buildconf
./configure --with-apxs=/path/to/apxs
make
sudo make install
```

## Remove

Turn off any rules that use `SSL_JA4`, remove the `LoadModule` line and the `JA4` directives, then restart Apache. Without the module, nothing removes `X-JA4` headers sent by clients, so applications must stop trusting that header.
