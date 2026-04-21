# Ubuntu Server Deployment Guide

Deploy the NAS Recordings Django app to run permanently on an Ubuntu server, surviving reboots and crashes.

---

## Table of Contents

1. [Prerequisites](#1-prerequisites)
2. [Transfer the Project](#2-transfer-the-project)
3. [Server Setup](#3-server-setup)
4. [Configure the App](#4-configure-the-app)
5. [Set Up Gunicorn](#5-set-up-gunicorn)
6. [Create the systemd Service](#6-create-the-systemd-service)
7. [Optional — Nginx Reverse Proxy](#7-optional--nginx-reverse-proxy)
8. [Day-to-Day Commands](#8-day-to-day-commands)
9. [Updating the App](#9-updating-the-app)

---

## 1. Prerequisites

On your Ubuntu server:

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3 python3-pip python3-venv git
```

To verify:

```bash
python3 --version   # should be 3.10+
```

---

## 2. Transfer the Project

### Option A — Copy from your Mac via `scp`

Run this on your Mac:

```bash
scp -r /Users/yadhumanikandan/Developer/nas_test_project user@<server-ip>:/opt/nas_recordings
```

### Option B — Clone from Git

```bash
git clone <your-repo-url> /opt/nas_recordings
```

### Set ownership

```bash
sudo chown -R www-data:www-data /opt/nas_recordings
```

> Replace `www-data` with whichever user will run the app if you prefer a different one.

---

## 3. Server Setup

### Create and activate a virtual environment

```bash
cd /opt/nas_recordings
python3 -m venv venv
source venv/bin/activate
```

### Install dependencies

```bash
pip install django gunicorn smbprotocol
```

> If you have a `requirements.txt`, run `pip install -r requirements.txt` instead.

### Apply migrations and collect static files

```bash
python manage.py migrate
python manage.py collectstatic --noinput
```

---

## 4. Configure the App

Open `nas_recordings/settings.py` and verify these settings for production:

```python
# Keep DEBUG = True for internal use, or set to False for strict production
DEBUG = True

# Allow your server's IP or hostname
ALLOWED_HOSTS = ['*']   # or ['192.168.x.x', 'your-hostname']

# NAS credentials — already set, just verify they're correct
NAS_CONFIG = {
    'host': '192.168.0.5',
    'username': 'RTCR002',
    'password': 'Taamul@876',
    'share': 'YEASTARP570',
    'recording_folder': 'recording',
}
```

---

## 5. Set Up Gunicorn

### Test Gunicorn manually first

```bash
cd /opt/nas_recordings
source venv/bin/activate
gunicorn --workers 3 --bind 0.0.0.0:8000 nas_recordings.wsgi:application
```

Open `http://<server-ip>:8000` in your browser. If it loads, Gunicorn is working. Press `Ctrl+C` to stop.

---

## 6. Create the systemd Service

### Create the log directory

```bash
sudo mkdir -p /var/log/nas-recordings
sudo chown www-data:www-data /var/log/nas-recordings
```

### Create the service file

```bash
sudo nano /etc/systemd/system/nas-recordings.service
```

Paste the following:

```ini
[Unit]
Description=NAS Recordings Django App
After=network.target

[Service]
Type=simple
User=www-data
Group=www-data
WorkingDirectory=/opt/nas_recordings
ExecStart=/opt/nas_recordings/venv/bin/gunicorn \
    --workers 3 \
    --bind 0.0.0.0:8000 \
    --access-logfile /var/log/nas-recordings/access.log \
    --error-logfile /var/log/nas-recordings/error.log \
    nas_recordings.wsgi:application
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

> **If you used a different path or user**, update `WorkingDirectory`, `ExecStart`, `User`, and `Group` accordingly.

### Enable and start the service

```bash
sudo systemctl daemon-reload
sudo systemctl enable nas-recordings    # auto-start on every boot
sudo systemctl start nas-recordings
```

### Verify it's running

```bash
sudo systemctl status nas-recordings
```

You should see `Active: active (running)`.

The app is now live at `http://<server-ip>:8000` and will restart automatically if it crashes or the server reboots.

---

## 7. Optional — Nginx Reverse Proxy

Skip this if port 8000 is fine. Use Nginx if you want the app on port 80 (no port number in the URL).

### Install Nginx

```bash
sudo apt install -y nginx
```

### Create the Nginx config

```bash
sudo nano /etc/nginx/sites-available/nas-recordings
```

Paste:

```nginx
server {
    listen 80;
    server_name _;   # match any hostname/IP

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }

    # Increase timeout for large WAV file transfers
    proxy_read_timeout 300s;
    proxy_send_timeout 300s;
    client_max_body_size 0;
}
```

### Enable and reload Nginx

```bash
sudo ln -s /etc/nginx/sites-available/nas-recordings /etc/nginx/sites-enabled/
sudo nginx -t                  # check for config errors
sudo systemctl enable nginx
sudo systemctl restart nginx
```

The app is now accessible at `http://<server-ip>` (no port needed).

> When using Nginx, change the Gunicorn bind in the service file from `0.0.0.0:8000` to `127.0.0.1:8000` so it's not exposed directly:
> ```
> --bind 127.0.0.1:8000
> ```
> Then run `sudo systemctl restart nas-recordings`.

---

## 8. Day-to-Day Commands

| Action | Command |
|---|---|
| Check status | `sudo systemctl status nas-recordings` |
| Start | `sudo systemctl start nas-recordings` |
| Stop | `sudo systemctl stop nas-recordings` |
| Restart | `sudo systemctl restart nas-recordings` |
| View live logs | `sudo journalctl -u nas-recordings -f` |
| View access log | `tail -f /var/log/nas-recordings/access.log` |
| View error log | `tail -f /var/log/nas-recordings/error.log` |

---

## 9. Updating the App

When you push changes to the server:

```bash
cd /opt/nas_recordings

# Pull latest code (if using git)
git pull

# Activate venv and apply any new migrations
source venv/bin/activate
python manage.py migrate
python manage.py collectstatic --noinput

# Restart the service to pick up changes
sudo systemctl restart nas-recordings
```
