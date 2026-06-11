# UniFi Captive Portal

Production-ready external captive portal for UniFi Network. It uses Flask, Jinja2 server-side rendering, local Bootstrap-compatible CSS, Gunicorn, Nginx, and `requests.Session()` for UniFi API authorization.

## Architecture

- `app.py` creates the Flask app.
- `routes/portal.py` serves `/`, `/login`, `/authorize`, `/success`, `/health`, and `/guest/s/<site>`.
- `services/unifi.py` logs in to UniFi with `POST /api/login` and authorizes guests with `POST /api/s/default/cmd/stamgr`.
- `services/firebase_auth.py` authenticates users with Firebase Authentication and stores portal activity in Firestore.
- `routes/admin.py` can mark users blocked in Firestore and, when enabled, send `block-sta` to UniFi for the user's last client MAC.
- `utils/context.py` preserves all UniFi redirect parameters while excluding student form fields from the UniFi context payload.
- `static/` contains local CSS/assets only. No CDN and no frontend framework.

The client MAC can come from an explicit client parameter such as `mac`, `client_mac`, `clientMac`, or `station_mac`. For current UniFi Network redirects where `id` is the client MAC, the portal also accepts `id` as a fallback only when it is a valid MAC address.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python app.py
```

Open:

```text
http://127.0.0.1:8000/?ssid=Guest&mac=AA:BB:CC:DD:EE:FF&ap=11:22:33:44:55:66&id=gateway-1&url=https://example.com&t=123
```

For local UI testing without a controller, set `UNIFI_ENABLE_AUTH=false` in `.env`.

## Windows Local UniFi Setup

If UniFi Network only accepts an IP address for the external portal and does not let you add `:8000`, expose the portal on standard HTTP port `80` and keep Flask internal on `8000`.

1. Start Flask:

```powershell
.\.venv\Scripts\python.exe app.py
```

2. If you can run an elevated PowerShell window, add the Windows port proxy and firewall rule:

```powershell
.\scripts\setup-windows-port80.ps1
```

This forwards:

```text
http://<THIS_PC_IP>:80 -> http://127.0.0.1:8000
```

If you only need a quick local test and cannot elevate PowerShell, run the user-mode HTTP proxy instead:

```powershell
.\.venv\Scripts\python.exe .\scripts\http_port80_proxy.py
```

The user-mode proxy also forwards port `80` to `8000`, but Windows Firewall may still require an inbound allow rule for other devices.

3. Find the PC IP address on the same LAN/VLAN reachable by UniFi guest clients:

```powershell
ipconfig
```

4. Test from another device on the guest WiFi:

```text
http://<THIS_PC_IP>/health
```

5. In UniFi Network, use the PC IP without a port:

```text
http://<THIS_PC_IP>
```

If UniFi has a separate path field, use:

```text
/guest/s/default
```

If UniFi only has a server/IP field, use only the IP and let UniFi append its guest parameters.

To remove the local port proxy later:

```powershell
.\scripts\remove-windows-port80.ps1
```

Optional Nginx alternative: `nginx/local-ip.conf` is ready for a Windows Nginx install. It listens on port `80`, serves local static files, and proxies the app to `127.0.0.1:8000`.

## UniFi Network Configuration

1. Create a UniFi admin or limited hotspot API account.
2. Configure Guest Hotspot as an external portal server.
3. Set the portal URL to your HTTPS domain, for example:

```text
https://portal.example.com/guest/s/default
```

4. Make sure the guest network pre-authorization rules allow DNS, the portal domain, and required controller access.
5. Confirm UniFi forwards the device MAC in a parameter such as `mac` or `client_mac`.
6. For local IP-only testing, allow guest clients to reach this PC on TCP `80`; the app itself remains on `127.0.0.1:8000`.

## Environment

```text
UNIFI_BASE_URL=https://192.168.1.1:8443
UNIFI_SITE=default
UNIFI_USERNAME=hotspot-api-user
UNIFI_PASSWORD=strong-controller-password
UNIFI_VERIFY_SSL=false
UNIFI_ENABLE_AUTH=true
UNIFI_ENABLE_BLOCK=false
ACCESS_MINUTES=60
DEFAULT_REDIRECT_URL=https://www.google.com
RATE_LIMIT_REDIS_ENABLED=false
REDIS_URL=redis://localhost:6379/0
QUEUE_ENABLED=false
QUEUE_NAME=portal-jobs

