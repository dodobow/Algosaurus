export class ApiError extends Error {
    constructor(message, code, retryAfter) {
        super(message);
        this.code = code;
        this.retryAfter = retryAfter;
    }
}

export const API_BASE = 'http://127.0.0.1:8765';

export async function request(path, params = {}, { signal, timeout = 90000, method = 'GET', body } = {}) {
    const controller = new AbortController();
    const cancel = () => controller.abort(signal.reason);
    if (signal?.aborted) controller.abort(signal.reason);
    else signal?.addEventListener('abort', cancel, { once: true });
    let timer;
    const deadline = typeof AbortSignal.timeout === 'function' ? AbortSignal.timeout(timeout) : null;
    const expire = () => controller.abort(new DOMException('timeout', 'TimeoutError'));
    if (deadline) deadline.addEventListener('abort', expire, { once: true });
    else timer = setTimeout(expire, timeout);
    try {
        const query = new URLSearchParams(params).toString();
        const response = await fetch(`${API_BASE}${path}${query ? '?' + query : ''}`, {
            method, signal: controller.signal, cache: 'no-store',
            ...(body ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {}),
        });
        let data;
        try { data = await response.json(); }
        catch (error) {
            if (['AbortError', 'TimeoutError'].includes(error.name)) throw error;
            throw new ApiError('서버 응답 형식이 올바르지 않아.', 'INVALID_RESPONSE');
        }
        if (!response.ok) {
            const retryAfter = data.error?.retryAfter;
            const suffix = retryAfter && data.error?.code !== 'DAILY_REFRESH_LIMIT' ? ` (${retryAfter}초 후 재시도)` : '';
            throw new ApiError((data.error?.message || 'API 요청에 실패했어.') + suffix, data.error?.code, retryAfter);
        }
        return data;
    } catch (error) {
        if (error instanceof ApiError || error.name === 'AbortError') throw error;
        if (error.name === 'TimeoutError') throw new ApiError('요청 대기 시간이 초과됐어. 잠시 후 다시 확인해 줘.', 'REQUEST_TIMEOUT');
        throw new ApiError('로컬 API 서버에 연결하지 못했어. README대로 서버를 실행해 줘.', 'SERVER_UNAVAILABLE');
    } finally {
        signal?.removeEventListener('abort', cancel);
        deadline?.removeEventListener('abort', expire);
        clearTimeout(timer);
    }
}

export const api = {
    profile: (handle, { refresh = false, ...options } = {}) => refresh ? request('/api/profile/refresh', {}, { ...options, method: 'POST', body: { handle }, timeout: 600000 }) : request('/api/profile', { handle }, options),
    tags: (settings, options) => request('/api/tags', settings, { ...options, timeout: 600000 }),
    inner: (settings, options) => request('/api/inner', settings, { ...options, timeout: 600000 }),
    analyze: async (settings, options) => {
        const result = await request('/api/analysis', settings, { ...options, timeout: 600000 });
        if (result.ratingModel !== 'original-product-v1') throw new ApiError('레이팅 계산 방식이 바뀌었어. 로컬 API 서버를 재시작하고 다시 분석해 줘.', 'ANALYSIS_VERSION_MISMATCH');
        return result;
    },
    recommend: (settings, weak = false, options) => request('/api/recommend', {
        handle: settings.handle, goal: settings.goal, difficulty: settings.difficulty,
        mode: settings.mode, weak: weak ? 'true' : 'false',
        ...(settings.snapshotAt !== undefined ? { snapshotAt: settings.snapshotAt } : {}),
        ...(settings.snapshotRevision ? { snapshotRevision: settings.snapshotRevision } : {}),
    }, options),
};
