/* ==============================================================================
   Kabutan News Aggregator - Frontend Logic (app.js)
   ============================================================================== */

document.addEventListener('DOMContentLoaded', () => {
    // DOM Elements
    const timelineContainer = document.getElementById('news-timeline');
    const searchInput = document.getElementById('search-input');
    const clearSearchBtn = document.getElementById('clear-search');
    const tabButtons = document.querySelectorAll('.tab-btn');
    const lastSyncTimeEl = document.getElementById('last-sync-time');
    const loadingOverlay = document.getElementById('loading-overlay');
    const errorContainer = document.getElementById('error-container');
    const emptyContainer = document.getElementById('empty-container');
    const retryBtn = document.getElementById('retry-btn');
    
    // Mobile modal elements (hidden/unused on GitHub Pages)
    const mobileBtn = document.getElementById('mobile-btn');
    const mobileModal = document.getElementById('mobile-modal');
    const closeModal = document.getElementById('close-modal');
    const qrCodeImg = document.getElementById('qr-code-img');
    const mobileUrlInput = document.getElementById('mobile-url-input');
    const copyUrlBtn = document.getElementById('copy-url-btn');

    // Hide mobile button as GitHub Pages has a fixed public URL
    if (mobileBtn) {
        mobileBtn.style.display = 'none';
    }

    // App State
    let newsData = { last_updated: "", news_list: [] };
    let currentFilter = 'all'; // 'all', 'morning', 'digest'
    let searchQuery = '';
    let lastLoadedSyncTime = '';

    // Initialize application
    function init() {
        loadData();
        setupEventListeners();
        
        // Start automatic polling every 60 seconds
        setInterval(pollData, 60000);
    }

    // Load data from local JSON database
    async function loadData() {
        showLoading(true);
        showError(false);
        
        try {
            // Read direct from news_data.json (relative path)
            const response = await fetch(`news_data.json?t=${Date.now()}`);
            if (!response.ok) {
                throw new Error(`HTTP error! status: ${response.status}`);
            }
            const data = await response.json();
            
            newsData = data;
            lastLoadedSyncTime = data.last_updated;
            
            // Format and display sync time
            updateSyncTime(data.last_updated);
            
            // Render UI
            renderDashboard();
        } catch (error) {
            console.error("Failed to load news data:", error);
            showError(true);
        } finally {
            showLoading(false);
        }
    }

    // Silent background poll to check for updates
    async function pollData() {
        try {
            const response = await fetch(`news_data.json?t=${Date.now()}`);
            if (!response.ok) return;
            
            const data = await response.json();
            if (data.last_updated !== lastLoadedSyncTime) {
                console.log("New data version detected. Updating UI...");
                newsData = data;
                lastLoadedSyncTime = data.last_updated;
                updateSyncTime(data.last_updated);
                renderDashboard();
            }
        } catch (error) {
            console.warn("Background polling failed:", error);
        }
    }

    // Helper to format ISO timestamp
    function updateSyncTime(isoString) {
        if (!isoString) {
            lastSyncTimeEl.textContent = "-";
            return;
        }
        try {
            const date = new Date(isoString);
            const hours = String(date.getHours()).padStart(2, '0');
            const minutes = String(date.getMinutes()).padStart(2, '0');
            const seconds = String(date.getSeconds()).padStart(2, '0');
            lastSyncTimeEl.textContent = `${date.getFullYear()}/${date.getMonth()+1}/${date.getDate()} ${hours}:${minutes}:${seconds}`;
        } catch (e) {
            lastSyncTimeEl.textContent = isoString;
        }
    }

    // Render the list of article groups and their stock cards
    function renderDashboard() {
        timelineContainer.innerHTML = '';
        
        let hasVisibleItems = false;
        
        const filteredNewsList = newsData.news_list.filter(news => {
            if (currentFilter === 'all') return true;
            return news.type === currentFilter;
        });

        filteredNewsList.forEach(news => {
            // Filter stocks based on search query
            const filteredStocks = news.stocks.filter(stock => {
                if (!searchQuery) return true;
                
                const q = searchQuery.toLowerCase();
                return (
                    stock.code.toLowerCase().includes(q) ||
                    stock.name.toLowerCase().includes(q) ||
                    stock.category.toLowerCase().includes(q) ||
                    stock.content.toLowerCase().includes(q)
                );
            });

            if (filteredStocks.length === 0) return; // Skip empty groups after search
            
            hasVisibleItems = true;

            // Create Article Group container
            const articleGroup = document.createElement('article');
            articleGroup.className = 'article-group';

            // Article Header
            const header = document.createElement('div');
            header.className = 'article-header';
            
            const titleContainer = document.createElement('div');
            titleContainer.className = 'flex items-baseline flex-wrap';
            
            const title = document.createElement('h2');
            title.className = 'article-title inline-block';
            title.textContent = news.title;
            titleContainer.appendChild(title);

            // Add original article link if available
            if (news.url) {
                const sourceLink = document.createElement('a');
                sourceLink.className = 'source-link';
                sourceLink.href = news.url;
                sourceLink.target = '_blank';
                sourceLink.rel = 'noopener noreferrer';
                sourceLink.textContent = '元記事を見る';
                titleContainer.appendChild(sourceLink);
            }

            const date = document.createElement('span');
            date.className = 'article-date';
            date.textContent = formatDateJapanese(news.date);

            header.appendChild(titleContainer);
            header.appendChild(date);
            articleGroup.appendChild(header);

            // Add lead text (full citation intro) if available
            if (news.lead_text) {
                const leadDiv = document.createElement('div');
                leadDiv.className = 'article-lead';
                leadDiv.textContent = news.lead_text;
                articleGroup.appendChild(leadDiv);
            }

            // Stocks Grid
            const grid = document.createElement('div');
            grid.className = 'stocks-grid';

            filteredStocks.forEach(stock => {
                const card = createStockCard(stock);
                grid.appendChild(card);
            });

            articleGroup.appendChild(grid);
            timelineContainer.appendChild(articleGroup);
        });

        showEmpty(!hasVisibleItems);
    }

    // Helper to determine CSS class for category badges
    function getCategoryClass(category) {
        const cat = category.toLowerCase();
        if (cat.includes('好材料') || cat.includes('好決算') || cat.includes('上方修正') || 
            cat.includes('最高益') || cat.includes('増益') || cat.includes('引き上げ') || 
            cat.includes('急騰') || cat.includes('ストップ高') || cat.includes('上昇')) {
            return 'positive';
        }
        if (cat.includes('悪材料') || cat.includes('不調') || cat.includes('下方修正') || 
            cat.includes('減益') || cat.includes('赤字') || cat.includes('下落') || 
            cat.includes('急落') || cat.includes('ストップ安')) {
            return 'negative';
        }
        return 'neutral';
    }

    // Create DOM element for a single stock card
    function createStockCard(stock) {
        const card = document.createElement('div');
        card.className = 'stock-card';

        // Header
        const header = document.createElement('div');
        header.className = 'stock-card-header';

        const info = document.createElement('div');
        info.className = 'stock-info';
        
        const codeMarket = document.createElement('span');
        codeMarket.className = 'stock-code-market';
        codeMarket.textContent = `${stock.code} ${stock.market ? `· ${stock.market}` : ''}`;
        
        const name = document.createElement('h3');
        name.className = 'stock-name';
        name.textContent = stock.name;
        
        info.appendChild(codeMarket);
        info.appendChild(name);
        header.appendChild(info);

        // Meta (Stars & Category)
        const meta = document.createElement('div');
        meta.className = 'stock-meta';

        if (stock.stars) {
            const stars = document.createElement('span');
            stars.className = 'stars-badge';
            stars.textContent = stock.stars;
            meta.appendChild(stars);
        }

        if (stock.category) {
            const categoryBadge = document.createElement('span');
            const catClass = getCategoryClass(stock.category);
            categoryBadge.className = `category-badge ${catClass}`;
            categoryBadge.textContent = stock.category;
            meta.appendChild(categoryBadge);
        }

        header.appendChild(meta);
        card.appendChild(header);

        // Body
        const body = document.createElement('div');
        body.className = 'stock-card-body';

        const content = document.createElement('p');
        content.className = 'stock-content';
        content.textContent = stock.content;

        body.appendChild(content);
        card.appendChild(body);

        // Footer (Kabutan Link)
        const footer = document.createElement('div');
        footer.className = 'stock-card-footer';

        const link = document.createElement('a');
        link.className = 'kabutan-link';
        link.href = `https://kabutan.jp/stock/?code=${stock.code}`;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        link.textContent = '株探で見る';

        footer.appendChild(link);
        card.appendChild(footer);

        return card;
    }

    // Helper to format ISO date string into friendly Japanese
    function formatDateJapanese(isoString) {
        if (!isoString) return "";
        try {
            const date = new Date(isoString);
            return `${date.getFullYear()}年${date.getMonth()+1}月${date.getDate()}日 ${(date.getHours() === 0 && date.getMinutes() === 0) ? "" : `${String(date.getHours()).padStart(2, '0')}時${String(date.getMinutes()).padStart(2, '0')}分`}`;
        } catch (e) {
            return isoString;
        }
    }

    // Setup event handlers for search, filters, and mobile modal
    function setupEventListeners() {
        // Search Input
        searchInput.addEventListener('input', (e) => {
            searchQuery = e.target.value;
            toggleClearSearchButton();
            renderDashboard();
        });

        // Clear Search Button
        clearSearchBtn.addEventListener('click', () => {
            searchInput.value = '';
            searchQuery = '';
            toggleClearSearchButton();
            renderDashboard();
            searchInput.focus();
        });

        // Tab Buttons
        tabButtons.forEach(btn => {
            btn.addEventListener('click', (e) => {
                tabButtons.forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                
                currentFilter = btn.dataset.filter;
                renderDashboard();
            });
        });

        // Retry Button on error
        retryBtn.addEventListener('click', loadData);

        // Fallback checks for mobile modal elements (mostly unused in pages, prevents runtime reference crashes)
        if (mobileBtn && mobileModal && closeModal && copyUrlBtn && mobileUrlInput && qrCodeImg) {
            mobileBtn.addEventListener('click', () => {
                const mobileUrl = window.location.href;
                mobileUrlInput.value = mobileUrl;
                const qrCodeUrl = `https://api.qrserver.com/v1/create-qr-code/?size=160x160&data=${encodeURIComponent(mobileUrl)}`;
                qrCodeImg.src = qrCodeUrl;
                mobileModal.classList.remove('hidden');
            });

            closeModal.addEventListener('click', () => {
                mobileModal.classList.add('hidden');
            });

            window.addEventListener('click', (e) => {
                if (e.target === mobileModal) {
                    mobileModal.classList.add('hidden');
                }
            });

            copyUrlBtn.addEventListener('click', () => {
                mobileUrlInput.select();
                mobileUrlInput.setSelectionRange(0, 99999);
                try {
                    navigator.clipboard.writeText(mobileUrlInput.value);
                    const originalText = copyUrlBtn.textContent;
                    copyUrlBtn.textContent = 'コピー済';
                    copyUrlBtn.style.backgroundColor = '#10b981';
                    setTimeout(() => {
                        copyUrlBtn.textContent = originalText;
                        copyUrlBtn.style.backgroundColor = '';
                    }, 2000);
                } catch (err) {
                    console.error('Failed to copy text: ', err);
                }
            });
        }
    }

    function toggleClearSearchButton() {
        if (searchQuery) {
            clearSearchBtn.style.display = 'block';
        } else {
            clearSearchBtn.style.display = 'none';
        }
    }

    // View state controllers
    function showLoading(show) {
        if (show) {
            loadingOverlay.classList.remove('hidden');
        } else {
            loadingOverlay.classList.add('hidden');
        }
    }

    function showError(show) {
        if (show) {
            errorContainer.classList.remove('hidden');
            timelineContainer.classList.add('hidden');
        } else {
            errorContainer.classList.add('hidden');
            timelineContainer.classList.remove('hidden');
        }
    }

    function showEmpty(show) {
        if (show) {
            emptyContainer.classList.remove('hidden');
        } else {
            emptyContainer.classList.add('hidden');
        }
    }

    init();
});
