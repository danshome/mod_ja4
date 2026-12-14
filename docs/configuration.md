# Configuration reference

mod_ja4 has three directives. All are allowed in the main server configuration and in virtual hosts. Any other directive that starts with `JA4` is an error, and Apache does not start.

## JA4Enable

| | |
|---|---|
| **Description** | Turns fingerprinting on or off |
| **Syntax** | `JA4Enable On\|Off` |
| **Default** | `JA4Enable On` |
| **Context** | server config, virtual host |
| **Status** | External |
| **Module** | mod_ja4 |

When this is off for a virtual host, the host gets no `SSL_JA4` and client-supplied `X-JA4*` headers are not removed.

## JA4InjectHeaders

| | |
|---|---|
| **Description** | Sends the fingerprint to applications as a request header |
| **Syntax** | `JA4InjectHeaders On\|Off` |
| **Default** | `JA4InjectHeaders Off` |
| **Context** | server config, virtual host |
| **Status** | External |
| **Module** | mod_ja4 |

Turn this on when an application behind Apache needs the value, for example over mod_proxy. The header is `X-JA4` unless you change the prefix. It is absent when there is no fingerprint.

Keep `MergeTrailers Off`, which is Apache's default, so that a client cannot add the header after the body.

## JA4HeaderPrefix

| | |
|---|---|
| **Description** | The text before `JA4` in the header name |
| **Syntax** | `JA4HeaderPrefix prefix` |
| **Default** | `JA4HeaderPrefix X-` |
| **Context** | server config, virtual host |
| **Status** | External |
| **Module** | mod_ja4 |

Use 1 to 120 letters, digits, hyphens or underscores. `JA4HeaderPrefix Edge-` gives `Edge-JA4`.

Client headers that start with the prefix followed by `JA4` are removed, as well as those that start with `X-JA4`.

## The SSL_JA4 variable

Each request on a TLS connection gets the environment variable `SSL_JA4` with the 36-character fingerprint. Rules:

- Every request on one connection has the same value, including HTTP/2 streams.
- The variable is unset when there is no fingerprint. It is never empty, shortened or a placeholder.
- It is available for error pages and in the access log.

| Where | How to read it |
|---|---|
| Access log, mod_headers | `%{SSL_JA4}e` |
| Expressions, such as `<If>` and `SetEnvIfExpr` | `reqenv('SSL_JA4')` |
| ModSecurity 2 | `ENV:SSL_JA4` |
| mod_rewrite | `%{ENV:SSL_JA4}` |
| CGI and similar | The environment variable `SSL_JA4` |

Use the variable rather than the header for decisions in Apache. A client cannot set it.

## Several virtual hosts on one address

The handshake is read before Apache knows which host name the visitor wants. So the **first** virtual host for an address and port decides whether fingerprints are captured:

```apache
# First host on port 443: capture happens here
<VirtualHost *:443>
    ServerName www.example.com
    JA4Enable On
</VirtualHost>

# Its own setting decides whether its requests get SSL_JA4
<VirtualHost *:443>
    ServerName shop.example.com
    JA4Enable On
</VirtualHost>
```

If the first host has `JA4Enable Off`, the others have no fingerprints, and Apache logs a warning at startup. The simplest choice is to leave `JA4Enable On` for the whole server. `httpd -S` lists the hosts in order.

## Behind a proxy or load balancer

- **It passes TLS through:** you see each visitor's fingerprint. The PROXY protocol works, with `RemoteIPProxyProtocol On`.
- **It ends TLS itself:** you see the fingerprint of the proxy, or none if it connects over plain HTTP.

## Example

```apache
LoadModule ja4_module modules/mod_ja4.so

JA4Enable On
JA4InjectHeaders Off

LogFormat "%t %a \"%r\" %>s %{SSL_JA4}e \"%{User-Agent}i\"" ja4

<VirtualHost *:443>
    ServerName www.example.com
    SSLEngine on
    # ... certificates and other settings ...
    CustomLog "logs/ja4.log" ja4
</VirtualHost>
```
