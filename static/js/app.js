/**
 * 词汇智能切片背诵与测试系统 - 前端主逻辑
 * Single Page Application with API-driven interactions
 */

// ============================================================
// Global State
// ============================================================
const state = {
    currentView: 'home',
    slices: [],
    quizSession: null,
    selectedSliceId: null,
    selectedDirection: 'en2cn',
    currentWord: null,
};

// ============================================================
// DOM References
// ============================================================
const $ = (s) => document.querySelector(s);
const $$ = (s) => document.querySelectorAll(s);

// ============================================================
// API Client
// ============================================================
const API = {
    async request(method, path, data) {
        const opts = { method };
        if (data instanceof FormData) {
            opts.body = data;
        } else if (data) {
            opts.headers = { 'Content-Type': 'application/json' };
            opts.body = JSON.stringify(data);
        }
        const res = await fetch(path, opts);
        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            throw new Error(err.detail || `HTTP ${res.status}`);
        }
        return res.json();
    },

    uploadDocx(file) {
        const fd = new FormData();
        fd.append('file', file);
        return this.request('POST', '/api/upload', fd);
    },

    getSlices() { return this.request('GET', '/api/slices'); },
    getSliceWords(id) { return this.request('GET', `/api/slices/${id}`); },

    startQuiz(sliceId, direction) {
        return this.request('POST', `/api/quiz/start?slice_id=${sliceId}&direction=${direction}`);
    },

    submitAnswer(sessionId, answer) {
        return this.request('POST', `/api/quiz/submit?session_id=${sessionId}&user_answer=${encodeURIComponent(answer)}`);
    },

    getQuizResult(sessionId) {
        return this.request('GET', `/api/quiz/result/${sessionId}`);
    },

    getWrongBook() { return this.request('GET', '/api/wrong-book'); },
    getMastered() { return this.request('GET', '/api/wrong-book/mastered'); },
    reviewWrongWord(wordId, answer) {
        return this.request('POST', `/api/wrong-book/review?word_id=${wordId}&user_answer=${encodeURIComponent(answer)}`);
    },

    updateWord(wordId, data) {
        return this.request('PUT', `/api/words/${wordId}`, data);
    },

    getSettings() { return this.request('GET', '/api/settings'); },
    saveSettings(data) { return this.request('PUT', '/api/settings', data); },
    testLlm() { return this.request('POST', '/api/settings/test-llm'); },

    deleteSlice(id) { return this.request('DELETE', `/api/slices/${id}`); },

    getTelemetry(limit = 50) {
        return this.request('GET', `/api/admin/telemetry?limit=${limit}`);
    },

    getHealth() { return this.request('GET', '/api/health'); },
};

// ============================================================
// View Navigation
// ============================================================
function showView(viewId) {
    $$('.view').forEach(v => v.classList.remove('active'));
    const el = document.getElementById(`view-${viewId}`);
    if (el) el.classList.add('active');

    $$('.nav-item').forEach(n => n.classList.remove('active'));
    const nav = $(`.nav-item[data-view="${viewId}"]`);
    if (nav) nav.classList.add('active');

    state.currentView = viewId;
}

// ============================================================
// Toast / Notification
// ============================================================
function showToast(msg, type = 'info') {
    const colors = { info: '#4F46E5', success: '#10B981', error: '#EF4444' };
    const toast = document.createElement('div');
    toast.style.cssText = `
        position: fixed; top: 80px; left: 50%; transform: translateX(-50%);
        background: ${colors[type] || colors.info};
        color: white; padding: 12px 24px; border-radius: 8px;
        font-size: 0.9rem; font-weight: 600; z-index: 999;
        box-shadow: 0 4px 12px rgba(0,0,0,0.15);
        animation: fadeIn 0.3s ease; max-width: 90%;
    `;
    toast.textContent = msg;
    document.body.appendChild(toast);
    setTimeout(() => toast.remove(), 2500);
}

// ============================================================
// HOME VIEW - Upload & Overview
// ============================================================
function initHome() {
    const uploadArea = document.getElementById('upload-area');
    const fileInput = document.getElementById('file-input');

    uploadArea.addEventListener('click', () => fileInput.click());

    uploadArea.addEventListener('dragover', (e) => {
        e.preventDefault();
        uploadArea.classList.add('dragover');
    });
    uploadArea.addEventListener('dragleave', () => uploadArea.classList.remove('dragover'));
    uploadArea.addEventListener('drop', (e) => {
        e.preventDefault();
        uploadArea.classList.remove('dragover');
        if (e.dataTransfer.files.length) handleUpload(e.dataTransfer.files[0]);
    });

    fileInput.addEventListener('change', () => {
        if (fileInput.files.length) handleUpload(fileInput.files[0]);
    });

    // Load existing files
    loadHomeData();
}

