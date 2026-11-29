import json
import math
import subprocess
import time
import unittest
from unittest.mock import patch

from server.analysis import legacy_tag_rating, classify_groups, RATING_MODEL
from server.api import ApiError
from server.service import Service
from tests.fixtures import FixtureApi, problem, make_service


class LegacyRatingTests(unittest.TestCase):
    def test_matches_original_javascript_formula_for_bonus_counts_and_tier_boundaries(self):
        # Exact expression from f47f19e / 8baa49b options/options.js.
        counts = list(range(1001)) + [10000]
        script = '''
const counts = JSON.parse(process.argv[1]);
console.log(JSON.stringify(counts.map(n => 2 * Math.min(n, 50) * 15 + Math.round(200 * (1 - Math.pow(0.99, n))))));
'''
        original = json.loads(subprocess.check_output(['node', '-e', script, json.dumps(counts)], text=True))
        rows = [problem(i, '', 15) for i in range(max(counts))]
        for count, expected in zip(counts, original):
            self.assertEqual(legacy_tag_rating(rows[:count])['rating'], expected, count)

    def test_bonus_counts_all_solved_sets_not_just_the_top_fifty(self):
        rows = [problem(i, '', 10) for i in range(100)]
        first, full = legacy_tag_rating(rows[:50]), legacy_tag_rating(rows)
        self.assertEqual(first['rating'], 1079)
        self.assertEqual(full['rating'], 1127)
        self.assertEqual(full['count'], 50)
        self.assertEqual(full['ratingCount'], 100)

    def test_split_queries_and_subproblems_do_not_double_count_sets_or_bonus(self):
        api = FixtureApi()
        api.solved = [problem(i, 'a', 10, ['dp', 'greedy']) for i in range(120)]
        api.solved += [problem(i, 'b', 5, ['dp', 'greedy']) for i in range(120)]
        group = {'name': '복합', 'keys': ['dp', 'impl', 'graph', 'tree', 'bfs', 'dfs', 'greedy']}
        with patch('server.service.canonical_groups', return_value=[group]):
            result = make_service(api).analyze({'handle': 'solved_name', 'mode': 'custom'})['groups'][0]
        self.assertEqual(result['ratingCount'], 120)
        self.assertEqual(result['count'], 50)
        self.assertEqual(result['rating'], 1000 + math.floor(200 * (1 - .99 ** 120) + .5))
        self.assertFalse(result['ratingCountCapped'])

    def test_bonus_saturation_stops_counting_without_changing_the_formula(self):
        api = FixtureApi()
        api.solved = [problem(i, '', 10) for i in range(1000)]
        with patch('server.service.canonical_groups', return_value=[{'name': 'DP', 'keys': ['dp']}]):
            result = make_service(api).analyze({'handle': 'solved_name', 'mode': 'custom'})['groups'][0]
        self.assertEqual(result['rating'], 1200)
        self.assertEqual(result['ratingCount'], 597)
        self.assertTrue(result['ratingCountCapped'])
        self.assertFalse(api.calls)
        self.assertEqual(legacy_tag_rating(api.solved[:596])['rating'], 1199)

    def test_basic_rating_uses_original_formula_and_classification_uses_displayed_rating(self):
        service = make_service()
        result = service.analyze({'handle': 'solved_name'})
        dp = next(group for group in result['groups'] if group['keys'] == ['dp'])
        self.assertEqual(dp['rating'], 1087)
        groups = classify_groups([{'rating': 1200, 'score': 500}, {'rating': 800, 'score': 800}])
        self.assertEqual([group['category'] for group in groups], ['strong', 'weak'])
        self.assertEqual(result['ratingModel'], RATING_MODEL)

    def test_empty_data_is_zero_and_deadline_is_an_error(self):
        self.assertEqual(legacy_tag_rating([])['rating'], 0)
        api = FixtureApi()
        with patch('server.service.time.monotonic', side_effect=[0, 1000]), self.assertRaises(ApiError) as ctx:
            Service(api).collect_solved('solved_name')
        self.assertEqual(ctx.exception.code, 'REFRESH_TIMEOUT')
        self.assertFalse(api.calls)

    def test_inner_rounding_matches_original_javascript_at_a_half_boundary(self):
        from server.analysis import inner_score
        rows = []
        for total in [936, 600, 495, 241]:
            base, extra = divmod(total, 50)
            levels = [base + 1] * extra + [base] * (50 - extra)
            start = len(rows)
            rows.extend(problem(start + i, '', level) for i, level in enumerate(levels))
        self.assertEqual(inner_score(rows)['score'], 54.63)

    def test_custom_mode_without_a_goal_uses_the_original_eight_tags(self):
        result = make_service().analyze_tags({'handle': 'solved_name', 'mode': 'custom'})
        self.assertEqual(len(result['groups']), 8)

    def test_weak_recommendation_prioritizes_rating_instead_of_raw_difficulty_sum(self):
        api = FixtureApi()
        service = Service(api)
        with patch.object(service, 'analyze_tags', return_value={'groups': [
            {'keys': ['dp'], 'category': 'weak', 'score': 400, 'rating': 1000},
            {'keys': ['impl'], 'category': 'weak', 'score': 450, 'rating': 950},
        ]}):
            self.assertEqual(service.weak_keys(api.user, 'contest', 0, 'custom'), ['dp', 'impl'])
