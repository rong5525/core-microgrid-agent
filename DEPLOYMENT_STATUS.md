# Deployment status

Checked 2026-12-10 (America/New_York).

- Public repository: `https://github.com/rong5525/core-microgrid-agent`
- Release target: `https://github.com/rong5525/core-microgrid-agent/releases/tag/v2.0.0`
- Current verified Quick Tunnel: `https://longer-contents-enhanced-endless.trycloudflare.com`
- Intended stable entry: `https://core.yuhong.li`

The Quick Tunnel passed external login using a disposable test account that was deleted immediately after verification. Public measured-data pattern/archetypes, deterministic community physics, community neural surrogate, 23-figure catalog and Qwen availability all passed. The permanent `coreadmin` credential was separately verified over local loopback and was not transmitted through the third-party Quick Tunnel. The Quick Tunnel is account-less and depends on the local CORE, shared EGLE llama.cpp and cloudflared processes remaining alive.

GitHub Pages is enabled for this dedicated repository and its `docs/CNAME` is `core.yuhong.li`. The domain's authoritative DNS is Namecheap (`dns1.registrar-servers.com`, `dns2.registrar-servers.com`), but a fresh public lookup on 2026-12-10 still returned NXDOMAIN. No Namecheap browser session, Credential Manager target or API credential was available on this computer. The remaining one-time action is to add this record without changing existing records:

| Type | Host | Value | TTL |
|---|---|---|---|
| CNAME | `core` | `rong5525.github.io` | Automatic / 30 min |

`scripts/public_monitor.py` can restart CORE/Qwen/Quick Tunnel and update the landing page after a URL change. A Windows `ONLOGON` task was not installed because system safety review requires a separate explicit approval for persistent automatic external exposure.
