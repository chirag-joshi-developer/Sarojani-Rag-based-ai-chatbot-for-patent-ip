# Hosting apps on this VPS — guide for developers

This document explains how web apps are hosted on the shared VPS, how traffic reaches your container, and exactly what you need to do to deploy **your** app alongside existing services.

The VPS runs **one** public entry point (Traefik). Every app stays in its own project folder and connects to the same Docker network. Traefik routes by domain name and handles HTTPS certificates automatically.

---

## Big picture

```mermaid
flowchart LR
  User[Browser / client]
  DNS[DNS A record]
  VPS[VPS public IP]
  Traefik[Traefik :80 / :443]
  WebNet[Docker network: web]
  AppA[App A container]
  AppB[App B container]
  AppY[Your app container]

  User --> DNS --> VPS --> Traefik
  Traefik --> WebNet
  WebNet --> AppA
  WebNet --> AppB
  WebNet --> AppY
```

| Piece | Role |
|--------|------|
| **Traefik** (`vps-infra` repo) | Only service that binds host ports **80** and **443**. Terminates TLS, redirects HTTP→HTTPS, forwards to the right container. |
| **`web` network** | Shared Docker bridge. Traefik and every app attach here so they can talk on private IPs. |
| **Your app** | Runs in its own Compose stack. Exposes an **internal** port (e.g. 3000, 8080). **Must not** publish 80/443 on the host. |
| **DNS** | Each public hostname (e.g. `api.example.com`) must point to the VPS IP. |
| **Let's Encrypt** | First HTTPS request for a new hostname triggers a certificate; stored in Traefik’s `acme.json`. |

Traefik watches the Docker socket and only routes containers that have `traefik.enable=true` labels (`exposedByDefault: false` in our config).

---

## What is already running (you do not duplicate this)

Someone with server access maintains the **`vps-infra`** project on the VPS (often `~/Vps-infra` or similar):

1. One-time: `docker network create web`
2. Traefik started with `docker compose up -d` from that folder
3. `traefik.yml` configured with a real ACME email
4. `acme.json` permissions: `chmod 600 acme.json`

**You do not install another reverse proxy or bind 80/443 on your app.** If your Compose file maps `"80:80"` or `"443:443"`, it will conflict with Traefik or bypass the shared setup.

---

## How routing works

1. Client requests `https://your-domain.com`.
2. Traefik receives it on `:443` (cert for `your-domain.com` from Let’s Encrypt).
3. Traefik matches a **router rule** (usually `Host(\`your-domain.com\`)`) from your container’s **labels**.
4. Traefik forwards to your container’s IP on the **`web`** network at the **port** you set in `traefik.http.services.<name>.loadbalancer.server.port`.

Your app listens on that port **inside** the container. You do not need to publish that port to the host unless you want direct debugging access (usually you don’t).

---

## Before you deploy — checklist

- [ ] **Domain or subdomain** chosen (e.g. `myapp.example.com`).
- [ ] **DNS**: `A` record (or `AAAA` if using IPv6) for that hostname → VPS public IP. Wait for propagation if the domain is new.
- [ ] **Docker image** available (build on VPS, or pull from a registry).
- [ ] **Internal port** your process listens on (must match the Traefik label).
- [ ] **Environment variables / secrets** documented (use `.env` locally on VPS, never commit secrets).
- [ ] **Coordination**: router names and service names in labels must be **unique** across all apps on this VPS (use a prefix like `myapp-`).

---

## Step-by-step: add your app

### 1. Put your project on the VPS

Typical layout on the server:

```text
/root/
  Vps-infra/          ← Traefik (already running)
  my-cool-app/        ← your repo
  another-service/    ← someone else’s repo
```

Clone or copy your repo into its own directory. Traefik can stay running while you deploy.

### 2. Add `docker-compose.yml` (or extend an existing one)

Minimal pattern:

```yaml
services:
  myapp:
    image: myorg/myapp:latest   # or build: .
    restart: unless-stopped
    env_file:
      - .env
    networks:
      - web
    labels:
      - "traefik.enable=true"
      - "traefik.http.routers.myapp.rule=Host(`myapp.example.com`)"
      - "traefik.http.routers.myapp.entrypoints=websecure"
      - "traefik.http.routers.myapp.tls.certresolver=letsencrypt"
      - "traefik.http.services.myapp.loadbalancer.server.port=8080"

networks:
  web:
    external: true
```

Replace:

- `myapp` — unique router/service name on this server
- `myapp.example.com` — your hostname
- `8080` — port your app listens on **inside** the container

HTTP on port 80 is already redirected to HTTPS globally; you only need the `websecure` router for normal browser traffic.

### 3. Build and start

From your app directory:

```bash
docker compose pull    # if using a registry image
# or
docker compose build

docker compose up -d
docker compose ps
docker compose logs -f myapp
```

Traefik picks up new containers automatically (Docker provider).

### 4. Verify

```bash
# From your machine (after DNS works)
curl -I https://myapp.example.com

# On the VPS — Traefik logs (from vps-infra directory)
cd ~/Vps-infra
docker compose logs -f traefik
```

First HTTPS hit may take a few seconds while Let’s Encrypt issues a certificate.

---

## Common variations

### Subdomain vs apex domain

- Subdomain: `Host(\`api.example.com\`)` — one `A` record for `api`.
- Apex `example.com`: `Host(\`example.com\`)` — `A` on `@` (or ALIAS/ANAME depending on DNS provider).

