#!/bin/sh
mkdir -p \
  /Users/pavel/code/tz/data/nginx/client_body_temp \
  /Users/pavel/code/tz/data/nginx/proxy_temp \
  /Users/pavel/code/tz/data/nginx/fastcgi_temp \
  /Users/pavel/code/tz/data/nginx/uwsgi_temp \
  /Users/pavel/code/tz/data/nginx/scgi_temp
exec /usr/local/bin/nginx \
  -p /Users/pavel/code/tz/deploy/nginx \
  -c /Users/pavel/code/tz/deploy/nginx/nginx.conf \
  -g "daemon off;"