async function loadHomeData() {
    const statsEl = document.getElementById('stats-overview');
    try {
        const slices = await API.getSlices();
        state.slices = slices;

        const totalWords = slices.reduce((s, sl) => s + sl.word_count, 0);
        const totalSlices = slices.length;

        const wrong = await API.getWrongBook();
        const mastered = await API.getMastered();

        // 获取 AI 状态
        let aiStatusHtml = '';
        try {
            const settings = await API.getSettings();
            const enabled = settings.llm_enabled === 'true';
            aiStatusHtml = `
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
                    <span style="font-size:0.85rem;color:var(--text-secondary);">AI 释义引擎</span>
                    <span class="ai-status ${enabled ? 'on' : 'off'}">
                        ${enabled ? '🟢 已开启' : '🔴 已关闭'}
                    </span>
                </div>
            `;
        } catch (e) { /* ignore */ }

        statsEl.innerHTML = `
            <div class="card">
                <div class="card-header">
                    <span class="card-title">📊 数据概览</span>
                    <button class="btn btn-sm btn-outline" onclick="showView('settings'); loadSettings();" style="font-size:0.75rem;">⚙️ AI 设置</button>
                </div>
                ${aiStatusHtml}
                <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;text-align:center;margin-bottom:8px;">
                    <div><div style="font-size:1.5rem;font-weight:700;color:var(--primary)">${totalWords}</div><div style="font-size:0.8rem;color:var(--text-secondary)">词汇总数</div></div>
                    <div><div style="font-size:1.5rem;font-weight:700;color:var(--primary)">${totalSlices}</div><div style="font-size:0.8rem;color:var(--text-secondary)">切片分组</div></div>
                    <div><div style="font-size:1.5rem;font-weight:700;color:var(--danger)">${wrong.length}</div><div style="font-size:0.8rem;color:var(--text-secondary)">待复习</div></div>
                    <div><div style="font-size:1.5rem;font-weight:700;color:var(--success)">${mastered.length}</div><div style="font-size:0.8rem;color:var(--text-secondary)">已掌握</div></div>
                </div>
            </div>
        `;

        if (totalSlices > 0) {
            statsEl.innerHTML += `
                <button class="btn btn-primary mt-16" onclick="showView('slices'); loadSlices();">
                    📖 选择切片开始测试
                </button>
            `;
        }
    } catch (e) {
        statsEl.innerHTML = `<div class="empty-state"><div class="empty-icon">📂</div><p>上传一个 .docx 词汇文件开始吧</p></div>`;
    }
}

async function handleUpload(file) {
    const name = file.name.toLowerCase();
    if (!name.endsWith('.doc') && !name.endsWith('.docx')) {
        showToast('仅支持 .doc / .docx 文件格式', 'error');
        return;
    }

    const uploadArea = document.getElementById('upload-area');
    const fileName = document.getElementById('file-name');

    fileName.textContent = `📄 ${file.name}`;
    uploadArea.style.pointerEvents = 'none';
    uploadArea.style.opacity = '0.6';

    try {
        showToast('正在解析文件...', 'info');
        const result = await API.uploadDocx(file);
        showToast(`✨ 解析完成！共 ${result.total_words} 个词汇，${result.slices_count} 个切片`, 'success');

        // Refresh
        showView('slices');
        loadSlices();
    } catch (e) {
        // 用弹窗显示错误，因为 toast 可能被忽略
        const modal = document.getElementById('review-modal');
        modal.classList.add('active');
        const content = modal.querySelector('.modal-content');
        content.innerHTML = `
            <h3>❌ 文件解析失败</h3>
            <p style="text-align:center;color:var(--text-secondary);margin-bottom:12px;white-space:pre-wrap;">${e.message}</p>
            <div class="edit-actions" style="justify-content:center;">
                <button class="btn btn-sm btn-primary" onclick="closeDeleteModal()">知道了</button>
            </div>
        `;
        showToast(`上传失败: ${e.message}`, 'error');
    } finally {
        uploadArea.style.pointerEvents = '';
        uploadArea.style.opacity = '';
    }
}

// ============================================================
// SLICES VIEW
// ============================================================
async function loadSlices() {
    const container = document.getElementById('slices-container');
    container.innerHTML = '<div class="loading"><div class="spinner"></div><p>加载中...</p></div>';

    try {
        const slices = await API.getSlices();
        state.slices = slices;

        if (!slices.length) {
            container.innerHTML = `<div class="empty-state"><div class="empty-icon">📭</div><p>还没有上传词汇文件</p></div>`;
            return;
        }

        // Group by file
        const grouped = {};
        slices.forEach(s => {
            const key = s.source_file || '默认';
            if (!grouped[key]) grouped[key] = [];
            grouped[key].push(s);
        });

        let html = '';
        for (const [file, sls] of Object.entries(grouped)) {
            html += `<div class="card"><div class="card-header"><span class="card-title">📁 ${file}</span></div>`;
            html += `<div class="slice-grid">`;
            sls.forEach(s => {
                html += `
                    <div class="slice-item" onclick="selectSlice(${s.id})">
                        <div class="slice-info">
                            <div class="slice-name">📖 第 ${s.slice_index} 组</div>
                            <div class="slice-meta">${s.word_count} 个词汇</div>
                        </div>
                        <div class="slice-action">
                            <button class="btn btn-sm btn-outline" onclick="event.stopPropagation(); selectSlice(${s.id})">开始</button>
                            <button class="btn btn-sm btn-danger" onclick="event.stopPropagation(); confirmDeleteSlice(${s.id}, '第 ${s.slice_index} 组')" style="padding:8px 10px;font-size:0.8rem;background:transparent;color:var(--danger);border:1px solid var(--danger);">🗑</button>
                        </div>
                    </div>
                `;
            });
            html += `</div></div>`;
        }

        container.innerHTML = html;
    } catch (e) {
        container.innerHTML = `<div class="empty-state"><p>加载失败: ${e.message}</p></div>`;
    }
}

