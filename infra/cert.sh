#!/usr/bin/env bash
# Локальная CA и список отзыва для учебного стенда.
set -eu
cd /var/lib/tasks-exam
mkdir -p ca tls
if [[ ! -s ca/root.crt ]]; then
    openssl req -x509 -newkey rsa:2048 -nodes -days 730 -subj "/CN=Tasks local CA" \
        -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign" \
        -keyout ca/root.key -out ca/root.crt 2>/dev/null
    touch ca/index
    echo 1000 > ca/serial
fi
cat > ca/config <<'EOF'
[ca]
default_ca = local
[local]
database = ca/index
new_certs_dir = ca
serial = ca/serial
private_key = ca/root.key
certificate = ca/root.crt
default_md = sha256
default_days = 90
default_crl_days = 90
policy = names
x509_extensions = server
[names]
commonName = supplied
[server]
basicConstraints = critical,CA:FALSE
subjectAltName = DNS:localhost,IP:127.0.0.1
extendedKeyUsage = serverAuth
EOF
if [[ -f tls/server.crt ]] && openssl verify -CAfile ca/root.crt tls/server.crt >/dev/null 2>&1; then
    cp tls/server.crt ca/previous.crt
    openssl ca -config ca/config -revoke ca/previous.crt
fi
openssl req -new -newkey rsa:2048 -nodes -subj /CN=localhost \
    -keyout ca/new.key -out ca/new.csr 2>/dev/null
openssl ca -batch -notext -config ca/config -in ca/new.csr -out ca/new.crt
openssl ca -config ca/config -gencrl -out ca/revoked.crl
openssl verify -CAfile ca/root.crt -crl_check -CRLfile ca/revoked.crl ca/new.crt
install -m 600 -o 101 -g 101 ca/new.key tls/server.key
install -m 644 ca/new.crt tls/server.crt
