import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from package_lifecycle import PackageArtifactManifestV01, inspect_artifact_files
from package_lifecycle.artifacts import MAX_BACKEND_BYTES


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def files():
    return {
        "backend.py": (ROOT / "reference_packages/thermal_guardian_human/thermal_guardian/backend.py").read_bytes(),
        "plugin-spec.json": (ROOT / "contracts/thermal_guardian/0.1.0/plugin-spec.json").read_bytes(),
    }


def inspect(files, **kwargs):
    return inspect_artifact_files(package_id=kwargs.get("package_id", "thermal-guardian-human"),
                                  package_version=kwargs.get("package_version", "0.1.0"), files=files)


def test_inventory_is_reproducible_and_preserves_existing_backend_hash(files):
    result = inspect(files)
    assert result.status == "ok"
    assert inspect(dict(reversed(list(files.items())))).manifest == result.manifest
    assert result.manifest.backend_sha256 == hashlib.sha256(files["backend.py"]).hexdigest()
    assert result.manifest.artifact_sha256 != result.manifest.backend_sha256
    assert PackageArtifactManifestV01.model_validate_json(result.manifest.model_dump_json()) == result.manifest


@pytest.mark.parametrize("name", ["backend.py", "plugin-spec.json"])
def test_any_file_byte_change_invalidates_artifact_identity(files, name):
    before = inspect(files).manifest
    files[name] += b" "
    after = inspect(files).manifest
    assert before.artifact_sha256 != after.artifact_sha256
    if name == "plugin-spec.json":
        assert before.pluginspec_sha256 == after.pluginspec_sha256
        assert before.backend_sha256 == after.backend_sha256


@pytest.mark.parametrize("name", ["evidence-manifest.json", "assurance-suite.json", "provider-binding.json", "../escape", "/absolute", "extra.py"])
def test_candidate_cannot_add_host_records_or_unlisted_files(files, name):
    files[name] = b"{}"
    result = inspect(files)
    assert result.status == "error"
    assert result.issues[0].code == "artifact-files-invalid"


@pytest.mark.parametrize("source", [b"", "not-bytes", b"x" * (MAX_BACKEND_BYTES + 1)])
def test_bad_backend_bytes_are_rejected(files, source):
    files["backend.py"] = source
    assert inspect(files).status == "error"


@pytest.mark.parametrize("identity", ["../escape", "/tmp/package", "", "a/b", "UPPER"])
def test_invalid_identity_is_a_structured_failure(files, identity):
    result = inspect(files, package_id=identity)
    assert result.status == "error"
    assert result.issues[0].code == "artifact-identity-invalid"


def test_manifest_self_hash_cannot_be_replaced_without_validation(files):
    data = inspect(files).manifest.model_dump(mode="json")
    data["artifact_sha256"] = "0" * 64
    with pytest.raises(ValidationError, match="artifact digest"):
        PackageArtifactManifestV01.model_validate(data)


def test_invalid_spec_is_rejected_and_backend_is_never_imported(files, tmp_path):
    sentinel = tmp_path / "not-executed"
    files["backend.py"] = f"open({str(sentinel)!r}, 'w').write('unsafe')".encode()
    assert inspect(files).status == "ok"  # Inventory is not an assurance verdict.
    assert not sentinel.exists()
    spec = json.loads(files["plugin-spec.json"])
    spec["unknown_field"] = True
    files["plugin-spec.json"] = json.dumps(spec).encode()
    assert inspect(files).status == "error"


def test_package_version_is_part_of_artifact_identity(files):
    assert inspect(files).manifest.artifact_sha256 != inspect(files, package_version="0.1.1").manifest.artifact_sha256