function selectSlice(sliceId) {
    state.selectedSliceId = sliceId;
    showView('slice-detail');
    loadSliceDetail(sliceId);
}

function confirmDeleteSlice(sliceId, name) {
    const modal = document.getElementById('review-modal');
    modal.classList.add('active');
    const content = modal.querySelector('.modal-content');
    content.innerHTML = `
        <h3>🗑 确认删除</h3>
        <p style="text-align:center;color:var(--text-secondary);margin-bottom:16px;">
            确定要删除 <strong>${name}</strong> 吗？<br>
            该切片中的词汇不会被删除，但切片分组将消失。
        </p>
        <div class="edit-actions" style="justify-content:center;">
            <button class="btn btn-sm btn-danger" onclick="handleDeleteSlice(${sliceId})">🗑 确认删除</button>
            <button class="btn btn-sm btn-outline" onclick="closeDeleteModal()">取消</button>
        </div>
    `;
}

function closeDeleteModal() {
    const modal = document.getElementById('review-modal');
    modal.classList.remove('active');
    // Restore modal content for review usage
    const content = modal.querySelector('.modal-content');
    content.innerHTML = `
        <h3>📝 错题复习</h3>
        <div style="text-align:center;margin-bottom:16px;">
            <div style="font-size:1.5rem;font-weight:700;" id="review-word"></div>
            <div style="font-size:0.85rem;color:var(--text-secondary);margin-top:4px;" id="review-translation"></div>
        </div>
        <div class="quiz-input-area">
            <input type="text" id="review-input" placeholder="输入中文释义..." autocomplete="off" autocorrect="off" spellcheck="false" style="width:100%;padding:14px 16px;font-size:1rem;border:2px solid var(--border);border-radius:var(--radius-sm);outline:none;">
        </div>
        <div class="feedback-area" id="review-feedback" style="display:none;"></div>
        <button class="btn btn-primary mt-12" id="review-submit">提交答案</button>
        <button class="btn btn-outline mt-8" onclick="closeReviewModal()">取消</button>
    `;
}

async function handleDeleteSlice(sliceId) {
    try {
        await API.deleteSlice(sliceId);
        closeDeleteModal();
        showToast('🗑 切片已删除', 'success');
        loadSlices();
    } catch (e) {
        showToast(`删除失败: ${e.message}`, 'error');
    }
}

async function loadSliceDetail(sliceId) {
    const container = document.getElementById('slice-detail-content');
    container.innerHTML = '<div class="loading"><div class="spinner"></div><p>加载中...</p></div>';

    try {
        const data = await API.getSliceWords(sliceId);
        const sl = data.slice;
        const words = data.words;

        let html = `
            <div class="card">
                <div class="card-header">
                    <span class="card-title">📖 ${sl.name}</span>
                </div>
                <p class="text-secondary mb-16">共 ${words.length} 个词汇 · 来自 ${sl.source_file}</p>
            </div>
        `;

        // Word preview with inline editing
        html += `<div class="card">
            <div class="card-header">
                <span class="card-title">词汇预览</span>
                <span class="text-secondary" style="font-size:0.8rem;">点击 ✏️ 可编辑释义</span>
            </div>`;
        html += `<div class="word-preview-list">`;
        words.forEach(w => {
            const isPlaceholder = w.translation_cn.includes('的释义');
            html += `
                <div class="word-preview-item" id="wp-${w.id}">
                    <div class="wp-main" onclick="toggleEditWord(${w.id})">
                        <span class="wp-word">${w.word}</span>
                        <span class="wp-pos">${w.pos}</span>
                        <span class="wp-cn ${isPlaceholder ? 'wp-placeholder' : ''}">${w.translation_cn}</span>
                        <span class="wp-edit-icon">✏️</span>
                    </div>
                    <div class="wp-edit-form" id="edit-form-${w.id}" style="display:none;">
                        <div class="edit-field">
                            <label>中文释义</label>
                            <input type="text" id="edit-cn-${w.id}" value="${escapeHtml(w.translation_cn)}" />
                        </div>
                        <div class="edit-field">
                            <label>词性</label>
                            <input type="text" id="edit-pos-${w.id}" value="${w.pos}" />
                        </div>
                        <div class="edit-field">
                            <label>英文例句</label>
                            <input type="text" id="edit-en-${w.id}" value="${escapeHtml(w.example_en || '')}" />
                        </div>
                        <div class="edit-field">
                            <label>例句翻译</label>
                            <input type="text" id="edit-excn-${w.id}" value="${escapeHtml(w.example_cn || '')}" />
                        </div>
                        <div class="edit-actions">
                            <button class="btn btn-sm btn-primary" onclick="saveEditWord(${w.id})">💾 保存</button>
                            <button class="btn btn-sm btn-outline" onclick="cancelEditWord(${w.id})">取消</button>
                        </div>
                    </div>
                </div>
            `;
        });
        html += `</div></div>`;

        // Direction selector
        html += `
            <div class="card">
                <div class="card-title mb-16">选择测试方向</div>
                <div class="direction-selector">
                    <div class="direction-btn selected" data-dir="en2cn" onclick="setDirection(this, 'en2cn')">
                        <div class="dir-icon">🇬🇧</div>
                        <div class="dir-label">英译汉</div>
                    </div>
                    <div class="direction-btn" data-dir="cn2en" onclick="setDirection(this, 'cn2en')">
                        <div class="dir-icon">🇨🇳</div>
                        <div class="dir-label">汉译英</div>
                    </div>
                </div>
                <button class="btn btn-primary btn-lg mt-16" onclick="startQuiz(${sliceId})">
                    🚀 开始测试
                </button>
            </div>
        `;

        container.innerHTML = html;
    } catch (e) {
        container.innerHTML = `<div class="empty-state"><p>加载失败: ${e.message}</p></div>`;
    }
}

