#!/usr/bin/env bash
# Create an internal certificate authority and a server certificate for HAIL.
#
#   deploy/create_internal_ca.sh <output-dir> <server-dns-name> [ip ...]
#   deploy/create_internal_ca.sh ./tls hail.internal 192.168.1.10
#
# Output: ca.crt (distribute to every client), hail.crt + hail.key (server only).
# The server key never leaves the host; the CA key is kept offline after signing.
set -euo pipefail

OUT=${1:-./tls}
NAME=${2:-hail.internal}
shift 2 || true
IPS=("$@")
mkdir -p "$OUT"
cd "$OUT"

openssl genrsa -out ca.key 4096
openssl req -x509 -new -key ca.key -sha256 -days 3650 -subj "/CN=HAIL Internal CA/O=HAIL" -out ca.crt

openssl genrsa -out hail.key 2048
SAN="DNS:${NAME}"
for ip in "${IPS[@]}"; do SAN="${SAN},IP:${ip}"; done
{
  echo "subjectAltName=${SAN}"
  echo "extendedKeyUsage=serverAuth"
  echo "keyUsage=digitalSignature,keyEncipherment"
} > hail.ext
openssl req -new -key hail.key -subj "/CN=${NAME}" -out hail.csr
openssl x509 -req -in hail.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 825 -sha256 \
  -extfile hail.ext -out hail.crt
rm -f hail.csr hail.ext ca.srl
chmod 600 ca.key hail.key
echo "Created $OUT/{ca.crt,hail.crt,hail.key}. Keep ca.key offline; copy ca.crt to clients (HAIL_CA_BUNDLE)."
