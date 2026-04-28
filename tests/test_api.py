import pytest
import json
from src.api.app import app

@pytest.fixture
def client():
    app.config['TESTING'] = True
    with app.test_client() as client:
        yield client

def test_health_endpoint_ok(client):
    resp = client.get('/api/health')
    assert resp.status_code == 200
    data = json.loads(resp.data)
    assert 'status' in data

def test_process_no_url(client):
    resp = client.post('/api/process', json={})
    assert resp.status_code == 400

def test_job_status_not_found(client):
    resp = client.get('/api/job/999')
    assert resp.status_code == 404

def test_serve_dashboard(client):
    resp = client.get('/')
    assert resp.status_code == 200

def test_edit_missing_params(client):
    resp = client.post('/api/edit', json={})
    assert resp.status_code == 400

def test_outputs_not_found(client):
    resp = client.get('/outputs/non_existent.mp4')
    assert resp.status_code == 404