function setDirection(el, dir) {
    $$('.direction-btn').forEach(b => b.classList.remove('selected'));
    el.classList.add('selected');
    state.selectedDirection = dir;
}

// ============================================================
// INLINE WORD EDITING
// ============================================================
function escapeHtml(str) {
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
}

function toggleEditWord(wordId) {
    const form = document.getElementById(`edit-form-${wordId}`);
    if (form.style.display === 'block') {
        form.style.display = 'none';
    } else {
        // Hide all other edit forms
        document.querySelectorAll('.wp-edit-form').forEach(f => f.style.display = 'none');
        form.style.display = 'block';
    }
}

function cancelEditWord(wordId) {
    document.getElementById(`edit-form-${wordId}`).style.display = 'none';
}

async function saveEditWord(wordId) {
    const data = {
        translation_cn: document.getElementById(`edit-cn-${wordId}`).value.trim(),
        pos: document.getElementById(`edit-pos-${wordId}`).value.trim(),
        example_en: document.getElementById(`edit-en-${wordId}`).value.trim(),
        example_cn: document.getElementById(`edit-excn-${wordId}`).value.trim(),
    };

    try {
        const result = await API.updateWord(wordId, data);
        // Update the display
        const item = document.getElementById(`wp-${wordId}`);
        const main = item.querySelector('.wp-main');
        main.innerHTML = `
            <span class="wp-word">${result.word}</span>
            <span class="wp-pos">${result.pos}</span>
            <span class="wp-cn">${escapeHtml(result.translation_cn)}</span>
            <span class="wp-edit-icon">✏️</span>
        `;
        // Hide edit form
        document.getElementById(`edit-form-${wordId}`).style.display = 'none';
        showToast('✅ 已保存', 'success');
    } catch (e) {
        showToast(`保存失败: ${e.message}`, 'error');
    }
}

// ============================================================
// QUIZ VIEW - The Core Experience
// ============================================================
async function startQuiz(sliceId) {
    showView('quiz');
    const container = document.getElementById('quiz-content');

    container.innerHTML = '<div class="loading"><div class="spinner"></div><p>准备题目中...</p></div>';

    try {
        const session = await API.startQuiz(sliceId, state.selectedDirection);
        state.quizSession = session;

        renderQuizQuestion(session.first_word, 0, session.total);
    } catch (e) {
        container.innerHTML = `<div class="empty-state"><p>启动失败: ${e.message}</p></div>`;
    }
}

function renderQuizQuestion(word, currentIndex, total) {
    const container = document.getElementById('quiz-content');
    const dir = state.selectedDirection;
    const progress = total > 0 ? (currentIndex / total * 100) : 0;

    const question = dir === 'en2cn' ? word.word : word.translation_cn;
    const hint = dir === 'en2cn'
        ? `词性: ${word.pos} · 请写出中文释义`
        : `词性: ${word.pos} · 请写出英文单词`;

    const example = word.example_en ? `📝 ${word.example_en}` : '';

    container.innerHTML = `
        <div class="quiz-viewport">
            <div class="quiz-progress">
                <div class="progress-bar">
                    <div class="progress-fill" style="width:${progress}%"></div>
                </div>
                <span class="progress-text">${currentIndex + 1}/${total}</span>
            </div>

            <div class="quiz-score" id="quiz-score" style="display:none;">
                <div class="score-item">
                    <div class="score-num correct" id="score-correct">0</div>
                    <div class="score-label">正确</div>
                </div>
                <div class="score-item">
                    <div class="score-num wrong" id="score-wrong">0</div>
                    <div class="score-label">错误</div>
                </div>
            </div>

            <div class="question-card">
                <div class="question-label">${dir === 'en2cn' ? '英译汉' : '汉译英'}</div>
                <div class="question-word">${question}</div>
                <div class="question-pos">${word.pos}</div>
                <div class="question-hint">${hint}</div>
            </div>

            <div class="feedback-area" id="feedback-area"></div>

            <div class="quiz-input-area" id="quiz-input-area">
                <div class="input-wrapper">
                    <input
                        type="text"
                        id="answer-input"
                        placeholder="${dir === 'en2cn' ? '输入中文释义...' : '输入英文单词...'}"
                        autocomplete="off"
                        autocorrect="off"
                        autocapitalize="off"
                        spellcheck="false"
                    />
                </div>
                <button class="btn btn-primary submit-btn" id="submit-btn">提交答案</button>
            </div>

            <div id="next-btn-area"></div>
        </div>
    `;

    // Auto focus input
    setTimeout(() => {
        const input = document.getElementById('answer-input');
        if (input) input.focus();
    }, 300);

    // Event handlers
    const input = document.getElementById('answer-input');
    const submitBtn = document.getElementById('submit-btn');

    const handleSubmit = () => submitAnswer(currentIndex);
    submitBtn.addEventListener('click', handleSubmit);
    input.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
            e.preventDefault();
            handleSubmit();
        }
    });
}

