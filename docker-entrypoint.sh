#!/bin/sh
set -eu

mkdir -p /var/data/output
chown m2g:m2g /var/data /var/data/output
exec gosu m2g "$@"