FIREBASE_WEB_API_KEY=your-firebase-web-api-key
FIREBASE_PROJECT_ID=your-firebase-project-id
FIREBASE_CREDENTIALS_PATH=/opt/unifi-portal/firebase-service-account.json
```

Use `UNIFI_VERIFY_SSL=true` with a valid controller certificate.
Set `UNIFI_ENABLE_BLOCK=true` only when the UniFi API user is allowed to block clients. Admin blocking always updates Firestore first; controller blocking failures are logged and returned as a warning response without undoing the Firestore block.

Firebase requirements:

- Enable Firebase Authentication email/password sign-in.
- Create a service account JSON file for Firestore server writes.
- Set either `FIREBASE_CREDENTIALS_PATH` or `FIREBASE_CREDENTIALS_JSON`.
- Firestore writes use `users/{uid}` plus `users/{uid}/connections/{autoId}` and a `carnet_index/{carnet}` guard document. Each connection stores the full `unifiContext`, authorization response, and a `student` block with UID, email, first name, last name, full name, and carnet.

## Concurrency and Redis

For shared rate limiting and background Firestore saves, enable Redis:

```text
RATE_LIMIT_REDIS_ENABLED=true
QUEUE_ENABLED=true
REDIS_URL=redis://localhost:6379/0
QUEUE_NAME=portal-jobs
```

Run the worker locally:

```powershell
.\.venv\Scripts\python.exe worker.py
```

If using Docker, set `REDIS_URL=redis://redis:6379/0` in `.env` and run:

```powershell
docker compose up --build
```

## Docker

```powershell
Copy-Item .env.example .env
docker compose up --build
```

## Ubuntu Deployment

```bash
sudo mkdir -p /opt/unifi-portal
sudo cp -r . /opt/unifi-portal
cd /opt/unifi-portal
python3 -m venv .venv
sudo .venv/bin/pip install -r requirements.txt
sudo cp .env.example .env
sudo nano .env
sudo cp systemd/unifi-portal.service /etc/systemd/system/unifi-portal.service
sudo systemctl daemon-reload
sudo systemctl enable --now unifi-portal
sudo cp nginx/portal.conf /etc/nginx/sites-available/unifi-portal
sudo ln -s /etc/nginx/sites-available/unifi-portal /etc/nginx/sites-enabled/unifi-portal
sudo nginx -t
sudo systemctl reload nginx
```

Recommended production stack: Flask + Gunicorn + Nginx + Let's Encrypt SSL or Cloudflare Tunnel.

## SSL

Use HTTPS for real captive portal deployments. With Let's Encrypt:

```bash
sudo apt install certbot python3-certbot-nginx
sudo certbot --nginx -d portal.example.com
```

If using Cloudflare Tunnel, point UniFi to the public tunnel hostname and keep Gunicorn behind Nginx locally.

## Testing

Local Flask:

```powershell
curl.exe -i "http://127.0.0.1:8000/health"
curl.exe -i "http://127.0.0.1:8000/guest/s/default?ssid=Guest&mac=AA:BB:CC:DD:EE:FF&ap=11:22:33:44:55:66&id=gateway-1&url=https://example.com&t=123"
```

Login POST:

```powershell
curl.exe -i -c cookies.txt -b cookies.txt -X POST "http://127.0.0.1:8000/login" -d "mac=AA:BB:CC:DD:EE:FF" -d "ssid=Guest" -d "email=student@catolica.edu.sv" -d "password=2022-CG-654" -d "carnet=2022-CG-654" -d "accept_terms=yes"
```

