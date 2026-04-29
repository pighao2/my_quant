// 文件名: static/js/app.js
// 前端交互逻辑：导航切换 + 多对话管理 + AI聊天

(function () {
    'use strict';

    const state = {
        currentModule: 'market',
        currentModel: 'deepseek-chat',
        currentModelName: 'DeepSeek Chat',
        currentConvId: null,
        isLoading: false,
    };

    const $ = (sel) => document.querySelector(sel);
    const $$ = (sel) => document.querySelectorAll(sel);

    // ── 导航模块切换 ──────────────────────────────
    function initNavigation() {
        $$('.nav-item').forEach(item => {
            item.addEventListener('click', () => {
                const module = item.dataset.module;
                if (state.currentModule === module) return;
                state.currentModule = module;
                $$('.nav-item').forEach(n => n.classList.remove('active'));
                item.classList.add('active');
                $$('.module-page').forEach(p => p.classList.remove('active'));
                const target = document.getElementById(`module-${module}`);
                if (target) target.classList.add('active');
            });
        });
    }

    // ── AI模型选择器 ──────────────────────────────
    function initModelSelector() {
        const btn = $('#modelSelectorBtn');
        const dropdown = $('#modelDropdown');
        const nameSpan = $('#currentModelName');

        btn.addEventListener('click', (e) => {
            e.stopPropagation();
            dropdown.classList.toggle('hidden');
        });

        document.addEventListener('click', () => dropdown.classList.add('hidden'));
        dropdown.addEventListener('click', (e) => e.stopPropagation());

        $$('.model-option').forEach(opt => {
            opt.addEventListener('click', () => {
                state.currentModel = opt.dataset.modelId;
                state.currentModelName = opt.querySelector('.model-option-name').textContent;
                nameSpan.textContent = state.currentModelName;
                $$('.model-option').forEach(o => o.classList.remove('selected'));
                opt.classList.add('selected');
                dropdown.classList.add('hidden');
            });
        });

        const firstOpt = document.querySelector('.model-option');
        if (firstOpt) firstOpt.classList.add('selected');
    }

    // ── Markdown 渲染 ──────────────────────────────
    function renderMarkdown(text) {
        if (typeof marked === 'undefined') return escapeHtml(text);
        try {
            marked.setOptions({ breaks: true, gfm: true });
            return marked.parse(text);
        } catch (e) {
            return escapeHtml(text);
        }
    }

    function escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML.replace(/\n/g, '<br>');
    }

    // ── DOM 工具 ───────────────────────────────────
    function createMessageElement(role, content, isError = false) {
        const wrapper = document.createElement('div');
        wrapper.className = `chat-message ${role}${isError ? ' error' : ''}`;

        const contentDiv = document.createElement('div');
        contentDiv.className = 'message-content';
        if (role === 'assistant' && !isError) {
            contentDiv.innerHTML = renderMarkdown(content);
        } else {
            contentDiv.textContent = content;
        }

        const metaDiv = document.createElement('div');
        metaDiv.className = 'message-meta';
        const now = new Date();
        const time = `${now.getHours().toString().padStart(2, '0')}:${now.getMinutes().toString().padStart(2, '0')}`;
        metaDiv.textContent = role === 'assistant' ? `${state.currentModelName} · ${time}` : time;

        wrapper.appendChild(contentDiv);
        wrapper.appendChild(metaDiv);
        return wrapper;
    }

    function createTypingIndicator() {
        const wrapper = document.createElement('div');
        wrapper.className = 'chat-message assistant';
        wrapper.id = 'typingIndicator';
        const dots = document.createElement('div');
        dots.className = 'message-content typing-indicator';
        for (let i = 0; i < 3; i++) dots.appendChild(document.createElement('span'));
        wrapper.appendChild(dots);
        return wrapper;
    }

    function removeTypingIndicator() {
        const el = document.getElementById('typingIndicator');
        if (el) el.remove();
    }

    function scrollChatToBottom() {
        const container = $('#chatMessages');
        if (container) setTimeout(() => { container.scrollTop = container.scrollHeight; }, 50);
    }

    function getChatMessagesContainer() {
        return $('#chatMessages');
    }

    function clearChatMessages() {
        const container = getChatMessagesContainer();
        if (container) container.innerHTML = '';
    }

    function showWelcome() {
        const container = getChatMessagesContainer();
        if (!container) return;
        container.innerHTML = `
            <div class="welcome-message">
                <div class="welcome-icon">🤖</div>
                <h3>AI 分析助手</h3>
                <p>我可以基于本地数据库中的真实A股数据，帮你进行：</p>
                <div class="welcome-suggestions">
                    <button class="suggestion-chip" data-query="查询最新交易日的第二阶段股票有哪些？">第二阶段选股</button>
                    <button class="suggestion-chip" data-query="统计全市场今日涨幅前10的股票">市场涨幅榜</button>
                    <button class="suggestion-chip" data-query="帮我分析贵州茅台(600519.SH)近60个交易日的走势和均线情况">个股分析</button>
                    <button class="suggestion-chip" data-query="计算一个简单的均线突破策略：买入条件是收盘价上穿20日均线且当日涨幅>2%，卖出条件是收盘价跌破10日均线，请基于最近一年数据做回测">策略回测</button>
                </div>
            </div>`;
        initSuggestions();
    }

    function hideWelcome() {
        const welcome = document.querySelector('.welcome-message');
        if (welcome) welcome.style.display = 'none';
    }

    function renderMessagesToChat(messages) {
        clearChatMessages();
        const container = getChatMessagesContainer();
        if (!container) return;

        messages.forEach(msg => {
            const role = msg.role === 'tool' ? 'assistant' : msg.role;
            if (msg.content && msg.content.trim()) {
                const el = createMessageElement(role, msg.content);
                container.appendChild(el);
            }
        });
        scrollChatToBottom();
    }

    // ── 对话侧栏管理 ──────────────────────────────
    async function loadConversationList() {
        try {
            const resp = await fetch('/api/conversations');
            const list = await resp.json();
            const listEl = $('#convList');
            if (!listEl) return;

            if (list.length === 0) {
                listEl.innerHTML = '<div class="conv-empty">暂无对话<br>点击上方按钮新建</div>';
                return;
            }

            listEl.innerHTML = '';
            list.forEach(conv => {
                const item = document.createElement('div');
                item.className = `conv-item${conv.id === state.currentConvId ? ' active' : ''}`;
                item.dataset.convId = conv.id;
                item.innerHTML = `
                    <span class="conv-item-title" title="${escapeHtml(conv.title)}">${escapeHtml(conv.title)}</span>
                    <button class="conv-item-delete" title="删除">×</button>
                `;

                item.querySelector('.conv-item-title').addEventListener('click', () => switchConversation(conv.id));
                item.querySelector('.conv-item-delete').addEventListener('click', (e) => {
                    e.stopPropagation();
                    deleteConversation(conv.id);
                });

                listEl.appendChild(item);
            });
        } catch (e) {
            console.error('加载对话列表失败:', e);
        }
    }

    function updateConvActiveState() {
        $$('.conv-item').forEach(item => {
            item.classList.toggle('active', item.dataset.convId === state.currentConvId);
        });
    }

    async function createNewConversation() {
        try {
            const resp = await fetch('/api/conversations', { method: 'POST' });
            const conv = await resp.json();
            state.currentConvId = conv.id;
            showWelcome();
            await loadConversationList();
            updateConvActiveState();
            $('#chatInput').focus();
        } catch (e) {
            console.error('创建对话失败:', e);
        }
    }

    async function switchConversation(convId) {
        if (state.currentConvId === convId) return;
        state.currentConvId = convId;
        updateConvActiveState();

        try {
            const resp = await fetch(`/api/conversations/${convId}`);
            const conv = await resp.json();
            if (conv.messages && conv.messages.length > 0) {
                renderMessagesToChat(conv.messages);
            } else {
                showWelcome();
            }
        } catch (e) {
            console.error('加载对话失败:', e);
            showWelcome();
        }
    }

    async function deleteConversation(convId) {
        try {
            await fetch(`/api/conversations/${convId}`, { method: 'DELETE' });
            if (state.currentConvId === convId) {
                state.currentConvId = null;
                showWelcome();
            }
            await loadConversationList();
            updateConvActiveState();
        } catch (e) {
            console.error('删除对话失败:', e);
        }
    }

    function initConvSidebar() {
        $('#newConvBtn').addEventListener('click', createNewConversation);
        loadConversationList();
    }

    // ── 发送消息 ──────────────────────────────────
    async function sendMessage(message) {
        if (state.isLoading || !message.trim()) return;

        state.isLoading = true;
        const input = $('#chatInput');
        const sendBtn = $('#sendBtn');
        input.disabled = true;
        sendBtn.disabled = true;

        hideWelcome();
        const container = getChatMessagesContainer();
        const userMsg = createMessageElement('user', message);
        container.appendChild(userMsg);
        scrollChatToBottom();

        const typing = createTypingIndicator();
        container.appendChild(typing);
        scrollChatToBottom();

        try {
            const resp = await fetch('/api/chat', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    message,
                    model: state.currentModel,
                    conversation_id: state.currentConvId,
                }),
            });

            const data = await resp.json();
            removeTypingIndicator();

            if (data.error) {
                container.appendChild(createMessageElement('assistant', data.error, true));
            } else {
                const aiMsg = createMessageElement('assistant', data.response);
                container.appendChild(aiMsg);
                if (typeof hljs !== 'undefined') {
                    aiMsg.querySelectorAll('pre code').forEach(block => hljs.highlightElement(block));
                }
                // 刷新对话列表（标题可能已更新）
                await loadConversationList();
                updateConvActiveState();
            }
        } catch (err) {
            removeTypingIndicator();
            container.appendChild(createMessageElement('assistant', `网络请求失败: ${err.message}`, true));
        } finally {
            state.isLoading = false;
            input.disabled = false;
            sendBtn.disabled = false;
            input.focus();
            scrollChatToBottom();
        }
    }

    // ── 输入框处理 ────────────────────────────────
    function initChatInput() {
        const input = $('#chatInput');
        const sendBtn = $('#sendBtn');

        sendBtn.addEventListener('click', () => {
            const message = input.value.trim();
            if (message) {
                input.value = '';
                input.style.height = 'auto';
                sendMessage(message);
            }
        });

        input.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                const message = input.value.trim();
                if (message) {
                    input.value = '';
                    input.style.height = 'auto';
                    sendMessage(message);
                }
            }
        });

        input.addEventListener('input', () => {
            input.style.height = 'auto';
            input.style.height = Math.min(input.scrollHeight, 150) + 'px';
        });
    }

    // ── 建议问题快捷输入 ──────────────────────────
    function initSuggestions() {
        $$('.suggestion-chip').forEach(chip => {
            chip.addEventListener('click', () => {
                const query = chip.dataset.query;
                if (query) {
                    document.querySelector('.nav-item[data-module="ai"]').click();
                    if (!state.currentConvId) {
                        createNewConversation().then(() => sendMessage(query));
                    } else {
                        sendMessage(query);
                    }
                }
            });
        });
    }

    // ── 键盘快捷键 ────────────────────────────────
    function initKeyboard() {
        document.addEventListener('keydown', (e) => {
            if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
                e.preventDefault();
                const aiNav = document.querySelector('.nav-item[data-module="ai"]');
                if (aiNav) aiNav.click();
                if (!state.currentConvId) createNewConversation();
                $('#chatInput').focus();
            }
        });
    }

    // ── 初始化 ────────────────────────────────────
    function init() {
        initNavigation();
        initModelSelector();
        initConvSidebar();
        initChatInput();
        initSuggestions();
        initKeyboard();
    }

    document.addEventListener('DOMContentLoaded', init);
})();
