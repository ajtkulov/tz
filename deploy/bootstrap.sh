#!/bin/sh
# Start Common Time under supervisord. The user launchd domain on this Mac
# rejects new services from an SSH session, so reboot is handled with cron.
set -e
cd /Users/pavel/code/tz
if [ ! -f .env ]; then
  secret=$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(32))')
  printf 'SESSION_SECRET=%s\n' "$secret" > .env
  chmod 600 .env
fi
mkdir -p data
rm -f "$HOME/Library/LaunchAgents/com.pavel.common-time.plist"
if ! .venv/bin/supervisorctl -c deploy/supervisord.conf status >/dev/null 2>&1; then
  .venv/bin/supervisord -c deploy/supervisord.conf
fi
line='@reboot /Users/pavel/code/tz/.venv/bin/supervisord -c /Users/pavel/code/tz/deploy/supervisord.conf'
(crontab -l 2>/dev/null | grep -v 'code/tz/deploy/supervisord.conf' || true
 printf '%s\n' "$line") | crontab -
echo supervisor_ready
