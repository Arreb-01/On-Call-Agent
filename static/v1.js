const queryInput = document.getElementById('query');
const searchBtn = document.getElementById('search-btn');
const resultsDiv = document.getElementById('results');

searchBtn.addEventListener('click', doSearch);
queryInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') doSearch();
});

async function doSearch() {
    const q = queryInput.value.trim();
    if (!q) return;
    resultsDiv.innerHTML = '<p>搜索中...</p>';

    try {
        const resp = await fetch(`/v1/search?q=${encodeURIComponent(q)}`);
        const data = await resp.json();
        renderResults(data.results);
    } catch (err) {
        resultsDiv.innerHTML = '<p style="color:red;">搜索失败: ' + err.message + '</p>';
    }
}

function renderResults(results) {
    if (!results.length) {
        resultsDiv.innerHTML = '<p>暂无结果</p>';
        return;
    }
    resultsDiv.innerHTML = results.map(r => `
        <div class="result-item">
            <h3><a href="/sop/${encodeURIComponent(r.id)}" target="_blank">${escapeHtml(r.title)}</a></h3>
            <p>${escapeHtml(r.snippet || '')}</p>
            <div class="score">ID: ${escapeHtml(r.id)} | 相关度: ${r.score}</div>
        </div>
    `).join('');
}

function escapeHtml(str) {
    const d = document.createElement('div');
    d.textContent = str;
    return d.innerHTML;
}