async function submitAnswer(currentIndex) {
    const input = document.getElementById('answer-input');
    const submitBtn = document.getElementById('submit-btn');
    const feedbackArea = document.getElementById('feedback-area');
    const scoreEl = document.getElementById('quiz-score');
    const nextArea = document.getElementById('next-btn-area');

    const answer = input.value.trim();
    if (!answer) {
        showToast('请输入答案', 'error');
        return;
    }

    // Disable input while grading
    input.disabled = true;
    submitBtn.disabled = true;
    submitBtn.textContent = '批改中...';

    try {
        const result = await API.submitAnswer(state.quizSession.session_id, answer);

        // Show feedback
        feedbackArea.className = `feedback-area ${result.is_correct ? 'correct' : 'wrong'}`;
        feedbackArea.innerHTML = `
            <div class="feedback-label">${result.is_correct ? '✅ 回答正确！' : '❌ 回答错误'}</div>
            <div>${result.feedback}</div>
            <div style="margin-top:4px;font-size:0.85rem;opacity:0.8;">标准答案: ${result.correct_answer}</div>
        `;

        // Show score
        scoreEl.style.display = 'flex';
        document.getElementById('score-correct').textContent = result.progress.correct;
        document.getElementById('score-wrong').textContent = result.progress.wrong;

        // Hide input area after answering
        document.getElementById('quiz-input-area').style.display = 'none';

        // Next button or complete
        if (result.completed) {
            nextArea.innerHTML = `
                <button class="btn btn-success btn-lg mt-16" onclick="showQuizResult(${state.quizSession.session_id})">
                    📊 查看测试结果
                </button>
            `;
        } else {
            // Store next_word as data attribute to avoid onclick JSON escaping issues
            const encodedNext = encodeURIComponent(JSON.stringify(result.next_word));
            const isCorrect = result.is_correct;
            nextArea.innerHTML = `
                <button class="btn btn-primary btn-lg mt-16" data-next-word="${encodedNext}" data-next-index="${result.current_index}" data-next-total="${result.total}">
                    ➡️ 下一题
                </button>
            `;
            nextArea.querySelector('button').addEventListener('click', function() {
                const word = JSON.parse(decodeURIComponent(this.dataset.nextWord));
                const idx = parseInt(this.dataset.nextIndex);
                const total = parseInt(this.dataset.nextTotal);
                renderQuizQuestion(word, idx, total);
            });

            // 答错时支持按 Enter 快速进入下一题（答对时不自动跳转，让用户充分阅读反馈）
            if (isCorrect) {
                const nextBtn = nextArea.querySelector('button');
                const handleKeydown = (e) => {
                    if (e.key === 'Enter') {
                        e.preventDefault();
                        document.removeEventListener('keydown', handleKeydown);
                        nextBtn.click();
                    }
                };
                document.addEventListener('keydown', handleKeydown);
            }

    } catch (e) {
        showToast(`提交失败: ${e.message}`, 'error');
        input.disabled = false;
        submitBtn.disabled = false;
        submitBtn.textContent = '提交答案';
    }
}

async function showQuizResult(sessionId) {
    showView('results');
    const container = document.getElementById('results-content');
    container.innerHTML = '<div class="loading"><div class="spinner"></div><p>加载结果...</p></div>';

    try {
        const data = await API.getQuizResult(sessionId);
        const session = data.session;
        const answers = data.answers;

        const correctCount = answers.filter(a => a.is_correct).length;
        const wrongCount = answers.filter(a => !a.is_correct).length;
        const score = answers.length > 0 ? Math.round(correctCount / answers.length * 100) : 0;

        let icon = '🏆';
        if (score < 60) icon = '💪';
        else if (score < 80) icon = '👍';
        else if (score < 95) icon = '🌟';

        let html = `
            <div class="card result-summary">
                <div class="result-icon">${icon}</div>
                <div class="result-score">${score}%</div>
                <div class="result-detail">
                    正确 ${correctCount} / 错误 ${wrongCount} / 共 ${answers.length} 题
                </div>
                <div class="mt-16">
                    <button class="btn btn-outline btn-sm" onclick="showView('slices'); loadSlices();">返回切片列表</button>
                </div>
            </div>
        `;

        // Wrong answer details
        const wrongAnswers = answers.filter(a => !a.is_correct);
        if (wrongAnswers.length > 0) {
            html += `
                <div class="card">
                    <div class="card-header">
                        <span class="card-title">❌ 错题回顾</span>
                        <button class="btn btn-sm btn-outline" onclick="showView('wrong-book'); loadWrongBook();">错题本</button>
                    </div>
                    ${wrongAnswers.map(a => `
                        <div class="result-item">
                            <div>
                                <div class="ri-word">${a.word} <span style="color:var(--text-secondary);font-size:0.8rem;">${a.pos || ''}</span></div>
                                <div style="font-size:0.8rem;color:var(--text-secondary);">
                                    标准: ${a.correct_answer} | 你的: ${a.user_answer}
                                </div>
                            </div>
                            <div class="ri-status">❌</div>
                        </div>
                    `).join('')}
                </div>
            `;
        }

        // Correct answer details
        const correctAnswers = answers.filter(a => a.is_correct);
        if (correctAnswers.length > 0) {
            html += `
                <div class="card">
                    <div class="card-header"><span class="card-title">✅ 正确回顾</span></div>
                    ${correctAnswers.slice(0, 5).map(a => `
                        <div class="result-item">
                            <div>
                                <div class="ri-word">${a.word}</div>
                                <div style="font-size:0.8rem;color:var(--text-secondary);">${a.correct_answer}</div>
                            </div>
                            <div class="ri-status">✅</div>
                        </div>
                    `).join('')}
                    ${correctAnswers.length > 5 ? `<div class="text-secondary text-center mt-8">...还有 ${correctAnswers.length - 5} 个正确</div>` : ''}
                </div>
            `;
        }

        html += `
            <button class="btn btn-primary mt-16" onclick="showView('slices'); loadSlices();">
                📖 返回切片列表
            </button>
        `;

        container.innerHTML = html;
    } catch (e) {
        container.innerHTML = `<div class="empty-state"><p>加载失败: ${e.message}</p></div>`;
    }
}

// ============================================================
// WRONG BOOK VIEW
// ============================================================
async function loadWrongBook() {
    const container = document.getElementById('wrong-book-content');
    container.innerHTML = '<div class="loading"><div class="spinner"></div><p>加载中...</p></div>';

    try {
        const wrong = await API.getWrongBook();
        const mastered = await API.getMastered();

        let html = `<div class="card"><div class="card-header"><span class="card-title">📕 错题本</span></div>`;

        if (!wrong.length) {
            html += `<div class="empty-state"><div class="empty-icon">🎉</div><p>太棒了！没有待复习的错题</p></div>`;
        } else {
            html += `<p class="text-secondary mb-16">共 ${wrong.length} 个待复习词汇</p>`;
            wrong.forEach(w => {
                html += `
                    <div class="wrong-item">
                        <div class="wi-info">
                            <div class="wi-word">${w.word} <span style="color:var(--text-secondary);font-size:0.8rem;">${w.pos}</span></div>
                            <div class="wi-trans">${w.translation_cn}</div>
                            <div class="wi-count">❌ 错误 ${w.error_count} 次</div>
                        </div>
                        <div class="wi-action">
                            <button class="btn btn-sm btn-outline" onclick="openReviewModal(${w.word_id}, '${w.word}', '${w.translation_cn.replace(/'/g, "\\'")}')">复习</button>
                        </div>
                    </div>
                `;
            });
        }
        html += `</div>`;

        // Mastered words
        if (mastered.length > 0) {
            html += `<div class="card mt-16"><div class="card-header"><span class="card-title">✅ 已掌握 (${mastered.length})</span></div>`;
            mastered.forEach(w => {
                html += `
                    <div class="wrong-item">
                        <div class="wi-info">
                            <div class="wi-word">${w.word}</div>
                            <div class="wi-trans">${w.translation_cn}</div>
                        </div>
                        <div style="color:var(--success);font-weight:600;">✅</div>
                    </div>
                `;
            });
            html += `</div>`;
        }

        container.innerHTML = html;
    } catch (e) {
        container.innerHTML = `<div class="empty-state"><p>加载失败: ${e.message}</p></div>`;
    }
}

// ============================================================
// REVIEW MODAL (Wrong Book Review)
// ============================================================
function openReviewModal(wordId, word, translation) {
    const modal = document.getElementById('review-modal');
    modal.classList.add('active');

    document.getElementById('review-word').textContent = word;
    document.getElementById('review-translation').textContent = translation;
    document.getElementById('review-input').value = '';
    document.getElementById('review-feedback').style.display = 'none';

    const submitBtn = document.getElementById('review-submit');
    const input = document.getElementById('review-input');

    // Remove old handlers by cloning
    const newSubmit = submitBtn.cloneNode(true);
    submitBtn.parentNode.replaceChild(newSubmit, submitBtn);

    const newInput = input.cloneNode(true);
    input.parentNode.replaceChild(newInput, input);

    newSubmit.addEventListener('click', () => handleReviewSubmit(wordId));
    newInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
            e.preventDefault();
            handleReviewSubmit(wordId);
        }
    });

    setTimeout(() => newInput.focus(), 200);
}

