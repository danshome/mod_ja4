# Install on Windows

For Apache from [Apache Lounge](https://www.apachelounge.com/) on Windows Server 2019 or newer, x64.

The package holds two builds of the same module. Use `Release`. `Debug` is slower and is only for finding a problem. Never load both. The `.pdb` files are debugging symbols: keep them next to your copy of the module, not where visitors can download them.

Try the module on a test server first.

## Before you start

`BUILD_INFO.txt` in the package shows which Apache the module was built with. Compare it with yours, from the Apache folder:

```powershell
.\bin\httpd.exe -V
.\bin\openssl.exe version
```

You need Apache 2.4.72, APR 1.7.6, APR-util 1.6.6, OpenSSL 3.5.10 and the x64 Visual C++ runtime 14.52.37025, or newer versions of each.

## Install

1. Download the ZIP and `SHA256SUMS` from the [releases page](https://github.com/danshome/mod_ja4/releases). Check that the two values match:

   ```powershell
   Get-FileHash .\mod_ja4-*-win64-*.zip
   Get-Content .\SHA256SUMS
   ```

2. Back up your Apache configuration, and `modules\mod_ja4.so` if you already have one.
3. Stop Apache. Windows does not replace a module that is in use.
4. Copy `Release\mod_ja4.so` to `modules\`, and `mod_ja4.conf` to `conf\extra\`.
5. Add this line to `conf\httpd.conf`, after the line that loads `mod_ssl`:

   ```apache
   Include conf/extra/mod_ja4.conf
   ```

6. Check the configuration. The list of modules must show both `ssl_module` and `ja4_module`:

   ```powershell
   .\bin\httpd.exe -t
   .\bin\httpd.exe -M
   ```

7. Start Apache. The error log shows a line such as `mod_ja4 <version> enabled`.

## Verify

Add a log to your HTTPS virtual host, and restart Apache:

```apache
CustomLog "logs/ja4.log" "%t %a \"%r\" %>s %{SSL_JA4}e"
```

Open a page over HTTPS, then send a forged header:

```powershell
curl.exe -sko NUL -H "X-JA4: forged" https://localhost/
```

Both lines in `ja4.log` must end with a 36-character fingerprint. If you see a dash instead, go to [troubleshooting](https://github.com/danshome/mod_ja4/blob/develop/docs/troubleshooting.md).

## Roll out to several servers

Install on one server first. Compare its memory, CPU, error rate and response times with the others for at least a day, then continue. `JA4BuffersHeld` on the [status page](https://github.com/danshome/mod_ja4/blob/develop/docs/troubleshooting.md#status-counters) must return to about zero when traffic is low.

The package includes `phase1-observe.conf.example`, ModSecurity rules that log known, unknown and missing fingerprints without blocking anything. The [recipes](https://github.com/danshome/mod_ja4/blob/develop/docs/recipes.md#modsecurity) explain how to use them.

## Upgrade

Read the [changelog](https://github.com/danshome/mod_ja4/blob/develop/CHANGELOG.md). Then stop Apache, replace `modules\mod_ja4.so`, run `httpd.exe -t` and start Apache.

## Roll back or remove

1. If your rules depend on `SSL_JA4`, turn them off first.
2. Stop Apache.
3. Restore the previous `mod_ja4.so`, or remove the `Include` line to run without the module.
4. Run `httpd.exe -t` and start Apache.

Without the module, nothing removes `X-JA4` headers sent by clients. Applications that read that header must stop trusting it.

## Build it yourself

You need Visual Studio with the C++ tools, Python, and Apache Lounge in `C:\Apache24`. From a copy of the source:

```bat
python -m pip install -r test\requirements.txt
ci\windows.cmd Release
```

This builds `dist\Release\mod_ja4.so` and runs the tests against a temporary Apache on the local machine.
