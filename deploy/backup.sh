#!/bin/sh
# Nightly backups: a compressed Postgres dump and a tarball of uploads, kept BACKUP_KEEP_DAYS days on the server,
# and (when OFFSITE_REMOTE is set) an encrypted copy of both sent off the server, kept OFFSITE_KEEP_DAYS days there.
#   sh backup.sh once      one backup now (and the off-server copy)
#   sh backup.sh loop      every day at BACKUP_HOUR_UTC (what the compose service runs)
#   sh backup.sh offsite   send the newest local backup off the server again
#   sh backup.sh check     prove the off-server copy works: list it and fetch + decrypt the newest dump
#   sh backup.sh fetch [stamp]   bring an off-server backup (default: the newest) back into /backups, decrypted,
#                                ready for ./restore.sh (for a new server after the old one is gone)
#
# Off-server copy (docs/DEPLOY.md, "Backups"): any rclone remote, configured with environment variables, e.g.
# Cloudflare R2 or Backblaze B2 (S3-compatible):
#   OFFSITE_REMOTE=offsite:aimva-backups          bucket (and optional folder) on the remote named "offsite"
#   RCLONE_CONFIG_OFFSITE_TYPE=s3
#   RCLONE_CONFIG_OFFSITE_PROVIDER=Cloudflare     (or Backblaze, AWS, Wasabi...)
#   RCLONE_CONFIG_OFFSITE_ACCESS_KEY_ID=...  RCLONE_CONFIG_OFFSITE_SECRET_ACCESS_KEY=...
#   RCLONE_CONFIG_OFFSITE_ENDPOINT=https://<account>.r2.cloudflarestorage.com
#   BACKUP_PASSPHRASE=...                         files are encrypted (AES-256, gpg) before they leave the server
#   BACKUP_PING_URL=https://hc-ping.com/<uuid>    optional: pinged after each good backup, "/fail" after a bad one
set -eu
KEEP="${BACKUP_KEEP_DAYS:-14}"
HOUR="${BACKUP_HOUR_UTC:-21}"
DIR="${BACKUP_DIR_IN:-/backups}"
OFFSITE_KEEP="${OFFSITE_KEEP_DAYS:-30}"
APPDATA="${APPDATA_DIR:-/appdata}"
export RCLONE_CONFIG="${RCLONE_CONFIG:-/dev/null}"  # remotes come from RCLONE_CONFIG_<NAME>_* variables

log() { echo "$(date -u +%FT%TZ) $*"; }

ping_status() {  # $1 = "" (ok) or "/fail"
  [ -n "${BACKUP_PING_URL:-}" ] || return 0
  wget -q -T 10 -O /dev/null "${BACKUP_PING_URL%/}$1" 2>/dev/null || log "could not reach BACKUP_PING_URL"
}

encrypt() {  # $1 = file -> $1.gpg
  printf '%s' "$BACKUP_PASSPHRASE" | gpg --batch --yes --quiet --pinentry-mode loopback --passphrase-fd 0 \
    --symmetric --cipher-algo AES256 --output "$1.gpg" "$1"
}

offsite() {  # $1 = stamp
  [ -n "${OFFSITE_REMOTE:-}" ] || { log "off-server copy is OFF (set OFFSITE_REMOTE): this backup is only on this server"; return 0; }
  [ -n "${BACKUP_PASSPHRASE:-}" ] || { log "OFFSITE_REMOTE is set but BACKUP_PASSPHRASE is empty: refusing to send unencrypted data"; return 1; }
  for f in "$DIR/aimva-$1.dump" "$DIR/uploads-$1.tgz"; do
    [ -f "$f" ] || continue
    encrypt "$f"
    rclone copyto --retries 5 --low-level-retries 10 "$f.gpg" "$OFFSITE_REMOTE/$(basename "$f").gpg"
    rm -f "$f.gpg"
  done
  rclone delete --min-age "${OFFSITE_KEEP}d" "$OFFSITE_REMOTE" --include 'aimva-*.dump.gpg' --include 'uploads-*.tgz.gpg' || \
    log "could not prune old off-server backups (the new one was sent)"
  log "off-server copy ok: $OFFSITE_REMOTE/aimva-$1.dump.gpg"
}