Register POST:

```powershell
curl.exe -i -c cookies.txt -b cookies.txt -X POST "http://127.0.0.1:8000/register" -d "mac=AA:BB:CC:DD:EE:FF" -d "ssid=Guest" -d "first_name=Maria" -d "last_name=Gomez" -d "email=student@catolica.edu.sv" -d "carnet=2022-CG-654" -d "password=2022-CG-654" -d "accept_terms=yes"
```

Device testing:

- Android: forget the guest network, reconnect, and confirm the captive browser opens the splash page.
- iPhone: forget the network, reconnect, and verify CNA loads `/guest/s/default`.
- HTTPS: verify static CSS loads from the same domain and no external CDN is required.
- UniFi workflow: check `logs/portal.log` for the query parameters and authorization response.

## Troubleshooting

Android white screen:

- Avoid React, Vite, SPA routing, and modern JS bundles. This project is server-rendered and works without JavaScript.
- Confirm `static/vendor/bootstrap/bootstrap.min.css` loads with HTTP 200.
- Clear captive portal cache by forgetting the WiFi network.
- Keep Firebase calls server-side. Captive browsers only submit standard HTML forms.

iPhone CNA issues:

- Use HTTPS with a trusted certificate.
- Keep pages small and avoid popups or new windows.
- Do not redirect immediately to a captive probe URL.

CSS not loading:

- Confirm Nginx serves `/static/`.
- Confirm pre-authorization rules allow the portal hostname.
- Do not use external Bootstrap CDN links.

SSL certificate problems:

- Use a public DNS name with Let's Encrypt or Cloudflare Tunnel.
- If the UniFi controller has a self-signed certificate, keep `UNIFI_VERIFY_SSL=false` only for the controller API call. The public portal should still use valid HTTPS.

DNS issues:

- Guest clients must resolve the portal domain before authorization.
- Add DNS and the portal hostname/IP to pre-authorization allowances.

UniFi redirect problems:

- Preserve `ap`, `id`, `ssid`, `url`, and `t`.
- Current UniFi Network external hotspot redirects can use `id` as the client MAC. This portal accepts it only when it has a valid MAC format, otherwise it preserves `id` as context.
- If `url` is `data:text/html`, `generate_204`, or another captive probe target, the app falls back to `DEFAULT_REDIRECT_URL`.

Firebase problems:

- If login/register returns `Firebase Web API key is not configured`, set `FIREBASE_WEB_API_KEY`.
- If authorization succeeds but Firestore save fails, verify the service account JSON and `FIREBASE_PROJECT_ID`.
- Make sure email/password authentication is enabled in the Firebase console.

Pre-authorization issues:

- Allow access to the portal domain, DNS, and any TLS termination endpoint before login.
- If the portal is behind Cloudflare Tunnel, allow the tunnel hostname.

Firewall issues:

- Nginx should listen on ports 80 and 443.
- Gunicorn should stay private on `127.0.0.1:8000` behind Nginx.
- On Windows local testing, `scripts/setup-windows-port80.ps1` adds a TCP `80` firewall rule and forwards port `80` to Flask on `8000`.
- The portal server must reach the UniFi controller API port.

## Production Hardening

- Replace `SECRET_KEY`.
- Use a dedicated UniFi API user with the minimum required permissions.
- Protect the Firebase service account JSON file and never serve it from `static/`.
- Run behind HTTPS.
- Keep `UNIFI_VERIFY_SSL=true` when your controller certificate is trusted.
- Restrict firewall access to Gunicorn.
- Monitor `logs/portal.log`.
- Tune `RATE_LIMIT_MAX_REQUESTS` for your venue size.

## Extension Points

Optional features can be added in `routes/portal.py` before authorization:

- Voucher validation.
- Email capture.
- Social login handoff.
- Analytics logging.
- MAC access limits.
- Time-of-day limits.
- Advertisement page before connect.
- Bandwidth limits through UniFi user groups.
