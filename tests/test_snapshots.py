import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from server.api import ApiError
from server.service import Service
from server.snapshots import SnapshotStore, KST
from tests.fixtures import FixtureApi, problem


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.api = FixtureApi()
        self.now = [datetime(2026, 11, 29, 12, tzinfo=KST).timestamp()]
        self.store = SnapshotStore()
        self.service = Service(self.api, self.store, clock=lambda: self.now[0])
        self.addCleanup(self.store.close)

    def test_only_explicit_refresh_reads_upstream_and_saved_views_do_not_expire(self):
        with self.assertRaises(ApiError):
            self.service.profile('solved_name')
        self.assertFalse(self.api.calls)
        result = self.service.refresh('solved_name')
        self.assertEqual(result['refreshQuota']['used'], 1)
        self.api.calls.clear()
        self.now[0] += 86400 * 30
        self.assertEqual(self.service.profile('solved_name')['rating'], result['rating'])
        for goal in ['', 'beginner', 'job', 'contest']:
            for mode in ['default', 'custom']:
                self.service.analyze({'handle': 'solved_name', 'goal': goal, 'mode': mode})
        self.assertFalse(self.api.calls)
        self.assertEqual(self.service.profile('solved_name')['refreshQuota']['used'], 0)

    def test_twenty_successes_and_twenty_first_is_blocked_without_upstream(self):
        for _ in range(20):
            self.service.refresh('solved_name')
        calls = len(self.api.calls)
        with self.assertRaises(ApiError) as ctx:
            self.service.refresh('solved_name')
        self.assertEqual(ctx.exception.code, 'DAILY_REFRESH_LIMIT')
        self.assertEqual(len(self.api.calls), calls)
        self.assertEqual(self.service.profile('solved_name')['refreshQuota']['remaining'], 0)

    def test_failed_refresh_keeps_previous_data_and_does_not_charge(self):
        original = self.service.refresh('solved_name')
        self.api.user['rating'] += 100
        self.api.diagnostics = [{'code': 'invalid-value'}]
        with self.assertRaises(ApiError):
            self.service.refresh('solved_name')
        saved = self.service.profile('solved_name')
        self.assertEqual(saved['rating'], original['rating'])
        self.assertEqual(saved['snapshotAt'], original['snapshotAt'])
        self.assertEqual(saved['refreshQuota']['used'], 1)
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM refresh_reservations').fetchone()[0], 0)

    def test_kst_midnight_resets_quota_and_a_refresh_crossing_midnight_counts_on_start_day(self):
        self.now[0] = datetime(2026, 11, 29, 23, 59, 59, tzinfo=KST).timestamp()
        original = self.service.collect_solved
        def collect(handle):
            rows = original(handle)
            self.now[0] += 2
            return rows
        with patch.object(self.service, 'collect_solved', collect):
            result = self.service.refresh('solved_name')
        self.assertEqual(result['refreshQuota']['date'], '2026-11-30')
        self.assertEqual(result['refreshQuota']['used'], 0)
        self.assertEqual(self.store.quota(17, self.now[0] - 2, 20)['used'], 1)

    def test_restart_preserves_data_and_daily_count(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'snapshots.sqlite3'
            first = SnapshotStore(path)
            result = Service(self.api, first, clock=lambda: self.now[0]).refresh('solved_name')
            first.close()
            second = SnapshotStore(path)
            try:
                self.api.calls.clear()
                restored = Service(self.api, second, clock=lambda: self.now[0]).profile('solved_name')
                self.assertEqual(restored, result)
                self.assertFalse(self.api.calls)
            finally:
                second.close()

    def test_same_profile_concurrent_refresh_is_one_success(self):
        entered, release, waiting = threading.Event(), threading.Event(), threading.Event()
        original = self.service.collect_solved
        def collect(handle):
            entered.set()
            self.assertTrue(release.wait(3))
            return original(handle)
        with patch.object(self.service, 'collect_solved', collect), ThreadPoolExecutor(2) as pool:
            first = pool.submit(self.service.refresh, 'solved_name')
            self.assertTrue(entered.wait(3))
            pending = self.service.refresh_pending['solved_name']
            result = pending.result
            def wait(*args, **kwargs):
                waiting.set()
                return result(*args, **kwargs)
            with patch.object(pending, 'result', wait):
                second = pool.submit(self.service.refresh, 'solved_name')
                self.assertTrue(waiting.wait(3))
                release.set()
                self.assertEqual(first.result(), second.result())
        self.assertEqual(self.service.profile('solved_name')['refreshQuota']['used'], 1)

    def test_separate_server_instances_cannot_reserve_the_same_profile(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'snapshots.sqlite3'
            first, second = SnapshotStore(path), SnapshotStore(path)
            try:
                token = first.reserve(17, self.now[0], 20)
                with self.assertRaises(ApiError) as ctx:
                    second.reserve(17, self.now[0], 20)
                self.assertEqual(ctx.exception.code, 'REFRESH_BUSY')
                first.release(token)
                second.release(second.reserve(17, self.now[0], 20))
            finally:
                first.close(); second.close()

    def test_snapshot_version_and_profiles_do_not_mix(self):
        first = self.service.refresh('solved_name')
        self.now[0] += 1
        second = self.service.refresh('solved_name')
        with self.assertRaises(ApiError) as ctx:
            self.service.analyze_tags({'handle': 'solved_name', 'snapshotAt': str(first['snapshotAt'])})
        self.assertEqual(ctx.exception.code, 'SNAPSHOT_CHANGED')
        self.assertEqual(self.service.analyze_tags({'handle': 'solved_name', 'snapshotAt': str(second['snapshotAt'])})['profileId'], 17)
        self.api.user['id'] = 99
        other = self.service.refresh('other')
        self.assertEqual(other['refreshQuota']['used'], 1)
        self.assertEqual(self.service.profile('solved_name')['id'], 17)

    def test_boj_only_snapshot_and_profile_global_rating_are_separate(self):
        self.api.solved.append({**problem(99999, '', 30), 'judgeIds': [{'ojId': 'jungol', 'problemId': '99999', 'subId': '', 'solverCount': 1}]})
        self.service.refresh('solved_name')
        snapshot = self.store.read('solved_name')
        self.assertFalse(any(p['problemId'] == 99999 for p in snapshot['problems']))
        self.assertEqual(snapshot['profile']['rating'], self.api.user['rating'])
        self.assertTrue(all('in:boj' in params['q'] for path, params in self.api.calls if path == '/problems'))

    def test_recommendation_does_not_refresh_profile_or_use_daily_count(self):
        self.service.refresh('solved_name')
        self.api.calls.clear()
        result = self.service.recommend({'handle': 'solved_name', 'goal': 'job'})
        self.assertIsNotNone(result['problem'])
        self.assertFalse(any(path.startswith('/users/') or path == '/tags' or params.get('q', '').startswith('@') for path, params in self.api.calls))
        self.assertEqual(self.service.profile('solved_name')['refreshQuota']['used'], 1)

    def test_same_timestamp_refresh_still_invalidates_old_results(self):
        first = self.service.refresh('solved_name')
        second = self.service.refresh('solved_name')
        self.assertEqual(first['snapshotAt'], second['snapshotAt'])
        self.assertNotEqual(first['snapshotRevision'], second['snapshotRevision'])
        with self.assertRaises(ApiError) as ctx:
            self.service.recommend({'handle': 'solved_name', 'snapshotRevision': first['snapshotRevision']})
        self.assertEqual(ctx.exception.code, 'SNAPSHOT_CHANGED')

    def test_invalid_boj_or_tag_metadata_does_not_replace_saved_data(self):
        first = self.service.refresh('solved_name')
        for bad in [{'tags': None}, {'tags': [{'key': 'nonexistent'}]}]:
            original = self.api.solved[0].copy()
            self.api.solved[0].update(bad)
            with self.assertRaises(ApiError) as ctx:
                self.service.refresh('solved_name')
            self.assertEqual(ctx.exception.code, 'INVALID_PROBLEM')
            self.assertEqual(self.service.profile('solved_name'), first)
            self.api.solved[0] = original
        with patch.object(self.service, 'collect_solved', return_value=[{**problem(), 'judgeIds': [{'ojId': 'jungol'}]}]):
            with self.assertRaises(ApiError):
                self.service.refresh('solved_name')
        self.assertEqual(self.service.profile('solved_name'), first)

    def test_parent_metadata_does_not_implicitly_match_search_tags(self):
        self.api.solved = [problem(1, '', 10, ['bfs'])]
        self.service.refresh('solved_name')
        groups = self.service.analyze_tags({'handle': 'solved_name'})['groups']
        self.assertEqual(next(g for g in groups if g['keys'] == ['graph'])['rating'], 0)
        custom = self.service.analyze_tags({'handle': 'solved_name', 'mode': 'custom', 'goal': 'job'})['groups']
        self.assertEqual(next(g for g in custom if 'bfs' in g['keys'])['rating'], 22)

    def test_refresh_during_recommendation_cannot_return_the_old_revision(self):
        first = self.service.refresh('solved_name')
        original = self.api.get
        def get(path, **params):
            if path.startswith('/problems/'):
                self.service.refresh('solved_name')
            return original(path, **params)
        with patch.object(self.api, 'get', side_effect=get), self.assertRaises(ApiError) as ctx:
            self.service.recommend({'handle': 'solved_name', 'snapshotRevision': first['snapshotRevision']})
        self.assertEqual(ctx.exception.code, 'SNAPSHOT_CHANGED')