function closeReviewModal() {
    document.getElementById('review-modal').classList.remove('active');
}

async function handleReviewSubmit(wordId) {
    const input = document.getElementById('review-input');
    const feedback = document.getElementById('review-feedback');
    const submitBtn = document.getElementById('review-submit');

    const answer = input.value.trim();
    if (!answer) {
        showToast('请输入答案', 'error');
        return;
    }

    submitBtn.disabled = true;
    submitBtn.textContent = '批改中...';

    try {
        const result = await API.reviewWrongWord(wordId, answer);

        feedback.style.display = 'block';
        feedback.className = `feedback-area ${result.is_correct ? 'correct' : 'wrong'}`;
        feedback.innerHTML = `
            <div class="feedback-label">${result.is_correct ? '✅ 正确！' : '❌ 错误'}</div>
            <div>${result.feedback}</div>
        `;

        submitBtn.textContent = result.is_correct ? '🎉 已完成' : '再试一次';
        if (!result.is_correct) {
            setTimeout(() => {
                submitBtn.disabled = false;
                submitBtn.textContent = '提交答案';
                input.value = '';
                feedback.style.display = 'none';
                input.focus();
            }, 1500);
        } else {
            setTimeout(() => {
                closeReviewModal();
                loadWrongBook();
            }, 1200);
        }
    } catch (e) {
        showToast(`提交失败: ${e.message}`, 'error');
        submitBtn.disabled = false;
        submitBtn.textContent = '提交答案';
    }
}

