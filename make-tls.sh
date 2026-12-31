#!/bin/bash
# Generate a private local CA and a server certificate with an IP SAN.
set -euo pipefail
umask 077
IP="${1:?Usage: ./make-tls.sh IP [private-output-directory]}"
DIR="${2:-$HOME/.vcloud/tls}"
python3 - "$IP" <<'PY'
import ipaddress,sys
ipaddress.IPv4Address(sys.argv[1])
PY
mkdir -p "$DIR"
if [ -e "$DIR/ca.key" ] || [ -e "$DIR/server.key" ]; then
  echo "Certificate files already exist. Use a fresh directory for a new certificate." >&2
  exit 1
fi
cat > "$DIR/ca.cnf" <<EOF
[req]
distinguished_name = dn
x509_extensions = v3_ca
prompt = no
[dn]
CN = VCloud Local CA
[v3_ca]
basicConstraints = critical, CA:TRUE
keyUsage = critical, keyCertSign, cRLSign
subjectKeyIdentifier = hash
EOF
cat > "$DIR/server.cnf" <<EOF
[req]
distinguished_name = dn
prompt = no
[dn]
CN = VCloud
[server_ext]
basicConstraints = critical, CA:FALSE
keyUsage = critical, digitalSignature, keyEncipherment
extendedKeyUsage = serverAuth
subjectAltName = IP:$IP
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid,issuer
EOF
openssl req -x509 -newkey rsa:3072 -nodes -sha256 -days 3650 -keyout "$DIR/ca.key" -out "$DIR/ca.crt" -config "$DIR/ca.cnf"
openssl req -new -newkey rsa:2048 -nodes -keyout "$DIR/server.key" -out "$DIR/server.csr" -config "$DIR/server.cnf"
openssl x509 -req -sha256 -days 365 -in "$DIR/server.csr" -CA "$DIR/ca.crt" -CAkey "$DIR/ca.key" -CAcreateserial -extfile "$DIR/server.cnf" -extensions server_ext -out "$DIR/server.crt"
openssl x509 -in "$DIR/ca.crt" -outform DER -out "$DIR/VCloud-CA.cer"
chmod 600 "$DIR/"*.key
echo "Created certificate for $IP in $DIR."
echo "Import ONLY VCloud-CA.cer on your authorized devices. Never share *.key."
echo "Keep the CA private key offline after generation; trust only your own generated certificate."
