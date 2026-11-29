import json
import math
import sqlite3
import threading
import uuid
import weakref
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .api import ApiError


KST = timezone(timedelta(hours=9))


def quota_day(now):
    return datetime.fromtimestamp(now, KST).date().isoformat()


class SnapshotStore:
    def __init__(self, path=':memory:'):
        if str(path) != ':memory:':
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(str(path), timeout=10, check_same_thread=False)
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS snapshots (
                profile_id INTEGER PRIMARY KEY, handle TEXT UNIQUE COLLATE NOCASE,
                payload TEXT NOT NULL, updated_at REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS refresh_usage (
                profile_id INTEGER, day TEXT, used INTEGER NOT NULL,
                PRIMARY KEY(profile_id, day));
            CREATE TABLE IF NOT EXISTS refresh_reservations (
                profile_id INTEGER PRIMARY KEY, token TEXT, day TEXT, started_at REAL);
        ''')
        self._finalizer = weakref.finalize(self, self.db.close)

    def close(self):
        with self.lock:
            self._finalizer()

    def read(self, handle):
        with self.lock:
            row = self.db.execute('SELECT payload FROM snapshots WHERE handle = ?', (handle,)).fetchone()
        return json.loads(row[0]) if row else None

    def quota(self, profile_id, now, limit):
        day = quota_day(now)
        with self.lock:
            row = self.db.execute('SELECT used FROM refresh_usage WHERE profile_id = ? AND day = ?', (profile_id, day)).fetchone()
        used = row[0] if row else 0
        return {'date': day, 'limit': limit, 'used': used, 'remaining': max(0, limit - used), 'timezone': 'Asia/Seoul'}

    def check_limit(self, profile_id, now, limit):
        if self.quota(profile_id, now, limit)['remaining'] == 0:
            today = datetime.fromtimestamp(now, KST)
            midnight = datetime.combine(today.date() + timedelta(days=1), datetime.min.time(), KST)
            raise ApiError(429, 'DAILY_REFRESH_LIMIT', f'오늘의 프로필 갱신 {limit}회를 모두 사용했습니다. 한국시간 내일 0시부터 다시 갱신할 수 있습니다.',
                           max(1, math.ceil(midnight.timestamp() - now)))

    def reserve(self, profile_id, now, limit):
        token = uuid.uuid4().hex
        with self.lock, self.db:
            self.db.execute('BEGIN IMMEDIATE')
            self.db.execute('DELETE FROM refresh_reservations WHERE started_at < ?', (now - 900,))
            self.check_limit(profile_id, now, limit)
            if self.db.execute('SELECT 1 FROM refresh_reservations WHERE profile_id = ?', (profile_id,)).fetchone():
                raise ApiError(409, 'REFRESH_BUSY', '같은 프로필을 갱신 중입니다. 잠시 후 다시 확인해주세요.')
            self.db.execute('INSERT INTO refresh_reservations VALUES (?, ?, ?, ?)', (profile_id, token, quota_day(now), now))
        return token

    def release(self, token):
        with self.lock, self.db:
            self.db.execute('DELETE FROM refresh_reservations WHERE token = ?', (token,))

    def save(self, data, token):
        payload = json.dumps(data, ensure_ascii=False, allow_nan=False)
        profile = data['profile']
        with self.lock, self.db:
            self.db.execute('BEGIN IMMEDIATE')
            reservation = self.db.execute('SELECT profile_id, day FROM refresh_reservations WHERE token = ?', (token,)).fetchone()
            if not reservation or reservation[0] != profile['id']:
                raise ApiError(409, 'REFRESH_EXPIRED', '프로필 갱신 대기 시간이 지났습니다. 다시 조회해주세요.')
            self.db.execute('UPDATE snapshots SET handle = NULL WHERE handle = ? AND profile_id <> ?', (profile['handle'], profile['id']))
            self.db.execute('INSERT INTO snapshots VALUES (?, ?, ?, ?) ON CONFLICT(profile_id) DO UPDATE SET handle=excluded.handle, payload=excluded.payload, updated_at=excluded.updated_at',
                            (profile['id'], profile['handle'], payload, data['updatedAt']))
            self.db.execute('INSERT INTO refresh_usage VALUES (?, ?, 1) ON CONFLICT(profile_id, day) DO UPDATE SET used=used+1', reservation)
            self.db.execute('DELETE FROM refresh_reservations WHERE token = ?', (token,))
