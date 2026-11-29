import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from server.analysis import canonical_groups, tag_queries, unique_rated, inner_score
from server.api import ApiError, SolvedApi
from server.service import Service, checked_page
from tests.fixtures import FixtureApi, problem


class AnalysisTests(unittest.TestCase):
    def test_aliases_resolve_to_v4_keys(self):
        api = FixtureApi()
        tags = api.get('/tags')['tags']
        self.assertNotIn('implementation', next(tag for tag in tags if tag['key'] == 'impl')['aliases'])
        groups = canonical_groups(tags, 'default', 'contest')
        self.assertEqual(groups[1]['keys'], ['impl'])
        self.assertEqual(groups[2]['keys'], ['graph'])

    def test_canonical_key_wins_over_another_tags_alias(self):
        tags = FixtureApi().get('/tags')['tags']
        groups = canonical_groups(tags, 'custom', 'contest')
        self.assertIn('combinatorics', groups[2]['keys'])
        self.assertNotIn('stat', groups[2]['keys'])

    def test_query_chunks_respect_100_chars_and_8_terms(self):
        keys = ['long_tag_name_' + str(i) for i in range(12)]
        for query in tag_queries('abc', keys):
            self.assertLessEqual(len(query), 100)
            self.assertLessEqual(query.count('#') + 2, 8)
        with self.assertRaises(ApiError):
            tag_queries('x' * 64, ['x' * 64])

    def test_duplicate_sets_and_subtasks_take_highest_rating(self):
        rows = [problem(1, 'a', 5), problem(1, 'b', 10), problem(1, 'b', 10), problem(2, '', 7)]
        rows.append({**problem(3, '', 30), 'givesNoRating': True})
        self.assertEqual([p['level'] for p in unique_rated(rows)], [10, 7])

    def test_inner_insufficient_or_finite(self):
        self.assertIsNone(inner_score([])['score'])
        self.assertIsNone(inner_score([problem(i, '', 0) for i in range(200)])['score'])
        self.assertEqual(inner_score([problem(i, '', 10) for i in range(200)])['score'], 100)
        rows = [problem(i, '', 20 if i < 100 else 10) for i in range(200)]
        self.assertEqual(inner_score(rows)['score'], 50)


    def test_all_views_use_the_persisted_snapshot_without_external_calls(self):
        from tests.fixtures import make_service
        api = FixtureApi()
        service = make_service(api)
        for goal in ['', 'beginner', 'job', 'contest']:
            for mode in ['default', 'custom']:
                result = service.analyze({'handle': 'solved_name', 'goal': goal, 'mode': mode})
                self.assertEqual(len(result['groups']), 10 if goal and mode == 'custom' else 8)
                self.assertEqual(result['inner']['status'], 'ok')
        self.assertFalse(api.calls)

    def test_no_snapshot_is_not_an_implicit_refresh(self):
        api = FixtureApi()
        with self.assertRaises(ApiError) as ctx:
            Service(api).analyze({'handle': 'solved_name'})
        self.assertEqual(ctx.exception.code, 'SNAPSHOT_REQUIRED')
        self.assertFalse(api.calls)

    def test_zero_tags_keep_original_balanced_cards_and_insufficient_inner(self):
        from tests.fixtures import make_service
        api = FixtureApi(); api.solved = []
        service = make_service(api)
        result = service.analyze({'handle': 'solved_name'})
        self.assertTrue(all(g['rating'] == 0 and g['category'] == 'normal' for g in result['groups']))
        self.assertEqual(service.weak_keys(api.user, '', 0, 'default'), [])
        self.assertIsNone(result['inner']['score'])

    def test_missing_rows_are_rejected(self):
        with self.assertRaises(ApiError):
            checked_page({'problems': [], 'total': 1, 'page': 1, 'pageSize': 50})
