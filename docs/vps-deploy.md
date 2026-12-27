# Deploying to a VPS (step by step)

You will run everything from the Terminal app on your Mac. Copy and paste one block at a time.
Target: one rented server, about 100 users per day, website and mobile app on one domain.

## 1. What to buy

- 8 vCPU, 16 GB RAM, 160 GB+ SSD, Ubuntu 24.04, full KVM virtualization, root access. (PIKAMC Cloud VM EPYC 8 is the candidate.)
- A domain name (any registrar).
- This runs CPU-only upscaling: a video can take many minutes. One job runs at a time by design.

## 2. Ask the host these 4 questions (get answers in writing)

1. Is it full KVM with root access, and can I install Docker? (OpenVZ/LXC containers often cannot.)
2. Is sustained 100 percent CPU use allowed? Upscaling keeps all cores busy for long periods.
3. What are the exact CPU limits (dedicated or shared cores, any throttling, bandwidth cap)?
4. What is your privacy policy: who can access my disk and snapshots, and where is the data stored?

Do not buy until 1 and 2 are answered "yes" in writing.

## 3. Point your domain at the server

At your domain registrar, add an **A record**: name `@` (or `upscale` for a subdomain), value = the server's IP address. Wait 5 to 30 minutes. Check from your Mac:

```bash
dig +short upscale.example.com     # must print the server IP
```

## 4. First-time setup

```bash
ssh root@SERVER_IP
# on the server:
apt-get update && apt-get install -y git
git clone REPO_URL /opt/upscale/app      # use the repository URL you were given
cd /opt/upscale/app
bash scripts/deploy/setup-ubuntu.sh      # installs Docker, firewall; answer the prompts
```

Create the secrets file:

```bash
cp .env.production.example .env
chmod 600 .env
nano .env        # fill DOMAIN, ACME_EMAIL and the secrets
```

Generate each secret with `openssl rand -hex 32` and paste it after `JWT_SECRET=`, `DB_PASSWORD=`, `REDIS_PASSWORD=`, `SIGNED_URL_SECRET=` (a different one each time). Save in nano with Ctrl+O, Enter, Ctrl+X. Never share or commit `.env`.

Start it (the first build takes about 10 to 20 minutes):

```bash
bash scripts/deploy/deploy.sh
```

Add the daily backup:

```bash
( crontab -l 2>/dev/null; echo '15 3 * * * /opt/upscale/app/scripts/deploy/backup.sh >> /var/log/upscale-backup.log 2>&1' ) | crontab -
```

## 5. First-run checklist

- [ ] `bash scripts/deploy/healthcheck.sh` shows every service healthy and `https://YOURDOMAIN/health: ok`.
- [ ] Open `https://YOURDOMAIN` in a browser: padlock shown, page loads.
- [ ] Register an account, confirm the verification/reset email arrives (set `EMAIL_BACKEND=smtp` or mails only appear in the log).
- [ ] Upscale one small image, then one short video; download both results and look at them.
- [ ] Sign out and sign in again.
- [ ] `https://YOURDOMAIN/docs` loads (API docs).
- [ ] From your Mac, `nc -zv SERVER_IP 5432` and `nc -zv SERVER_IP 6379` must FAIL (database and Redis are not public).
- [ ] Run a backup once (`bash scripts/deploy/backup.sh`) and check a file appears in `/opt/upscale/backups`. Copy backups off the server regularly.
- [ ] Add yourself to `ADMIN_EMAILS` (verified account) if you need admin.

## 6. Update

```bash
ssh root@SERVER_IP
cd /opt/upscale/app
bash scripts/deploy/backup.sh      # always back up first
bash scripts/deploy/deploy.sh      # pulls, rebuilds, restarts, waits for health
```

## 7. Roll back

`deploy.sh` prints the previous version when it finishes (also saved in `.previous-deploy`).

```bash
bash scripts/deploy/deploy.sh PREVIOUS_ID
```

If the bad update changed the database, also restore the backup: see `scripts/deploy/restore.md`.

## Copy backups off the server

Backups in `/opt/upscale/backups` sit on the same disk as the app. Copy them to a machine you own, for example daily from that machine:

```bash
rsync -az --ignore-existing user@YOUR_SERVER:/opt/upscale/backups/ ~/upscale-backups/
# or one file: scp user@YOUR_SERVER:/opt/upscale/backups/db-YYYY-MM-DD-HHMM.sql.gz .
```

## 8. See logs

```bash
cd /opt/upscale/app
docker compose -f docker-compose.prod.yml logs --tail 100 api
docker compose -f docker-compose.prod.yml logs -f worker      # live; Ctrl+C to stop
```
Service names: `caddy`, `frontend`, `api`, `worker`, `beat`, `db`, `redis`. Logs rotate automatically (5 files of 10 MB each).

## 9. The site is down: what to do

1. `bash scripts/deploy/healthcheck.sh` and read which service is not healthy.
2. `docker compose -f docker-compose.prod.yml logs --tail 100 SERVICE` for that service.
3. Restart it: `docker compose -f docker-compose.prod.yml restart SERVICE`. Or everything: `... up -d`.
4. Certificate or browser warning: check DNS (`dig +short YOURDOMAIN`) and that ports 80 and 443 are open; read `logs caddy`.
5. Disk full: `df -h` and `docker system prune` (it asks before deleting; never use `--volumes`).
6. Server unreachable by SSH: use the host's web console or reboot from their panel; containers restart by themselves.
7. Still broken after the last update: roll back (section 7).

## 10. Run the same stack locally on a Mac (Colima, no Docker Desktop)

Colima is a free command-line tool that provides the Linux virtual machine Docker needs on a Mac. Docker containers are Linux programs, so a Mac must run a small Linux VM somewhere; Colima does it without the Desktop app.

```bash
brew install colima docker docker-compose
colima start --cpu 4 --memory 8
cp .env.production.example .env      # set DOMAIN=localhost and fill the secrets
docker compose -f docker-compose.prod.yml --env-file .env up -d --build
```

With `DOMAIN=localhost` Caddy serves `https://localhost` with its own local certificate (the browser warns once). Mobile builds and Google sign-in need a real domain. Stop with `colima stop`.

## Settings reference

All variables, with defaults and how to generate secrets, are in `.env.production.example`. Compose refuses to start when `DOMAIN`, `JWT_SECRET`, `DB_PASSWORD` or `REDIS_PASSWORD` is missing. Fixed by the compose file: `ENVIRONMENT=production`, `RATE_LIMIT_BACKEND=redis`, `TRUSTED_PROXIES=172.30.0.0/24` (the Caddy network), `STORAGE_BACKEND=local`, worker concurrency 1.
