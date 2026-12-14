# Recipes

Short examples for using `SSL_JA4` with other modules. `t13d1516h2_8daaf6152771_e5627efa2ab1` stands for a fingerprint from your own log.

Three rules apply to all of them:

- **Log first, block later.** Find out who else has a fingerprint before you act on it.
- **Match the whole value.** A pattern such as `^t13d` matches most browsers.
- **Combine signals.** A fingerprint together with a path, a rate or a header that does not fit is far stronger than a fingerprint alone.

## Logging

```apache
LogFormat "%t %a \"%r\" %>s %{SSL_JA4}e \"%{User-Agent}i\"" ja4
CustomLog "logs/ja4.log" ja4
```

The fingerprints with the most requests, on Linux:

```sh
grep -oE 't[0-9a-z]{2}[di][0-9]{4}[0-9A-Za-z]{2}_[0-9a-f]{12}_[0-9a-f]{12}' logs/ja4.log |
    sort | uniq -c | sort -rn | head
```

## Apache only

Refuse one fingerprint for one path:

```apache
<Location "/api/">
    <If "reqenv('SSL_JA4') == 't13d1516h2_8daaf6152771_e5627efa2ab1'">
        Require all denied
    </If>
</Location>
```

Set a variable for other directives to use, with mod_setenvif:

```apache
SetEnvIfExpr "reqenv('SSL_JA4') == 't13d1516h2_8daaf6152771_e5627efa2ab1'" known_tool
CustomLog "logs/known_tool.log" combined env=known_tool
```

> [!WARNING]
> Do not use `SetEnvIf SSL_JA4 ...`. mod_setenvif looks for a request header with that name before it looks at the variable, so a client could send its own `SSL_JA4` header and avoid the match. `SetEnvIfExpr` with `reqenv` reads only the variable.

## mod_rewrite

```apache
RewriteEngine On
RewriteCond %{ENV:SSL_JA4} =t13d1516h2_8daaf6152771_e5627efa2ab1
RewriteRule ^/api/ - [F]
```

A longer list is easier to keep in a file:

```apache
RewriteMap ja4list "txt:conf/ja4-list.txt"
RewriteCond ${ja4list:%{ENV:SSL_JA4}|unknown} =blocked
RewriteRule ^/api/ - [F]
```

Each line of `conf/ja4-list.txt` holds a fingerprint and a word, such as `t13d1516h2_8daaf6152771_e5627efa2ab1 blocked`. Apache reads the file again when it changes, without a restart.

## ModSecurity

ModSecurity 2 can use the value from phase 1. Load `mod_unique_id` as well: without it, ModSecurity skips its rules.

```apache
SecRule ENV:SSL_JA4 "@streq t13d1516h2_8daaf6152771_e5627efa2ab1" \
    "id:1100201,phase:1,pass,log,msg:'Known tool',setvar:'tx.known_tool=1'"
```

Combine it with something the same client claims. Here, a fingerprint that you have only ever seen from a script sends the name of a browser:

```apache
SecRule ENV:SSL_JA4 "@streq t13d1516h2_8daaf6152771_e5627efa2ab1" \
    "id:1100202,phase:1,deny,status:403,log,msg:'Script posing as a browser',chain"
    SecRule REQUEST_HEADERS:User-Agent "@contains Chrome/"
```

Use rule numbers that are free in your configuration.

### Observe before you block

[`windows/phase1-observe.conf.example`](../windows/phase1-observe.conf.example) works on every platform. It logs each HTTPS request as one of three kinds and blocks nothing:

| Rule | Meaning |
|---|---|
| 1100106 | A fingerprint on your own list |
| 1100103 | Any other fingerprint |
| 1100105 | HTTPS without a fingerprint |

1. Check that those three rule numbers are free in your configuration.
2. Copy the file to your Apache configuration folder, and `Include` it inside the HTTPS virtual host only.
3. After a while, replace `UNCONFIGURED` with the fingerprints that you know, separated by `|`.

It writes a line for every request, so remove it when you have what you need.

## mod_qos

Use the fingerprint to set a variable, then limit on that variable:

```apache
QS_SetEnvIf SSL_JA4=^t13d1516h2_8daaf6152771_e5627efa2ab1$ KNOWN_TOOL=1
QS_EventRequestLimit KNOWN_TOOL 5
```

This allows five requests at a time, in total, from clients with that fingerprint.

Do not count each fingerprint as if it were one client, for example with `QS_ClientIpFromHeader`. Everyone with the same browser would share one limit.

## Applications behind mod_proxy

```apache
JA4InjectHeaders On
ProxyPass "/app/" "http://127.0.0.1:8080/app/"
```

The application reads the `X-JA4` request header. It can trust the header only when every request comes through this Apache, with the module on.

## Tomcat with mod_jk

```apache
JkEnvVar SSL_JA4
```

The application reads it with `request.getAttribute("SSL_JA4")`, which is `null` when there is no fingerprint.

**Change Tomcat first.** Tomcat answers 403 to the whole request when it receives an attribute that its AJP connector does not allow, so add it to `allowedRequestAttributesPattern`:

```xml
<Connector protocol="AJP/1.3" allowedRequestAttributesPattern="SSL_JA4" ... />
```

When you remove it again, change Apache first.

> [!NOTE]
> This recipe comes from the documentation and source of mod_jk and Tomcat. The project's tests do not cover it yet.
