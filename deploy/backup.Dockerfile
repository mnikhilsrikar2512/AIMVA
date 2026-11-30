# The backup job: Postgres tools (pg_dump matches the db service) plus rclone and gpg for the off-server copy.
FROM postgres:16-alpine
RUN apk add --no-cache rclone gnupg
