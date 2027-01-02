# Self-hosting TradeMind on a private LAN

The primary deployment is Render + Neon (see [../docs/DEPLOYMENT.md](../docs/DEPLOYMENT.md)).
This guide is the alternative for a single private-LAN host.

Two supported layouts. In both: PostgreSQL holds the application database; `/var/lib/hail`
holds documents and Parquet datasets; TLS comes from the internal CA; the port is open to the
LAN subnet only.

## 0. Prerequisites

- A host on the LAN with a fixed private address (example below: `192.168.1.10`, name `hail.internal`).
- Python 3.11+ (layout A) or Docker + Compose (layout B).
- OpenSSL.

## 1. Internal certificate authority

```bash
deploy/create_internal_ca.sh ./tls hail.internal 192.168.1.10
```

Produces `ca.crt` (distribute to clients), `hail.crt` and `hail.key` (server only). Move
`ca.key` offline after signing. Clients trust only this CA.

## 2A. Systemd (recommended for a single host)

```bash
sudo useradd -r -m -d /opt/hail -s /usr/sbin/nologin hail
sudo mkdir -p /var/lib/hail /etc/hail/tls && sudo chown hail:hail /var/lib/hail
sudo cp -r . /opt/hail && cd /opt/hail && sudo -u hail python3 -m venv .venv && sudo -u hail .venv/bin/pip install ".[dev]" "psycopg[binary]"
sudo cp tls/hail.crt tls/hail.key /etc/hail/tls/ && sudo chmod 600 /etc/hail/tls/hail.key
sudo -u postgres createuser -P hail && sudo -u postgres createdb -O hail hail     # PostgreSQL role + database
cp .env.example /etc/hail/hail.env      # edit host, database URL, secret, admin password, cert paths
sudo chmod 600 /etc/hail/hail.env && sudo chown hail:hail /etc/hail/hail.env
sudo cp deploy/hail.service /etc/systemd/system/ && sudo systemctl enable --now hail
```

## 2B. Docker Compose

```bash
cp .env.example .env     # HAIL_DB_PASSWORD, HAIL_SECRET_KEY, HAIL_ADMIN_PASSWORD, HAIL_BIND_IP=192.168.1.10
docker compose up -d --build
```

The backend is published only on `HAIL_BIND_IP:8443` with TLS; PostgreSQL is not published.

## 3. Firewall

```bash
sudo ufw allow from 192.168.1.0/24 to any port 8443 proto tcp
sudo ufw deny 8443/tcp
```

Do **not** forward the port on the router. Do not set `HAIL_ALLOW_PUBLIC=1` on a host.

## 4. Clients

- Browser: `https://hail.internal:8443/` (the internal CA must be trusted by the browser; or
  use the host IP if it is in the certificate's SAN).
- Desktop: `HAIL_URL=https://hail.internal:8443 HAIL_CA_BUNDLE=/path/to/ca.crt python -m hail.desktop`

## 5. Verify after deployment

```bash
curl --cacert tls/ca.crt https://192.168.1.10:8443/api/health          # {"status":"ok",...}
curl --cacert tls/ca.crt https://192.168.1.10:8443/api/memory/search?q=x  # 401 unauthenticated
```

Then sign in, create a document in the browser and search for it from the desktop client.

## 6. AI providers (optional)

Set `HAIL_AI_PROVIDERS` and the key variables as described in `.env.example`, restart the
service, and confirm `GET /api/agents/providers` lists the roles. Keys never leave the server.
