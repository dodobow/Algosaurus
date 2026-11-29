import { api } from '../shared/api.js';
import { readSettings, contextKey, accountSelection } from '../shared/storage.js';
import { $, LatestRequest, showError } from '../shared/ui.js';
import { renderProfileCard, problemLink } from '../shared/presentation.js';

const searchRequest = new LatestRequest();
const recommendationRequest = new LatestRequest();
let profile = null;
let pendingSelection = null;
let lastProblem = null;

async function search(refresh = true) {
    const handle = $('solvedId').value.trim();
    if (!handle) { alert('ID를 입력해주세요.'); $('solvedId').focus(); return; }
    const request = searchRequest.start();
    recommendationRequest.cancel();
    if (refresh) { $('loginBtn').textContent = '조회 중...'; $('loginBtn').disabled = true; }
    try {
        const data = await api.profile(handle, { ...request, refresh });
        if (!request.current()) return;
        pendingSelection = data.handle;
        const previous = await chrome.storage.local.get(null);
        if (!request.current()) return;
        await chrome.storage.local.set({ ...accountSelection(data, previous),
            solvedTier: data.tier, solvedRating: data.rating, solvedCount: data.solvedCount,
            solvedRatingByProblemsSum: data.ratingByProblemsSum, savedProfile: data });
        pendingSelection = null;
        if (!request.current()) return;
        profile = data;
        await renderProfile();
        $('recommend-section').style.display = 'block';
        if (data.refreshQuota) $('loginBtn').title = `오늘 남은 갱신 ${data.refreshQuota.remaining}/${data.refreshQuota.limit}회 · 마지막 갱신 ${new Date(data.snapshotAt * 1000).toLocaleString('ko-KR', { timeZone: 'Asia/Seoul' })} (한국시간)`;
    } catch (error) {
        pendingSelection = null;
        if (request.current() && error.name !== 'AbortError') {
            if (!refresh && profile) return;
            showError($('result'), error);
            $('recommend-section').style.display = 'none';
        }
    } finally {
        if (request.current()) { $('loginBtn').textContent = '조회'; $('loginBtn').disabled = false; }
    }
}

async function renderProfile() {
    const data = profile;
    if (!data) return;
    const [settings, raw] = await Promise.all([readSettings(data.handle), chrome.storage.local.get(null)]);
    if (profile !== data) return;
    renderProfileCard($('result'), data, settings, Boolean(raw[`goal_${data.handle}`]));
}

async function recommend(weak) {
    if (!profile) return;
    const request = recommendationRequest.start();
    const data = profile;
    const settings = await readSettings(data.handle);
    if (!request.current()) return;
    $('problem-view').textContent = '문제 찾는 중...';
    try {
        const result = await api.recommend({ ...settings, ...(data.snapshotAt !== undefined ? { snapshotAt: data.snapshotAt } : {}), ...(data.snapshotRevision ? { snapshotRevision: data.snapshotRevision } : {}) }, weak, request);
        const latest = await readSettings();
        if (!request.current() || profile !== data || contextKey(settings) !== contextKey(latest)) return;
        if (!result.problem) {
            $('problem-view').textContent = result.reason === 'NO_WEAK_TAGS' ?
                '약점이 없거나 아직 대시보드에서 태그 분석이 이루어지지 않았어요!' : '추천할 문제가 다 떨어졌어요 😭';
            return;
        }
        if (result.profileId !== data.id || result.handle !== data.handle) throw new Error('계정 정보가 변경되었습니다. 다시 조회해주세요.');
        $('problem-view').replaceChildren(problemLink(result.problem));
        lastProblem = result.problem;
    } catch (error) {
        if (request.current() && error.name !== 'AbortError') showError($('problem-view'), error);
    }
}

document.addEventListener('DOMContentLoaded', async () => {
    $('loginBtn').addEventListener('click', () => search(true));
    $('solvedId').addEventListener('keydown', event => { if (event.key === 'Enter') return search(true); });
    $('settingBtn').addEventListener('click', () => {
        if (chrome.runtime.openOptionsPage) chrome.runtime.openOptionsPage();
        else window.open(chrome.runtime.getURL('options/options.html'));
    });
    $('recommendBtn').addEventListener('click', () => recommend(false));
    $('weakRecommendBtn').addEventListener('click', () => recommend(true));
    chrome.storage.onChanged.addListener(async (changes, area) => {
        if (area !== 'local') return;
        if (changes.solvedId && changes.solvedId.newValue !== pendingSelection) {
            searchRequest.cancel(); recommendationRequest.cancel(); profile = null;
            $('solvedId').value = changes.solvedId.newValue || '';
            if ($('solvedId').value) await search(false);
        } else if (profile && Object.keys(changes).some(key => ['goal_', 'diff_', 'mode_'].some(prefix => key === prefix + profile.handle))) {
            recommendationRequest.cancel();
            if (lastProblem) $('problem-view').replaceChildren(problemLink(lastProblem));
            else $('problem-view').textContent = '';
            await renderProfile();
        }
    });
    const raw = await chrome.storage.local.get(null);
    if (raw.solvedId) {
        $('solvedId').value = raw.solvedId;
        if (raw.savedProfile?.handle === raw.solvedId) {
            profile = raw.savedProfile; await renderProfile(); $('recommend-section').style.display = 'block';
        }
        await search(false);
    } else {
        $('result').replaceChildren(document.createElement('span'));
        $('result').children[0].textContent = '아이디를 입력하고';
        $('result').append(document.createElement('br'), document.createElement('span'));
        $('result').children[2].textContent = '티어를 확인해보세요!';
    }
    $('solvedId').focus();
});
