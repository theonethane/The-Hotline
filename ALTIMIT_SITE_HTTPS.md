# Altimit Site HTTPS Setup

Goal:

- Public users browse to `https://dawn.blurple-waffle.space` on TCP `443`
- Caddy terminates TLS on this machine
- Caddy reverse proxies the request to the internal site on `127.0.0.1:8788`

Important:

- This should be a reverse proxy, not a browser redirect to `:8788`
- Port `8788` should stay internal
- Public traffic should only hit ports `80` and `443`

Current local configuration:

- Caddy config: [Caddyfile](/abs/path/C:/Control%20Bot/Caddyfile)
- Internal site base URL: [cogs/altimit_site.py](/abs/path/C:/Control%20Bot/cogs/altimit_site.py:85)
- Proxy installer: [install-site-proxy.ps1](/abs/path/C:/Control%20Bot/install-site-proxy.ps1)

What must be true for a real certificate to issue:

1. DNS for `dawn.blurple-waffle.space` must point to your current public IP.
2. Any broken `AAAA` record should be removed unless IPv6 is actually configured correctly.
3. Your router must forward TCP `80` and TCP `443` to this Windows machine.
4. Windows Firewall must allow inbound TCP `80` and `443`.
5. Caddy must be running with the project `Caddyfile`.
6. The internal site must be running on `127.0.0.1:8788`.

What the logs already show:

- Caddy is configured correctly to proxy to `127.0.0.1:8788`
- local HTTP on port `80` redirects to HTTPS correctly
- certificate issuance has been failing because Let's Encrypt cannot reach the host on the public side
- earlier attempts also hit a DNS issue involving `AAAA` lookup failures

Recommended bring-up sequence:

1. Run `install-site-proxy.ps1` as Administrator.
2. Make sure the site server is running on port `8788`.
3. Forward router port `80 -> this machine:80`.
4. Forward router port `443 -> this machine:443`.
5. Wait for DNS to settle if records changed.
6. Restart the `AltimitSiteProxy` service.
7. Check `caddy.log` and `runtime\site-proxy-stderr.log`.

Fast local checks:

```powershell
curl.exe -I -H "Host: dawn.blurple-waffle.space" http://127.0.0.1
Get-NetTCPConnection -State Listen | Where-Object { $_.LocalPort -in 80,443,8788 }
```

Expected behavior after everything is correct:

- `http://dawn.blurple-waffle.space` redirects to `https://dawn.blurple-waffle.space`
- `https://dawn.blurple-waffle.space` loads the site without exposing `:8788`
- Caddy obtains and renews the certificate automatically
