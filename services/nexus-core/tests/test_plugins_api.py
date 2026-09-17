"""HTTP observation must not acquire the resident runtime or mutate its store."""
import asyncio
import sqlite3
import threading

from fastapi import Depends, FastAPI
import httpx
import pytest

import api_routes
import nexus_auth
from package_lifecycle import catalog
from package_lifecycle.models import LifecycleError
from tests.test_package_catalog import metadata_store, metadata_reader, catalog_evidence, store_authority
from tests.test_assurance import artifacts


def request(monkeypatch, root, *, token=None):
    monkeypatch.setenv('NEXUS_LIFECYCLE_ROOT', str(root))
    app = FastAPI(dependencies=[Depends(nexus_auth.require_token)])
    api_routes.register_api_routes(app, None, None)

    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
            return await client.get('/api/plugins?root=/ignored', headers={'X-Nexus-Token': token} if token else {})
    return asyncio.run(run())


def test_missing_store_is_not_created(monkeypatch, tmp_path):
    root = tmp_path / 'absent'
    response = request(monkeypatch, root)
    assert response.status_code == 503
    assert response.json()['code'] == 'database-missing'
    assert response.headers['cache-control'] == 'no-store'
    assert not root.exists()


def test_observation_does_not_write_or_open_runtime(monkeypatch, metadata_store, metadata_reader):
    repository, connection, _ = metadata_store
    before = list(connection.iterdump())
    files = {p.relative_to(repository.root): p.read_bytes() for p in repository.root.rglob('*') if p.is_file()}
    def forbidden(*args, **kwargs):
        pytest.fail('observer attempted repository open or artifact verification')
    monkeypatch.setattr(api_routes.PackageRepository, 'open', forbidden)
    monkeypatch.setattr(api_routes.PackageRepository, '_verify', forbidden)
    main_thread = threading.get_ident()
    def read(repo):
        assert threading.get_ident() != main_thread
        return metadata_reader(repo)
    monkeypatch.setattr(api_routes, 'read_catalog', read)
    response = request(monkeypatch, repository.root)
    assert response.status_code == 200
    assert response.json()['packages'][0]['versions'][0]['assessment'] is None
    assert response.json()['host_availability'] == 'not-observed'
    assert response.headers['cache-control'] == 'no-store'
    assert list(connection.iterdump()) == before
    assert files == {p.relative_to(repository.root): p.read_bytes() for p in repository.root.rglob('*') if p.is_file()}
    for field in ('grant', 'manifest', 'backend.py', 'assessment_id', 'approval_id', str(repository.root)):
        assert field not in response.text


def test_empty_catalog_is_success(monkeypatch, metadata_store, metadata_reader):
    repository, connection, _ = metadata_store
    # Use a real empty current schema, without opening the repository.
    from package_lifecycle.database import ensure_schema
    root = repository.root.parent / 'empty'
    root.mkdir(mode=0o700)
    with sqlite3.connect(root / 'lifecycle.sqlite3') as empty:
        ensure_schema(empty, new=True, migrate=False, checkpoint=lambda _: None, validate_legacy=lambda _: None)
    response = request(monkeypatch, root)
    assert response.status_code == 200
    assert response.json()['packages'] == []


@pytest.mark.parametrize('approved', [False, True])
def test_assessment_summary(monkeypatch, metadata_store, metadata_reader, catalog_evidence, approved):
    repository, _, record = metadata_store
    store_authority(metadata_store, catalog_evidence, approved=approved)
    response = request(monkeypatch, repository.root)
    assert response.status_code == 200
    package = response.json()['packages'][0]
    assert package['deployment'] is None
    assert package['versions'][0]['state'] == ('approved' if approved else 'tested')
    assert package['versions'][0]['assessment'] == {
        'status': 'passed', 'created_at': record.created_at, 'verification_codes': [],
    }
    if approved:
        review = package['versions'][0]['review']
        assert review['exposed_actions'] == []
        assert review['policy']['safe_state_on'] is False
        assert review['evidence']['status'] == 'passed'
    else:
        assert package['versions'][0]['review'] is None


def test_authentication_runs_before_catalog(monkeypatch, tmp_path):
    monkeypatch.setattr(nexus_auth, 'ENFORCED', True)
    monkeypatch.setattr(nexus_auth, 'API_TOKEN', 'test-only')
    def forbidden(*args, **kwargs):
        pytest.fail('unauthenticated catalog read')
    monkeypatch.setattr(api_routes, 'read_catalog', forbidden)
    assert request(monkeypatch, tmp_path).status_code == 401
    assert request(monkeypatch, tmp_path, token='incorrect').status_code == 401
    monkeypatch.setattr(api_routes, 'read_catalog', catalog.read_catalog)
    assert request(monkeypatch, tmp_path, token='test-only').status_code == 503


@pytest.mark.parametrize('code', ['unsupported-platform', 'database-invalid', 'database-busy'])
def test_storage_errors_are_structured(monkeypatch, tmp_path, code):
    def unavailable():
        raise LifecycleError(code, 'Unavailable')
    monkeypatch.setattr(catalog, 'check_platform', unavailable)
    response = request(monkeypatch, tmp_path)
    assert response.status_code == 503
    assert response.json()['code'] == code
    assert response.headers['cache-control'] == 'no-store'


def test_failed_assessment_is_exposed_as_history(monkeypatch, metadata_store, metadata_reader, catalog_evidence):
    from assurance.models import EvidenceManifestV01
    from plugin_contracts.canonical import canonical_sha256
    repository, connection, _ = metadata_store
    record = store_authority(metadata_store, catalog_evidence, approved=False)
    assessment = repository._host_record(connection, 'assessments', record.assessment_id)
    payload = assessment.manifest.model_dump(mode='json')
    payload['status'] = 'failed'
    payload['summary']['passed'] -= 1
    payload['summary']['failed'] += 1
    payload['scenarios'][0]['status'] = 'failed'
    payload['scenarios'][0]['differences'] = [{'field': 'status', 'expected': 'ok', 'actual': 'error'}]
    manifest = EvidenceManifestV01.model_validate(payload)
    failed = assessment.model_copy(update={'manifest': manifest, 'manifest_sha256': canonical_sha256(manifest).value,
                                          'verification_codes': ('assurance-failed',)})
    connection.execute('UPDATE assessments SET payload=?,sha256=? WHERE id=?',
                       (failed.model_dump_json(), canonical_sha256(failed).value, record.assessment_id))
    repository._revise(connection, record, 'draft', 'assurance-failed', assessment_id=record.assessment_id)
    connection.commit()
    response = request(monkeypatch, repository.root)
    assert response.status_code == 200
    version = response.json()['packages'][0]['versions'][0]
    assert version['state'] == 'draft'
    assert version['assessment']['status'] == 'failed'
    assert version['assessment']['verification_codes'] == ['assurance-failed']
