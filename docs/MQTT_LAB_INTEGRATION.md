# ASU MQTT lab integration — Batch C

Synthetic only. No broker, hardware or government deployment approval.

The MQTT adapter preserves the existing signed v2 packet and uses a separate
device username and exact request/receipt topic for each canonical key ID.
The bridge checks the topic, explicit scope, device public key and request
digest before forwarding the unchanged packet to the canonical HTTP API with
the corresponding operator token. The API still checks current grants,
provisioning and receipt identity. MQTT QoS 1 alone never drains the outbox.
Only the verified application receipt permits removal. The broker is not a
second system of record.

## Private lab configuration
Install the optional backend dependency using pip install -e '.[mqtt]' in
backend. Use a qualified local Mosquitto installation supporting the included
configuration (infra/mqtt/mosquitto.conf). Do not start it against production.
Supply a trusted local CA and server certificate matching the broker hostname,
restrict key and password file access, and generate distinct passwords with
mosquitto_passwd. Do not commit credentials. The example listener is loopback
only; no unauthenticated or cleartext listener. Broker persistence is off
because the edge outbox is authoritative for pending delivery. Retained
messages are disabled. The configuration has not yet been executed.

Private JSON config keys: host, port, ca_file, api_port (optional; loopback
backend), devices (array). Each device row contains binding (organization,
unit, actor, set_id, key_id, device, public_key_hex), broker_password_env
(environment variable name, used on edge), operator_token_env (environment
variable name, used by bridge). Only public keys in binding. Use separate
configuration files and secret stores for edge and bridge, with only relevant
entries. Never distribute operator JWTs to devices. The bridge password comes
from ARANYA_MQTT_BRIDGE_PASSWORD. Token validity and grants are checked again
at ingestion; token renewal and machine identity remain separate work.

From backend with an existing authorized synthetic lab:
- python -m app.mqtt_runtime acl --config PRIVATE_CONFIG
  generates exact-topic ACL text; review and install in broker ACL file.
- python -m app.mqtt_runtime bridge --config PRIVATE_BRIDGE_CONFIG
  runs the foreground bridge after the broker and API are available.
- Stage signed packets using app.edge_outbox stage with the existing private
  key file and exact queue scope.
- python -m app.mqtt_runtime drain --config PRIVATE_EDGE_CONFIG --queue PRIVATE_QUEUE --set-id SET_ID
  drains the matching queue through MQTT. No successful receipt is fabricated
  from broker publish status. Retry a blocked packet only after resolving the
  integrity or authorization issue.

References: https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html
and https://mosquitto.org/man/mosquitto-conf-5.html.

## Acceptance
Local reconstructed backend suite: 73 tests passed, 121 role-policy subchecks.
14 new MQTT contract tests include actual JWT/Ed25519 API forwarding, scoped
topic and signature denial, revoked grant denial, request/receipt correlation,
lost acknowledgement and Paho-shaped callback fake. The network transport,
TLS handshake, actual Mosquitto ACL enforcement, broker restart and process
lifecycle have NOT been tested. Paho/Mosquitto/Docker were unavailable in the
runtime. Config and dependency declarations are implementation inputs, not
evidence of live broker operation. Broker trust, secret storage, least privilege,
actual link performance and real hardware acceptance remain release gates.
