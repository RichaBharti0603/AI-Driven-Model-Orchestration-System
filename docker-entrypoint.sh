#!/bin/sh
set -eu

output_dir="${M2G_OUTPUT_DIR:-/tmp/m2g-output}"
mkdir -p "$output_dir"
chown m2g:m2g "$output_dir"
exec gosu m2g "$@"
