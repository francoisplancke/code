import admin


def test_admin_rejects_nonlocal_clients_and_hosts():
    client = admin.app.test_client()
    assert client.get('/', environ_base={'REMOTE_ADDR': '192.168.10.5'}).status_code == 403
    assert client.get('/', headers={'Host': 'external.example'}).status_code in (400, 403)


def test_admin_renders_live_progress_and_worker(monkeypatch):
    monkeypatch.setenv('DATABASE_DSN', 'placeholder')
    monkeypatch.setattr(admin, 'load_dashboard', lambda dsn, selected: {
        'cohorts': [{'cohort_id': 'pilot'}], 'selected': 'pilot', 'totals': {
            'local': dict(total=30, pending=20, active=1, finished=9, usable=7,
                          failed=2, candidates=12)
        }, 'progress': [], 'history': [], 'failures': [], 'catalog': [],
    })
    monkeypatch.setattr(admin, 'running_scripts', lambda: [
        dict(pid=32759, script='scripts/extraction_benchmark.py', cohort='pilot', provider='local')
    ])
    response = admin.app.test_client().get('/?cohort=pilot&live=1')
    assert response.status_code == 200
    assert '<progress max="30" value="9"' in response.text
    assert '32759' in response.text
    assert 'admin-refresh.js' in response.text
    assert response.headers['Cache-Control'] == 'no-store'
    assert admin.app.test_client().post('/').status_code == 405


def test_process_scan_omits_raw_arguments(tmp_path):
    root = tmp_path / 'project'
    root.mkdir()
    proc = tmp_path / 'proc'
    process = proc / '123'
    process.mkdir(parents=True)
    (process / 'cwd').symlink_to(root)
    (process / 'cmdline').write_bytes(
        b'.venv/bin/python\0-u\0scripts/extraction_benchmark.py\0run\0'
        b'--cohort\0pilot\0--provider\0local\0--secret\0hidden\0'
    )
    assert admin.running_scripts(proc, root) == [
        dict(pid=123, script='scripts/extraction_benchmark.py', cohort='pilot', provider='local')
    ]


def test_navigation_targets_render_when_database_is_unavailable(monkeypatch):
    monkeypatch.delenv('DATABASE_DSN', raising=False)
    monkeypatch.delenv('LEGAL_DSN', raising=False)
    client = admin.app.test_client()
    response = client.get('/')
    assert 'admin-refresh.js' in response.text
    for target in ('workers', 'failures', 'history'):
        assert f'href="#{target}"' in response.text
        assert f'id="{target}"' in response.text
    assert 'Obligations in catalogue' in response.text
    assert 'Set DATABASE_DSN or LEGAL_DSN' in response.text
    assert 'admin-refresh.js' not in client.get('/?live=0').text


def test_stop_requires_console_token_and_signals_worker(monkeypatch, tmp_path):
    stop = tmp_path / 'logs' / 'queue.stop'
    monkeypatch.setattr(admin, 'STOP_FILE', stop)
    client = admin.app.test_client()
    assert client.post('/queue/stop').status_code == 403
    assert not stop.exists()
    response = client.post('/queue/stop', data={'token': admin.STOP_TOKEN, 'cohort': 'bulk-test'})
    assert response.status_code == 303
    assert stop.is_file()
    assert response.location.endswith('#workers')
    assert 'Stop requested' in client.get('/').text