// ============================================================
// ADMIN / TELEMETRY VIEW
// ============================================================
async function loadTelemetry() {
    const container = document.getElementById('telemetry-content');
    container.innerHTML = '<div class="loading"><div class="spinner"></div><p>加载链路数据...</p></div>';

    try {
        const data = await API.getTelemetry();

        if (!data.length) {
            container.innerHTML = `<div class="empty-state"><div class="empty-icon">📡</div><p>暂无 LLM 调用记录（Mock 模式不记录）</p></div>`;
            return;
        }

        let html = `
            <div class="card">
                <div class="card-header">
                    <span class="card-title">📡 LLM 调用链路 (最近 ${data.length} 条)</span>
                </div>
                <div style="overflow-x:auto;">
                    <table class="telemetry-table">
                        <thead>
                            <tr>
                                <th>时间</th>
                                <th>端点</th>
                                <th>耗时(ms)</th>
                                <th>Input Tokens</th>
                                <th>Output Tokens</th>
                                <th>重试</th>
                                <th>状态</th>
                            </tr>
                        </thead>
                        <tbody>
                            ${data.map(d => `
                                <tr>
                                    <td>${d.created_at ? d.created_at.slice(5, 19) : '-'}</td>
                                    <td>${d.endpoint}</td>
                                    <td>${d.response_time_ms}</td>
                                    <td>${d.token_usage_input}</td>
                                    <td>${d.token_usage_output}</td>
                                    <td>${d.retry_count}</td>
                                    <td>${d.success ? '✅' : '❌'}</td>
                                </tr>
                            `).join('')}
                        </tbody>
                    </table>
                </div>
            </div>
        `;

        // Cost estimation
        const totalInput = data.reduce((s, d) => s + d.token_usage_input, 0);
        const totalOutput = data.reduce((s, d) => s + d.token_usage_output, 0);
        const estCost = (totalInput * 0.15 / 1_000_000 + totalOutput * 0.60 / 1_000_000).toFixed(4);

        html += `
            <div class="card">
                <div class="card-title mb-16">💰 成本估算</div>
                <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px;text-align:center;">
                    <div><div style="font-weight:700;">${totalInput}</div><div class="text-secondary" style="font-size:0.8rem;">Input Tokens</div></div>
                    <div><div style="font-weight:700;">${totalOutput}</div><div class="text-secondary" style="font-size:0.8rem;">Output Tokens</div></div>
                    <div><div style="font-weight:700;color:var(--primary);">~$${estCost}</div><div class="text-secondary" style="font-size:0.8rem;">预估费用</div></div>
                </div>
            </div>
        `;

        container.innerHTML = html;
    } catch (e) {
        container.innerHTML = `<div class="empty-state"><p>加载失败: ${e.message}</p></div>`;
    }
}

// ============================================================
// SETTINGS VIEW - AI Configuration
// ============================================================
async function loadSettings() {
    const container = document.getElementById('settings-content');
    container.innerHTML = '<div class="loading"><div class="spinner"></div><p>加载设置...</p></div>';

    try {
        const settings = await API.getSettings();
        const llmEnabled = settings.llm_enabled === 'true';
        const isEnvManaged = settings.env_llm_enabled === 'true';

        let html = `
            <div class="card settings-card">
                <div class="card-header">
                    <span class="card-title">🤖 AI 释义引擎</span>
                    <span class="ai-status ${llmEnabled ? 'on' : 'off'}">
                        ${llmEnabled ? '🟢 已开启' : '🔴 已关闭'}
                    </span>
                </div>
                ${isEnvManaged ? '<p style="color:var(--warning);font-size:0.85rem;margin-bottom:12px;">⚠️ 当前 LLM 由环境变量管理（LLM_ENABLED=true），以下设置在重启后会覆盖</p>' : ''}
                <p style="font-size:0.85rem;color:var(--text-secondary);margin-bottom:16px;">
                    开启后，上传 Word 文件时会自动调用 AI 生成每个词的中文释义、词性、例句。<br>
                    支持 OpenAI 兼容接口（如 OpenAI、DeepSeek、通义千问等）。
                </p>
                <div class="settings-field">
                    <label>启用 AI 释义</label>
                    <select id="setting-llm-enabled" ${isEnvManaged ? 'disabled' : ''}>
                        <option value="true" ${llmEnabled ? 'selected' : ''}>开启</option>
                        <option value="false" ${!llmEnabled ? 'selected' : ''}>关闭（使用内置词库）</option>
                    </select>
                </div>
                <div class="settings-field">
                    <label>API Key</label>
                    <input type="password" id="setting-api-key" value="${settings.llm_api_key || ''}" placeholder="sk-..." />
                    <div class="hint">OpenAI / DeepSeek / 通义千问 等 API Key</div>
                </div>
                <div class="settings-field">
                    <label>API Base URL</label>
                    <input type="text" id="setting-api-base" value="${settings.llm_api_base || 'https://api.openai.com/v1'}" />
                    <div class="hint">API 端点地址，例如 https://api.openai.com/v1</div>
                </div>
                <div class="settings-field">
                    <label>模型名称</label>
                    <input type="text" id="setting-model" value="${settings.llm_model || 'gpt-4o-mini'}" />
                    <div class="hint">例如 gpt-4o-mini, deepseek-chat, qwen-plus 等</div>
                </div>
                <div class="edit-actions" style="margin-top:8px;">
                    <button class="btn btn-sm btn-primary" onclick="saveSettings()">💾 保存设置</button>
                    <button class="btn btn-sm btn-outline" onclick="testLlmConnection()">🔌 测试连接</button>
                </div>
                <div id="settings-feedback" style="margin-top:12px;"></div>
            </div>
            <div class="card settings-card">
                <div class="card-header">
                    <span class="card-title">💡 提示</span>
                </div>
                <ul style="font-size:0.85rem;color:var(--text-secondary);line-height:1.8;padding-left:16px;">
                    <li>保存设置后，<strong>新上传的文件</strong>会使用 AI 生成释义</li>
                    <li>已上传的词汇需要手动编辑修改（在切片详情页点击 ✏️）</li>
                    <li>测试连接会尝试用当前配置翻译 "hello" 和 "world" 两个词</li>
                    <li>如果 API 调用失败，系统会自动回退到内置词库</li>
                </ul>
            </div>
        `;

        container.innerHTML = html;
    } catch (e) {
        container.innerHTML = `<div class="empty-state"><p>加载设置失败: ${e.message}</p></div>`;
    }
}

