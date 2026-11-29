import re
import random
import threading
import time
from concurrent.futures import Future, TimeoutError as FutureTimeout
from urllib.parse import quote

from .api import ApiError
from .snapshots import SnapshotStore
from .analysis import (
    canonical_groups, tag_queries, unique_rated, classify_groups, inner_score,
    legacy_tag_rating, RATING_MODEL,
)


def settings_values(params):
    handle = handle_value(params.get("handle"))
    goal = params.get("goal", "")
    mode = params.get("mode", "default")
    if goal not in {"", "beginner", "job", "contest"} or mode not in {"default", "custom"}:
        raise ApiError(400, "INVALID_SETTINGS", "목표와 분석 모드를 확인해 줘.")
    if str(params.get("difficulty", "0")) not in {"-2", "-1", "0", "1", "2"}:
        raise ApiError(400, "INVALID_SETTINGS", "난이도 조정은 -2~2 정수여야 해.")
    return handle, goal, int(params.get("difficulty", 0)), mode if goal else 'default'


def recommend_range(tier, goal, difficulty):
    if not isinstance(tier, int) or isinstance(tier, bool) or not 0 <= tier <= 31:
        raise ApiError(422, "TIER_UNAVAILABLE", "티어가 비공개여서 추천 난이도를 계산할 수 없어.")
    lo = max(1, tier // 2 + difficulty)
    hi = lo + tier // 5 + 2
    if goal == "beginner":
        lo, hi = 1, min(hi, 10)
    elif goal == "job":
        lo, hi = min(lo, 8), min(hi, 15)
    return lo, hi


def checked_page(data):
    if (not isinstance(data.get("problems"), list) or not isinstance(data.get("total"), int)
            or data["total"] < 0 or data.get("pageSize") != 50
            or len(data['problems']) > 50 or not all(isinstance(p, dict) for p in data['problems'])):
        raise ApiError(502, "INVALID_PROBLEMS", "문제 목록 응답 형식이 올바르지 않아.")
    if data.get("diagnostics"):
        raise ApiError(422, "SEARCH_DIAGNOSTIC", "검색 조건을 적용하지 못했어. 계정·태그와 API 검색 사양을 확인해 줘.")
    page = data.get('page')
    if not isinstance(page, int) or page < 1 or len(data['problems']) != min(50, max(0, data['total'] - (page - 1) * 50)):
        raise ApiError(502, 'INCOMPLETE_PAGE', '분석·추천에 필요한 문제 페이지가 누락됐어.')
    return data


def problem_title(problem):
    titles = problem.get("titles", [])
    return next((t["title"] for t in titles if t.get("language") == "ko"),
                next((t["title"] for t in titles if t.get("title")), "제목 없음"))


def handle_value(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_]{1,64}", value):
        raise ApiError(400, "INVALID_HANDLE", "solved.ac 핸들은 영문·숫자·밑줄 1~64자로 입력해 줘.")
    if value.lower() == "me":
        raise ApiError(400, "RESERVED_HANDLE", "검색에서 me는 로그인 계정을 뜻해서 이 핸들은 지원하지 않아.")
    return value


class Service:
    def __init__(self, api, store=None, daily_limit=20, clock=time.time):
        self.api = api
        self.lock = threading.Lock()
        self.store = store if store is not None else SnapshotStore()
        self.daily_limit = daily_limit
        self.clock = clock
        self.refresh_pending = {}

    def profile(self, handle):
        handle = handle_value(handle)
        snapshot = self.snapshot(handle)
        return self.profile_response(snapshot)

    def snapshot(self, handle):
        data = self.store.read(handle_value(handle))
        if not data:
            raise ApiError(409, 'SNAPSHOT_REQUIRED', '저장된 프로필이 없습니다. 조회 버튼을 눌러 먼저 갱신해주세요.')
        return data

    def profile_response(self, snapshot):
        return {**snapshot['profile'], 'snapshotAt': snapshot['updatedAt'],
                'snapshotRevision': snapshot.get('revision'),
                'refreshQuota': self.store.quota(snapshot['profile']['id'], self.clock(), self.daily_limit)}

    def refresh(self, handle):
        handle = handle_value(handle)
        key = handle.lower()
        with self.lock:
            if key in self.refresh_pending:
                pending, owner = self.refresh_pending[key], False
            else:
                pending, owner = Future(), True
                self.refresh_pending[key] = pending
        if not owner:
            try:
                return pending.result(timeout=600)
            except FutureTimeout:
                raise ApiError(503, 'REFRESH_BUSY', '같은 프로필을 갱신 중입니다. 잠시 후 다시 확인해주세요.') from None
        token = None
        try:
            previous = self.store.read(handle)
            if previous:
                self.store.check_limit(previous['profile']['id'], self.clock(), self.daily_limit)
            profile = self._profile(handle)
            token = self.store.reserve(profile['id'], self.clock(), self.daily_limit)
            catalog = self.api.get('/tags').get('tags')
            if not isinstance(catalog, list):
                raise ApiError(502, 'INVALID_TAGS', '태그 목록을 읽을 수 없어.')
            canonical_groups(catalog, 'default', '')
            for goal in ('beginner', 'job', 'contest'):
                canonical_groups(catalog, 'custom', goal)
            problems = self.collect_solved(profile['handle'])
            known_keys = {tag['key'] for tag in catalog}
            for problem in problems:
                if (not isinstance(problem.get('tags'), list)
                        or any(not isinstance(tag, dict) or tag.get('key') not in known_keys for tag in problem['tags'])
                        or not isinstance(problem.get('judgeIds'), list)
                        or not any(isinstance(judge, dict) and judge.get('ojId') == 'boj' for judge in problem['judgeIds'])):
                    raise ApiError(502, 'INVALID_PROBLEM', 'BOJ 문제의 태그·연결 정보를 읽을 수 없어.')
            data = {'version': 1, 'scope': 'boj', 'profile': profile, 'catalog': catalog,
                    'problems': problems, 'updatedAt': self.clock(), 'revision': token}
            self.store.save(data, token)
            result = self.profile_response(data)
            pending.set_result(result)
            return result
        except Exception as error:
            if token:
                self.store.release(token)
            pending.set_exception(error)
            raise
        finally:
            with self.lock:
                self.refresh_pending.pop(key, None)

    def collect_solved(self, handle):
        problems, total = [], None
        deadline = time.monotonic() + 480
        for page in range(1, 2001):
            if time.monotonic() >= deadline:
                raise ApiError(503, 'REFRESH_TIMEOUT', '프로필 갱신 시간이 초과되었습니다. 이전 데이터는 유지되며 갱신 횟수는 차감되지 않습니다.')
            data = checked_page(self.api.get('/problems', q=f'@{handle} in:boj', sort='level', direction='desc', page=page))
            if data['page'] != page or total is not None and total != data['total']:
                raise ApiError(409, 'DATA_CHANGED', '갱신 중 풀이 목록이 바뀌었습니다. 다시 조회해주세요.')
            total = data['total']
            unique_rated(data['problems'])
            problems.extend(data['problems'])
            if page * 50 >= total:
                return problems
        raise ApiError(422, 'SNAPSHOT_LIMIT', '조회 가능한 문제 수를 초과했습니다. 이전 데이터는 유지됩니다.')

    def _profile(self, handle):
        data = self.api.get("/users/" + quote(handle, safe=""))
        if (not isinstance(data.get("id"), int) or not isinstance(data.get("handle"), str)
                or not isinstance(data.get("ojAccounts"), list)
                or not isinstance(data.get("rating"), int) or not isinstance(data.get("solvedCount"), int)
                or data.get("tier") is not None and not isinstance(data.get("tier"), int)):
            raise ApiError(502, "INVALID_PROFILE", "프로필 응답에 필요한 정보가 없어.")
        return data

    def weak_keys(self, profile, goal, difficulty, mode, revision=None):
        data = self.analyze_tags({'handle': profile['handle'], 'goal': goal, 'difficulty': str(difficulty), 'mode': mode,
                                  **({'snapshotRevision': revision} if revision else {})})
        groups = sorted((g for g in data['groups'] if g['category'] == 'weak'), key=lambda g: -g['rating'])
        return [key for group in groups for key in group['keys']]

    def analyze_tags(self, params):
        handle, goal, difficulty, mode = settings_values(params)
        snapshot = self.analysis_snapshot(handle, params)
        profile = snapshot['profile']
        groups = canonical_groups(snapshot['catalog'], mode, goal)
        rows = [(problem, {tag['key'] for tag in problem['tags']}) for problem in snapshot['problems']]
        for group in groups:
            selected = [problem for problem, keys in rows if keys.intersection(group['keys'])]
            group.update(legacy_tag_rating(selected))
        result = {'version': 4, 'ratingModel': RATING_MODEL, 'profileId': profile['id'], 'handle': profile['handle'],
                  'settings': {'goal': goal, 'difficulty': difficulty, 'mode': mode},
                  'snapshotAt': snapshot['updatedAt'], 'snapshotRevision': snapshot.get('revision'),
                  'createdAt': int(snapshot['updatedAt'] * 1000),
                  'groups': classify_groups(groups)}
        return result

    def analyze_inner(self, params):
        handle, _, _, _ = settings_values(params)
        snapshot = self.analysis_snapshot(handle, params)
        profile = snapshot['profile']
        return {'version': 4, 'ratingModel': RATING_MODEL, 'profileId': profile['id'], 'handle': profile['handle'],
                'snapshotAt': snapshot['updatedAt'], 'inner': inner_score(snapshot['problems'])}

    def analyze(self, params):
        return {**self.analyze_tags(params), 'inner': self.analyze_inner(params)['inner']}

    def analysis_snapshot(self, handle, params):
        snapshot = self.snapshot(handle)
        if params.get('snapshotRevision') and params['snapshotRevision'] != snapshot.get('revision'):
            raise ApiError(409, 'SNAPSHOT_CHANGED', '다른 창에서 프로필이 갱신되었습니다. 화면을 다시 열어 저장된 데이터를 불러와주세요.')
        if 'snapshotAt' in params:
            try:
                matches = float(params['snapshotAt']) == snapshot['updatedAt']
            except (TypeError, ValueError):
                matches = False
            if not matches:
                raise ApiError(409, 'SNAPSHOT_CHANGED', '다른 창에서 프로필이 갱신되었습니다. 화면을 다시 열어 저장된 데이터를 불러와주세요.')
        return snapshot

    def recommend(self, params):
        handle, goal, difficulty, mode = settings_values(params)
        if params.get("weak", "false") not in {"true", "false"}:
            raise ApiError(400, "INVALID_SETTINGS", "추천 모드를 확인해 줘.")
        snapshot = self.analysis_snapshot(handle, params)
        profile = snapshot['profile']
        revision = snapshot.get('revision')
        canonical = handle_value(profile["handle"])
        lo, hi = recommend_range(profile.get("tier"), goal, difficulty)
        tags = self.weak_keys(profile, goal, difficulty, mode, revision) if params.get("weak") == "true" else [None]
        if not tags:
            return {"problem": None, "reason": "NO_WEAK_TAGS", "range": {"lo": lo, "hi": hi}}
        prefix = f"*{lo}..{hi} !@{canonical} %ko s#100.. solvablein:boj"
        if params.get('weak') == 'true':
            shuffled = tags[:]
            random.shuffle(shuffled)
            queries = [prefix + ' #' + shuffled[0]]
            chunks, current = [], []
            for tag in dict.fromkeys(shuffled):
                trial = current + [tag]
                if len(prefix + ' (' + ' | '.join('#' + key for key in trial) + ')') > 100 or len(trial) > 3:
                    if current:
                        chunks.append(prefix + ' (' + ' | '.join('#' + key for key in current) + ')')
                    current = [tag]
                else:
                    current = trial
            if current:
                chunks.append(prefix + ' (' + ' | '.join('#' + key for key in current) + ')')
            queries.extend(chunks)
        else:
            queries = [prefix]
        for query in queries:
            if len(query) > 100:
                raise ApiError(422, "QUERY_TOO_LONG", "핸들과 태그 조합이 API의 비로그인 검색 100자 제한을 넘어.")
            data = checked_page(self.api.get("/problems", q=query, sort="random", page=1))
            for problem in data["problems"][:1]:
                if not isinstance(problem.get('level'), int):
                    raise ApiError(502, "INVALID_PROBLEM", "문제 난이도가 올바르지 않아.")
                if not lo <= problem["level"] <= hi:
                    continue
                problem_id, sub = problem.get("problemId"), problem.get("subId")
                if not isinstance(problem_id, int) or not isinstance(sub, str):
                    raise ApiError(502, "INVALID_PROBLEM", "문제 식별자가 올바르지 않아.")
                detail = self.api.get(f"/problems/{problem_id}", sub=sub)
                if detail.get('problemId') != problem_id or detail.get('subId') != sub:
                    raise ApiError(502, 'INVALID_PROBLEM', '요청한 소문제와 상세 응답이 일치하지 않아.')
                for link in detail.get("ojLinks", []):
                    if link.get("ojId") == "boj" and re.fullmatch(r"https://(?:www\.)?acmicpc\.net/problem/[0-9]+", link.get("url", "")):
                        self.analysis_snapshot(handle, {'snapshotRevision': revision} if revision else params)
                        return {"problem": {"problemId": problem_id, "subId": sub,
                                "title": problem_title(detail), "level": problem["level"],
                                "bojProblemId": link.get("nativeProblemId", ""), "url": link["url"], "tag": None},
                                "profileId": profile["id"], "handle": canonical, "range": {"lo": lo, "hi": hi}}
        self.analysis_snapshot(handle, {'snapshotRevision': revision} if revision else params)
        return {"problem": None, "reason": "NO_WEAK_RESULTS" if params.get('weak') == 'true' else "NO_RESULTS",
                "range": {"lo": lo, "hi": hi}}
