const messageInput = document.getElementById('message');
const sendBtn = document.getElementById('send-btn');
const clearBtn = document.getElementById('clear-btn');
const chatHistory = document.getElementById('chat-history');
const toolCards = document.getElementById('tool-cards');

let conversationMessages = [];
let currentAssistantDiv = null;
let currentRawText = '';
let isStreaming = false;

sendBtn.addEventListener('click', sendMessage);
clearBtn.addEventListener('click', clearChat);
messageInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        sendMessage();
    }
});

function escapeHtml(str) {
    const d = document.createElement('div');
    d.textContent = str;
    return d.innerHTML;
}

function appendMsg(text, cls) {
    const div = document.createElement('div');
    div.className = 'msg ' + cls;
    div.textContent = text;
    chatHistory.appendChild(div);
    chatHistory.scrollTop = chatHistory.scrollHeight;
    return div;
}

function createAssistantBubble() {
    const div = document.createElement('div');
    div.className = 'msg agent';
    chatHistory.appendChild(div);
    return div;
}

function addToolCard(id, fname) {
    const card = document.createElement('div');
    card.className = 'tool-card';
    card.id = 'tc-' + id;
    card.innerHTML = `
        <div class="tool-card-header">
            <span class="tool-fname">${escapeHtml(fname)}</span>
            <span class="tool-status calling">调用中...</span>
        </div>
        <div class="tool-card-body"></div>
    `;
    toolCards.appendChild(card);
    return card;
}

function updateToolCard(id, preview, isError) {
    const card = document.getElementById('tc-' + id);
    if (!card) return;
    const status = card.querySelector('.tool-status');
    status.textContent = isError ? '失败' : '已返回';
    status.className = 'tool-status ' + (isError ? 'error' : 'done');
    const body = card.querySelector('.tool-card-body');
    body.textContent = preview;
}

function clearChat() {
    chatHistory.innerHTML = '';
    toolCards.innerHTML = '';
    conversationMessages = [];
    currentAssistantDiv = null;
    currentRawText = '';
}

async function sendMessage() {
    const text = messageInput.value.trim();
    if (!text || isStreaming) return;

    appendMsg(text, 'user');
    messageInput.value = '';
    isStreaming = true;
    sendBtn.disabled = true;

    conversationMessages.push({ role: 'user', content: text });

    currentAssistantDiv = createAssistantBubble();
    currentRawText = '';

    try {
        const resp = await fetch('/v3/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ messages: conversationMessages }),
        });

        if (!resp.ok) {
            currentAssistantDiv.textContent = '请求失败: ' + resp.status;
            isStreaming = false;
            sendBtn.disabled = false;
            return;
        }

        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';

        while (true) {
            const { done, value } = await reader.read();
            if (done) break;

            buffer += decoder.decode(value, { stream: true });
            const lines = buffer.split('\n');
            buffer = lines.pop();  // keep incomplete line

            for (const line of lines) {
                if (!line.startsWith('data: ')) continue;
                const payload = line.slice(6);
                if (!payload) continue;

                let event;
                try {
                    event = JSON.parse(payload);
                } catch {
                    continue;
                }

                handleEvent(event);
            }
        }

        // Process any remaining buffer
        if (buffer.startsWith('data: ')) {
            try {
                handleEvent(JSON.parse(buffer.slice(6)));
            } catch {}
        }

        // Final markdown render
        if (currentRawText && typeof marked !== 'undefined') {
            currentAssistantDiv.innerHTML = marked.parse(currentRawText);
        }

        if (currentRawText) {
            conversationMessages.push({ role: 'assistant', content: currentRawText });
        }
    } catch (err) {
        currentAssistantDiv.textContent = '连接错误: ' + err.message;
    }

    chatHistory.scrollTop = chatHistory.scrollHeight;
    isStreaming = false;
    sendBtn.disabled = false;
}

function handleEvent(event) {
    switch (event.type) {
        case 'text':
            currentRawText += event.content;
            if (typeof marked !== 'undefined') {
                currentAssistantDiv.innerHTML = marked.parse(currentRawText);
            } else {
                currentAssistantDiv.textContent = currentRawText;
            }
            chatHistory.scrollTop = chatHistory.scrollHeight;
            break;

        case 'tool_call':
            addToolCard(event.id, event.input.fname);
            break;

        case 'tool_result':
            updateToolCard(event.id, event.preview, event.preview.startsWith('ERROR'));
            break;

        case 'done':
            break;
    }
}