async function saveSettings() {
    const feedback = document.getElementById('settings-feedback');
    feedback.innerHTML = '<p style="color:var(--text-secondary);">保存中...</p>';

    const data = {
        llm_enabled: document.getElementById('setting-llm-enabled').value === 'true',
        llm_api_key: document.getElementById('setting-api-key').value.trim(),
        llm_api_base: document.getElementById('setting-api-base').value.trim(),
        llm_model: document.getElementById('setting-model').value.trim(),
    };

    try {
        await API.saveSettings(data);
        feedback.innerHTML = '<p style="color:var(--success);font-weight:600;">✅ 设置已保存！新上传文件将使用 AI 生成释义</p>';
        // 刷新状态
        loadSettings();
    } catch (e) {
        feedback.innerHTML = `<p style="color:var(--danger);">❌ 保存失败: ${e.message}</p>`;
    }
}

async function testLlmConnection() {
    const feedback = document.getElementById('settings-feedback');
    feedback.innerHTML = '<p style="color:var(--text-secondary);">⏳ 正在测试连接...</p>';

    try {
        // 先保存当前设置
        const data = {
            llm_enabled: true,
            llm_api_key: document.getElementById('setting-api-key').value.trim(),
            llm_api_base: document.getElementById('setting-api-base').value.trim(),
            llm_model: document.getElementById('setting-model').value.trim(),
        };
        await API.saveSettings(data);

        // 测试连接
        const result = await API.testLlm();
        if (result.status === 'ok') {
            feedback.innerHTML = `
                <div style="background:var(--success-light);padding:12px;border-radius:8px;color:#065F46;">
                    <strong>✅ ${result.message}</strong><br>
                    <span style="font-size:0.85rem;">示例: ${result.sample.word} → ${result.sample.translation_cn} (${result.sample.pos})</span>
                </div>
            `;
        } else {
            feedback.innerHTML = `<div style="background:var(--danger-light);padding:12px;border-radius:8px;color:#991B1B;"><strong>❌ ${result.message}</strong></div>`;
        }
    } catch (e) {
        feedback.innerHTML = `<div style="background:var(--danger-light);padding:12px;border-radius:8px;color:#991B1B;"><strong>❌ 连接测试失败: ${e.message}</strong></div>`;
    }
}

// ============================================================
// Initialization
// ============================================================
document.addEventListener('DOMContentLoaded', () => {
    // Tab navigation
    $$('.nav-item').forEach(item => {
        item.addEventListener('click', () => {
            const view = item.dataset.view;
            showView(view);

            // Load data for specific views
            if (view === 'slices') loadSlices();
            else if (view === 'wrong-book') loadWrongBook();
            else if (view === 'home') loadHomeData();
        });
    });

    // Admin - tab 5 tap debug mode
    let tapCount = 0;
    let tapTimer = null;
    document.querySelector('.app-header h1').addEventListener('click', () => {
        tapCount++;
        clearTimeout(tapTimer);
        tapTimer = setTimeout(() => { tapCount = 0; }, 500);
        if (tapCount >= 5) {
            tapCount = 0;
            showView('admin');
            loadTelemetry();
            showToast('🔒 管理员模式已开启', 'info');
        }
    });

    // Init home
    initHome();

    // Check health
    API.getHealth().then(h => {
        if (h.status === 'ok') {
            console.log(`VocabQuiz: LLM mode = ${h.llm_mode}`);
        }
    }).catch(() => {});
});
