"""Static regression checks for qualification-only image wiring."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

class FixtureContractTests(unittest.TestCase):
    def test_wolfi_is_default_and_legacy_is_diagnostic_only(self):
        docker = (ROOT / "Dockerfile").read_text()
        stages = re.findall(r"^FROM .+$", docker, re.M)
        self.assertEqual(len(stages), 4)
        python_base = next(line for line in docker.splitlines() if line.startswith("ARG PYTHON_BASE="))
        self.assertRegex(python_base, r"^ARG PYTHON_BASE=python:3\.11-slim@sha256:[0-9a-f]{64}$")
        self.assertRegex(stages[0], r"^FROM \$\{PYTHON_BASE\} AS legacy$")
        self.assertEqual(stages[-1], "FROM os")
        self.assertIn("ARG BASE=cgr.dev/chainguard/wolfi-base@sha256:", docker)
        self.assertIn("COPY infra/qualification/wolfi-api-os-packages.lock", docker)
        self.assertIn("USER 10001:10001", docker)
        workflow = (ROOT / ".github/workflows/artifact-security.yml").read_text()
        self.assertIn("docker pull python:3.11.18-slim-trixie", workflow)
        self.assertIn('docker build --target legacy --build-arg PYTHON_BASE="$PYTHON_BASE" -t aranya-api-qualification .', workflow)
        self.assertNotIn("docker build -f infra/qualification/Dockerfile.api-wolfi", workflow)
        self.assertNotIn("httpx==", docker)
        self.assertNotIn("paho-mqtt==", docker)

    def test_reduced_api_derivative_supports_prestripped_wolfi(self):
        recipe = (ROOT / "infra/qualification/Dockerfile.api-reduced").read_text()
        self.assertIn('importlib.util.find_spec("pip")', recipe)
        self.assertIn('python -m pip uninstall -y setuptools wheel', recipe)
        self.assertIn('/opt/aranya/lib/python3.11/ensurepip', recipe)
        self.assertIn("/usr/lib/python3.11/ensurepip", recipe)
        self.assertIn('("pip","setuptools","wheel","ensurepip")', recipe)
        self.assertIn("USER 10001:10001", recipe)

    def test_reduced_frontend_uses_refreshed_immutable_distroless_base(self):
        script = (ROOT / "infra/qualification/build_reduced_web.sh").read_text()
        self.assertIn('docker pull --platform linux/amd64 "$tag"', script)
        self.assertIn("gcr.io/distroless/nodejs22-debian13:nonroot", script)
        self.assertIn("grep -E '^gcr\\.io/distroless/nodejs22-debian13@sha256:", script)
        self.assertIn("COPY --from=source /usr/local/bin/node /nodejs/bin/node", script)
        self.assertIn('docker build --platform linux/amd64 --build-arg BASE="$pinned"', script)
        self.assertIn("qualification/web-candidate-base.txt", script)

    def test_fixture_targets_are_separate(self):
        recipe = (ROOT / "infra/qualification/Dockerfile.fixture").read_text()
        mqtt, client = recipe.split("FROM aranya-wolfi-mqtt-client-fixture AS testclient")
        self.assertIn("FROM aranya-wolfi-mqtt-client-fixture AS mqtt", mqtt)
        self.assertIn("paho-mqtt==2.1.0", mqtt)
        self.assertIn("system_python=/usr/bin/python3.11", mqtt)
        self.assertIn('"$system_python" -m venv --without-pip /opt/fixture', mqtt)
        self.assertIn('"$system_python" -m pip --python /opt/fixture/bin/python', mqtt)
        self.assertIn("PYTHONPATH=/app:/opt/aranya/lib/python3.11/site-packages:/usr/local/lib/python3.11/site-packages", recipe)
        self.assertIn("addgroup -S mosquitto", mqtt)
        self.assertIn("adduser -S -D -H -G mosquitto mosquitto", mqtt)
        self.assertNotIn("httpx==", mqtt)
        self.assertIn("httpx==0.28.1", client)
        self.assertIn("openssl", client)
        self.assertNotIn("paho-mqtt==", client)
        self.assertTrue(client.strip().endswith("USER 10001:10001"))

    def test_both_mqtt_jobs_select_explicit_fixture_target(self):
        workflow = (ROOT / ".github/workflows/artifact-security.yml").read_text()
        self.assertEqual(workflow.count("docker build --target legacy -t aranya-wolfi-mqtt-client-fixture ."), 2)
        self.assertEqual(workflow.count("docker build -f infra/qualification/Dockerfile.fixture --target mqtt -t aranya-wolfi-mqtt-broker-fixture ."), 2)
        self.assertNotIn("FROM aranya-wolfi-mqtt-client-fixture", workflow)
        self.assertIn('test "$(docker inspect --format \'{{.HostConfig.ReadonlyRootfs}}\' "$cid")" = true', workflow)

    def test_browser_uses_separate_testclient_image(self):
        harness = (ROOT / "infra/qualification/web_candidate_browser.sh").read_text()
        self.assertEqual(harness.count("docker build -f infra/qualification/Dockerfile.fixture --target testclient -t aranya-paired-testclient-fixture ."), 1)
        self.assertNotIn("FROM aranya-wolfi-mqtt-client-fixture", harness)
        self.assertIn('test "$departmental_fixture_id" != "$api_expected"', harness)
        self.assertIn('test "$departmental_fixture_id" != "$candidate"', harness)

    def test_httpx_probes_use_separate_testclient_runtime(self):
        workflow = (ROOT / ".github/workflows/lab-runtime.yml").read_text()
        helper = (ROOT / "infra/qualification/run_testclient_probe.sh").read_text()
        self.assertIn("docker build -f infra/qualification/Dockerfile.fixture --target testclient -t aranya-paired-testclient-fixture .", workflow)
        self.assertIn('--network "container:$network_container"', helper)
        self.assertIn("aranya-paired-testclient-fixture -m \"$module\"", helper)
        self.assertNotIn("api python -m pip install --no-cache-dir httpx", workflow)
        self.assertNotIn("aranya-epoch-mutation-browser python -m pip install", workflow)
        self.assertIn("ARANYA_COMMERCIAL_FIELD_FIXTURE_IMAGE", workflow)
        self.assertIn("aranya-paired-testclient-fixture", workflow)
        for module in (
            "db_login_probe",
            "lifecycle_login_probe",
            "gateway_workspace_probe",
            "gateway_write_probe",
            "gateway_native_probe",
            "restricted_observation_probe",
            "restricted_numeric_probe",
            "restricted_runtime_probe",
            "commercial_native_probe",
            "commercial_read_login_probe",
            "commercial_handover_native_probe",
            "commercial_write_probe",
            "commercial_mediated_api_probe",
            "commercial_review_write_probe",
            "commercial_mediated_review_probe",
            "commercial_handover_write_probe",
            "commercial_mediated_handover_probe",
            "commercial_identity_canonical_probe",
            "commercial_epoch_application_probe",
            "commercial_epoch_mutation_browser_lab",
            "commercial_source_event_probe",
            "commercial_source_authority_probe",
            "commercial_source_attested_probe",
            "commercial_source_governance_probe",
        ):
            self.assertIn(f"run_testclient_probe.sh app.{module}", workflow)

    def test_native_mqtt_uses_external_fixture_without_api_install(self):
        workflow = (ROOT / ".github/workflows/lab-runtime.yml").read_text()
        mqtt = workflow.split("      - name: Native TLS MQTT device provisioning, telemetry and review journey", 1)[1].split("      - name:", 1)[0]
        self.assertNotIn("apt-get", workflow)
        self.assertNotIn("paho-mqtt", workflow)
        self.assertIn('docker tag "$api_image" aranya-wolfi-mqtt-client-fixture', mqtt)
        self.assertIn("Dockerfile.fixture --target mqtt", mqtt)
        self.assertIn('test "$fixture" != "$api_image"', mqtt)
        self.assertIn('--network "container:$api"', mqtt)
        self.assertIn('--entrypoint python "$fixture" -m app.lab_demo --mqtt', mqtt)
        self.assertEqual(mqtt.count('docker exec "$api" python -c "$clean_probe"'), 2)
        self.assertIn('find_spec("paho") is None', mqtt)
        self.assertIn('shutil.which("mosquitto") is None', mqtt)
        self.assertIn("4/4 passed", mqtt)
        self.assertIn("SELECT count(*) FROM virtual_signed_events", mqtt)
        self.assertIn('test "$(docker inspect --format \'{{.Image}}\' "$api")" = "$api_image"', mqtt)

if __name__ == "__main__":
    unittest.main()