### One container, multiple hostnames

Use one router with multiple hosts:

```yaml
- "traefik.http.routers.myapp.rule=Host(`www.example.com`) || Host(`example.com`)"
```

Or separate routers pointing at the same service port if you need different middleware later.

### Path-based routing (same domain, different apps)

Possible but easy to get wrong; prefer **one hostname per app** when you can. If you need paths, use rules like:

```yaml
- "traefik.http.routers.myapp-api.rule=Host(`example.com`) && PathPrefix(`/api`)"
```

You may need strip-prefix middleware — discuss with whoever maintains Traefik before relying on path rules.

### WebSocket / long-lived connections

Usually works through Traefik with the same labels. Ensure your app supports HTTPS behind a proxy (`X-Forwarded-*` headers) if it generates URLs or cookies.

### Database or Redis

Run DB containers on a **private** network in **your** Compose file, not on `web`, unless there is a deliberate reason to expose them. Only the HTTP app service needs `web` + Traefik labels.

Example sketch:

```yaml
services:
  myapp:
    networks:
      - web
      - internal
    labels: [ ... traefik labels ... ]

  postgres:
    networks:
      - internal

networks:
  web:
    external: true
  internal:
    driver: bridge
```

---

## Label reference (copy-paste template)

```yaml
labels:
  - "traefik.enable=true"
  - "traefik.http.routers.<UNIQUE_NAME>.rule=Host(`<YOUR_DOMAIN>`)"
  - "traefik.http.routers.<UNIQUE_NAME>.entrypoints=websecure"
  - "traefik.http.routers.<UNIQUE_NAME>.tls.certresolver=letsencrypt"
  - "traefik.http.services.<UNIQUE_NAME>.loadbalancer.server.port=<CONTAINER_PORT>"
```

`<UNIQUE_NAME>` must not clash with another app’s router on this VPS.

---

## Updating and rolling back

```bash
cd ~/my-cool-app
docker compose pull          # or build again
docker compose up -d         # recreates container if image/config changed
docker compose logs -f myapp
```

Old container is replaced; Traefik updates routes when the new container is healthy enough to register.

---

## Troubleshooting

| Symptom | Things to check |
|--------|------------------|
| **502 / Bad Gateway** | App not listening on the labeled port; app crashed; wrong `loadbalancer.server.port`; container not on `web`. |
| **404 from Traefik** | Missing `traefik.enable=true`; typo in `Host()` rule; domain in browser ≠ label; container not running. |
| **Certificate errors** | DNS not pointing to VPS; port 80 blocked (HTTP challenge uses port 80); wrong hostname in label. |
| **Port already allocated** | Your compose published 80/443 — remove those port mappings. |
| **Works on HTTP redirect loop** | Rare misconfig; ensure router uses `websecure` and TLS resolver `letsencrypt`. |

Useful commands:

```bash
docker network inspect web          # see which containers are attached
docker ps                           # all running containers
docker compose logs traefik         # from vps-infra folder
docker inspect <container>          # verify labels and networks
```

---

## Security and ops expectations

- **Secrets**: use `.env` on the VPS or Docker secrets; do not commit `.env` to git.
- **SSH / server access**: usually limited to admins; app developers often only need repo + Compose access via CI or a deploy user.
- **Firewall**: VPS should allow **80** and **443** from the internet; app ports stay internal.
- **Certificates**: managed by Traefik; do not run Certbot inside your app container for public routes on this setup.
- **`acme.json`**: contains private keys; never commit after real certs are issued; backup is an admin concern.

---

## Quick “don’ts”

- Do **not** bind host `80:80` or `443:443` on your app.
- Do **not** run a second Traefik/Caddy/nginx on 443 for the same domains.
- Do **not** reuse another team’s Traefik router name.
- Do **not** expect Traefik to route you without joining the external network **`web`**.

---

## Who to ask for what

| Need | Who |
|------|-----|
| DNS record for new subdomain | Whoever owns the domain |
| VPS SSH, Traefik down, `acme.json`, network `web` | VPS / infra maintainer |
| Your app’s image, env, Compose, labels | You (this guide) |

---

## Reference: infra repo files

| File | Purpose |
|------|---------|
| `docker-compose.yml` | Traefik service, ports 80/443, Docker socket, `web` network |
| `traefik.yml` | Entrypoints, HTTP→HTTPS redirect, Docker provider, Let’s Encrypt |
| `README.md` | Initial Traefik deployment on a fresh VPS |

For the canonical Traefik bootstrap steps, see [README.md](./README.md).

---

## Example: full minimal Node app stack

```yaml
services:
  web:
    build: .
    restart: unless-stopped
    environment:
      NODE_ENV: production
      PORT: 3000
    networks:
      - web
    labels:
      - "traefik.enable=true"
      - "traefik.http.routers.myshop.rule=Host(`shop.example.com`)"
      - "traefik.http.routers.myshop.entrypoints=websecure"
      - "traefik.http.routers.myshop.tls.certresolver=letsencrypt"
      - "traefik.http.services.myshop.loadbalancer.server.port=3000"

networks:
  web:
    external: true
```

Deploy: set DNS → `docker compose up -d` → open `https://shop.example.com`.

That is the entire integration contract with this infrastructure: **external `web` network + Traefik labels + DNS**. Everything else is your application’s normal Docker deployment.
