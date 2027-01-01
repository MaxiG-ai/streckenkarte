import json
import tempfile
import unittest
from http.client import HTTPConnection
from http.server import HTTPServer
from pathlib import Path
from unittest.mock import patch

import server


class ServerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        paths = patch.multiple(server, BASE_DIR=self.root, DB_PATH=self.root / 'trips.db')
        paths.start()
        self.addCleanup(paths.stop)
        server.init_db()
        self.http = HTTPServer(('127.0.0.1', 0), server.Handler)
        self.addCleanup(self.http.server_close)

    def request(self, method, path, data=None):
        client = HTTPConnection(*self.http.server_address, timeout=5)
        try:
            client.request(method, path, json.dumps(data) if data is not None else None)
            self.http.handle_request()
            response = client.getresponse()
            return response.status, response.headers, response.read()
        finally:
            client.close()

    def test_optional_dates_and_leap_day(self):
        for fields in ({}, {'d': None}, {'d': ''}, {'d': '2024-02-29'}):
            with self.subTest(fields=fields):
                status, _, body = self.request('POST', '/api/trips', {'t': 'Test', **fields})
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(body)['d'], fields.get('d') or '')

    def test_invalid_or_noncanonical_dates_are_not_saved(self):
        for date in ('2023-02-29', '2024-2-01', '20240201', '2024-W01-1', 'text', 0, False):
            with self.subTest(date=date):
                status, _, _ = self.request('POST', '/api/trips', {'t': 'Test', 'd': date})
                self.assertEqual(status, 400)
        self.assertEqual(json.loads(self.request('GET', '/api/trips')[2]), [])

    def test_legacy_dates_remain_readable(self):
        with server.connect() as db:
            db.execute("INSERT INTO trips (id,t,d,c) VALUES ('old','Test','<old>',1)")
        status, _, body = self.request('GET', '/api/trips')
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)[0]['d'], '<old>')

    def test_public_assets(self):
        for name, mime, cache in (
            ('index.html', 'text/html', 'no-cache'),
            ('app.js', 'text/javascript', 'no-cache'),
            ('data/nodes.json', 'application/json', 'public, max-age=86400'),
            ('fonts/barlow-semi-condensed-latin-400-normal.woff2', 'font/woff2', 'public, max-age=86400'),
        ):
            file = self.root / name
            file.parent.mkdir(exist_ok=True)
            file.write_bytes(b'asset')
            for method in ('GET', 'HEAD'):
                with self.subTest(name=name, method=method):
                    status, headers, body = self.request(method, '/' + name)
                    self.assertEqual(status, 200)
                    self.assertEqual(headers.get_content_type(), mime)
                    self.assertEqual(headers['Cache-Control'], cache)
                    self.assertEqual(headers['Content-Length'], '5')
                    self.assertEqual(body, b'asset' if method == 'GET' else b'')
        self.assertEqual(self.request('GET', '/')[2], b'asset')

    def test_private_files_and_symlinks_are_not_served(self):
        (self.root / 'data').mkdir()
        for name in ('example.db-wal', 'example.db-shm', 'data/private.json', 'notes.txt'):
            (self.root / name).write_bytes(b'private')
        (self.root / 'data/nodes.json').symlink_to(self.root / 'notes.txt')
        for name in ('trips.db', 'example.db-wal', 'example.db-shm', 'data/private.json',
                     'notes.txt', 'data/nodes.json', 'data/%2e%2e/notes.txt'):
            for method in ('GET', 'HEAD'):
                with self.subTest(name=name, method=method):
                    self.assertEqual(self.request(method, '/' + name)[0], 404)