backup() {
  stamp=$(date -u +%Y%m%d-%H%M%S)
  pg_dump --format=custom --no-owner --file="$DIR/aimva-$stamp.dump.tmp"
  mv "$DIR/aimva-$stamp.dump.tmp" "$DIR/aimva-$stamp.dump"
  if [ -d "$APPDATA" ]; then
    tar -czf "$DIR/uploads-$stamp.tgz.tmp" -C "$APPDATA" . && mv "$DIR/uploads-$stamp.tgz.tmp" "$DIR/uploads-$stamp.tgz"
  fi
  find "$DIR" -name 'aimva-*.dump' -mtime "+$KEEP" -delete
  find "$DIR" -name 'uploads-*.tgz' -mtime "+$KEEP" -delete
  log "backup ok: aimva-$stamp.dump ($(du -h "$DIR/aimva-$stamp.dump" | cut -f1))"
  offsite "$stamp"
}

newest_stamp() {
  ls -1 "$DIR"/aimva-*.dump 2>/dev/null | sort | tail -n 1 | sed 's/.*aimva-\(.*\)\.dump/\1/'
}

check() {
  [ -n "${OFFSITE_REMOTE:-}" ] || { echo "OFFSITE_REMOTE is not set: there is no off-server copy to check."; return 1; }
  rclone lsl "$OFFSITE_REMOTE" --include 'aimva-*.dump.gpg' | sort -k2,3 | tail -n 5
  latest=$(rclone lsf "$OFFSITE_REMOTE" --include 'aimva-*.dump.gpg' | sort | tail -n 1)
  [ -n "$latest" ] || { echo "No backups found at $OFFSITE_REMOTE"; return 1; }
  tmp=$(mktemp -d)
  rclone copyto "$OFFSITE_REMOTE/$latest" "$tmp/$latest"
  printf '%s' "$BACKUP_PASSPHRASE" | gpg --batch --quiet --pinentry-mode loopback --passphrase-fd 0 \
    --decrypt --output "$tmp/latest.dump" "$tmp/$latest"
  tables=$(pg_restore --list "$tmp/latest.dump" | grep -c ' TABLE public ' || true)
  rm -rf "$tmp"
  echo "OK: $latest downloads, decrypts and lists $tables tables."
}

fetch() {  # $1 = stamp, or empty for the newest
  [ -n "${OFFSITE_REMOTE:-}" ] || { echo "OFFSITE_REMOTE is not set."; return 1; }
  stamp="${1:-}"
  [ -n "$stamp" ] || stamp=$(rclone lsf "$OFFSITE_REMOTE" --include 'aimva-*.dump.gpg' | sort | tail -n 1 | sed 's/aimva-\(.*\)\.dump\.gpg/\1/')
  [ -n "$stamp" ] || { echo "No backups found at $OFFSITE_REMOTE"; return 1; }
  for name in "aimva-$stamp.dump" "uploads-$stamp.tgz"; do
    if rclone copyto "$OFFSITE_REMOTE/$name.gpg" "$DIR/$name.gpg" 2>/dev/null; then
      printf '%s' "$BACKUP_PASSPHRASE" | gpg --batch --yes --quiet --pinentry-mode loopback --passphrase-fd 0 \
        --decrypt --output "$DIR/$name" "$DIR/$name.gpg"
      rm -f "$DIR/$name.gpg"
      echo "fetched $DIR/$name"
    fi
  done
  echo "Next, on the host: ./restore.sh backups/aimva-$stamp.dump backups/uploads-$stamp.tgz"
}

run() {  # one backup with the monitoring ping
  if backup; then ping_status ""; else log "BACKUP FAILED"; ping_status "/fail"; return 1; fi
}

case "${1:-once}" in
  once) run ;;
  offsite)
    s=$(newest_stamp); [ -n "$s" ] || { echo "no local backup yet"; exit 1; }
    offsite "$s" ;;
  check) check ;;
  fetch) fetch "${2:-}" ;;
  loop)
    run || true  # one at start, so a fresh server is never without a backup
    while true; do
      now=$(date -u +%s)
      next=$(date -u -d "@$(( (now / 86400) * 86400 + HOUR * 3600 ))" +%s 2>/dev/null || echo $((now + 86400)))
      [ "$next" -le "$now" ] && next=$((next + 86400))
      sleep $((next - now))
      run || true
    done ;;
  *) echo "usage: $0 once|loop|offsite|check|fetch [stamp]"; exit 2 ;;
esac
