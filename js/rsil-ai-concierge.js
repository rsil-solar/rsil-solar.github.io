/**
 * 紅盾國際 (rsil.tw) - AI 太陽能顧問浮動客服 Widget
 * 1. Shadow DOM 樣式完全隔離，不影響主站 CSS。
 * 2. 支援雙模式：設定 window.RSIL_AI_CONFIG.workerUrl 時呼叫 Cloudflare Worker；否則使用內建紅盾即時知識庫與坪數試算引擎。
 * 3. 嚴格遵守紅盾準則：依經濟部 GL001913 費率與 2.5 坪/kWp（550W）試算，並註明實際容量與收益以現場勘查為準。
 */
(function () {
  'use strict';

  if (window.__RSIL_AI_WIDGET_LOADED__) return;
  window.__RSIL_AI_WIDGET_LOADED__ = true;

  const cfg = window.RSIL_AI_CONFIG || {};
  const WORKER_URL = (cfg.workerUrl || '').replace(/\/+$/, '');

  const CHIPS = [
    { label: '屋頂出租要出錢嗎？', query: '屋頂出租裝太陽能真的不用出錢嗎？' },
    { label: '100坪能賺多少？', query: '我家屋頂大約 100 坪，可以裝多少容量、一年大概有多少收益？' },
    { label: '裝太陽能會漏水嗎？', query: '廠房或鐵皮屋頂裝太陽能會不會漏水？' },
    { label: '115年收購費率', query: '現在台電 115 年最新的太陽能收購費率是多少？' },
    { label: '預約免費勘查', query: '我想預約紅盾免費現場勘查，該怎麼聯繫？' }
  ];

  function getFitRate(kwp) {
    if (kwp < 10) return 5.6279;
    if (kwp < 20) return 5.3819;
    if (kwp < 50) return 4.2505;
    if (kwp < 100) return 4.0459;
    if (kwp < 500) return 3.7152;
    return 3.6236;
  }

  function localReply(text) {
    const q = (text || '').trim();
    const low = q.toLowerCase();

    const pingMatch = q.match(/(\d{2,4})\s*坪/);
    if (pingMatch) {
      const ping = parseInt(pingMatch[1], 10);
      if (ping >= 10 && ping <= 10000) {
        const kwp = Math.round((ping / 2.5) * 10) / 10;
        const panels = Math.round((kwp * 1000) / 550);
        const annualKwh = Math.round(kwp * 3.30 * 365);
        const rate = getFitRate(kwp);
        const gross = Math.round((annualKwh * rate) / 1000) * 1000;
        const rent = Math.round((gross * 0.10) / 1000) * 1000;
        return (
          `先算清楚自家屋頂的發電潛力，確實是評估前最務實的一步。以您提到的約 ${ping.toLocaleString()} 坪（中部平均日照基準）先幫您抓個參考方向：\n` +
          `• 預估可建置容量：約 ${kwp} kWp（約 ${panels.toLocaleString()} 片 550W 模組）\n` +
          `• 預估年發電量：約 ${annualKwh.toLocaleString()} 度\n` +
          `• 適用經濟部 115 年度費率（GL001913）：${rate.toFixed(4)} 元/度\n` +
          `• 自建賣電預估年收入：約 NT$ ${gross.toLocaleString()} / 年\n` +
          `• 屋頂出租（免出資，按 10% 估算）預估年租金：約 NT$ ${rent.toLocaleString()} / 年\n\n` +
          `※ 實際建置容量與收益仍須以現場勘查（屋頂結構、遮蔭、台電併網條件）為準。請問您的屋頂是在哪個縣市、屬於鐵皮浪板還是水泥平屋頂呢？`
        );
      }
    }

    if (/漏水|防水|鐵皮|浪板|破壞|颱風|地震/.test(q)) {
      return (
        '完全理解您的顧慮，屋頂會不會漏水是每位屋主與廠房老闆最在意、也最該嚴格把關的事。\n\n' +
        '正規施工其實能保護屋頂：\n' +
        '• 鐵皮浪板屋頂會使用「專用夾具」免鑽孔鎖固；RC 水泥屋頂則以化學錨栓搭配多層專業防水封膠處理。\n' +
        '• 太陽能板能幫屋頂遮陽擋雨，室內通常可降溫 3–5°C，也能延緩鐵皮鏽蝕與防水層老化。\n' +
        '• 紅盾案場皆符合抗風抗震規範並投保產險，搭配自動化即時監控與定時維運。\n\n' +
        '請問您目前想評估的是鐵皮廠房還是住家水泥屋頂呢？'
      );
    }

    if (/出錢|免費|成本|價格|多少錢|租|分潤/.test(q)) {
      return (
        '在決定前先把出資與分潤方式釐清，評估起來才踏實。紅盾提供兩種合作方式供您選擇：\n\n' +
        '1. 【屋頂出租（免出資）】：從勘查、申請、建置、保險到 20 年維運皆由合作團隊全額負擔，屋主零出資即可領取長期穩定租金並享有屋頂降溫。\n' +
        '2. 【自建賣電（全額自營）】：享有台電 20 年保證收購完整售電收益，實際造價須依屋頂結構與現場勘查報價。\n\n' +
        '如果您方便告訴我屋頂大約「幾坪」（例如 150 坪），小茜可以馬上幫您先算個參考數字。'
      );
    }

    if (/費率|台電|一度|價格|收購|gl001913|115/.test(low)) {
      return (
        '您問到很關鍵的基準，台電收購費率確實會直接影響未來 20 年的收益。\n\n' +
        '依據經濟部 115 年度再生能源電能躉購費率（GL001913）屋頂型上限費率：\n' +
        '• 1–10 kWp：5.6279 元/度\n' +
        '• 10–20 kWp：5.3819 元/度\n' +
        '• 20–50 kWp：4.2505 元/度\n' +
        '• 50–100 kWp：4.0459 元/度\n' +
        '• 100–500 kWp：3.7152 元/度\n' +
        '• 500 kWp 以上：3.6236 元/度\n\n' +
        '實際核定費率以台電併網審查及完工期別為準。您目前屋頂大約幾坪呢？我可以幫您對照一下級距。'
      );
    }

    if (/聯絡|聯繫|預約|勘查|電話|line|地址|台中|苗栗|彰化|桃園/.test(low)) {
      return (
        '謝謝您願意給我們服務的機會，先安排現場勘查是最準確、也最省時間的做法。\n\n' +
        '您可以透過以下方式聯繫紅盾：\n' +
        '• 電話：+886-04-2292-9987\n' +
        '• LINE 官方：@365irmkh\n' +
        '• Email：rsil.tw@gmail.com\n' +
        '• 地址：台中市西屯區河南路二段 40-8 號 8 樓之 12\n\n' +
        '也可以直接點下方「預約免費勘查 →」留下電話或 LINE，我們會盡快與您聯繫。'
      );
    }

    if (/賺多少|收益|發電|容量|試算|幾度/.test(q)) {
      return (
        '了解自家屋頂能帶來多少實質收益，確實是評估太陽能最重要的第一關。\n\n' +
        '這主要取決於「可用坪數（約 2.5 坪 = 1 kWp，使用 550W 模組）」、「所在縣市日照」與「經濟部 115 年度躉購費率」。\n\n' +
        '您可以直接告訴我您的屋頂大約「幾坪」（例如 200 坪），或點下方「前往 30 秒試算 →」拉動滑桿看即時估算，實際容量與收益仍以現場勘查為準。'
      );
    }

    return (
      '謝謝您的提問，評估屋頂太陽能確實有許多細節需要確認，小茜很樂意一步步為您說明。\n\n' +
      '您可以直接告訴我：\n' +
      '• 您的屋頂大約幾坪、在哪個縣市（我幫您先試算容量與收益）\n' +
      '• 想了解免出資屋頂出租 vs 自建賣電\n' +
      '• 防水隔熱與防颱施工做法\n\n' +
      '※ 實際建置容量與收益須以現場勘查為準。'
    );
  }

  const host = document.createElement('div');
  host.id = 'rsil-ai-concierge-host';
  document.body.appendChild(host);

  const shadow = host.attachShadow({ mode: 'open' });
  shadow.innerHTML = `
    <style>
      :host { all: initial; font-family: 'Noto Sans TC', -apple-system, BlinkMacSystemFont, sans-serif; }
      .fab {
        position: fixed; right: 22px; bottom: 22px; z-index: 99999;
        display: flex; align-items: center; gap: 12px;
        background: linear-gradient(135deg, #1d2024 0%, #292f36 100%);
        color: #fff; border: 1.5px solid rgba(87, 203, 204, 0.7);
        border-radius: 999px; padding: 6px 20px 6px 6px; cursor: pointer;
        box-shadow: 0 12px 30px rgba(0, 0, 0, 0.45);
        font-size: 14.5px; font-weight: 600; letter-spacing: 0.04em;
        transition: transform 0.2s ease, box-shadow 0.2s ease;
      }
      .fab:hover { transform: translateY(-2px); box-shadow: 0 16px 36px rgba(87, 203, 204, 0.28); }
      .fab-avatar-wrap { position: relative; width: 84px; height: 84px; flex-shrink: 0; }
      .fab-avatar {
        width: 84px; height: 84px; border-radius: 50%; object-fit: cover;
        object-position: center 20%;
        border: 2.5px solid rgba(255, 255, 255, 0.95); display: block;
      }
      .fab-dot {
        position: absolute; right: 3px; bottom: 3px;
        width: 14px; height: 14px; border-radius: 50%; background: #34d399;
        border: 2.5px solid #1d2024; box-shadow: 0 0 6px #34d399;
      }
      .header-left { display: flex; align-items: center; gap: 13px; }
      .header-avatar {
        width: 68px; height: 68px; border-radius: 50%; object-fit: cover;
        object-position: center 20%;
        border: 2.5px solid rgba(255, 255, 255, 0.92); flex-shrink: 0;
      }
      .typing-bubble {
        align-self: flex-start; display: inline-flex; align-items: center; gap: 8px;
        padding: 11px 15px; background: #292f36;
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 14px; border-bottom-left-radius: 4px;
      }
      .typing-dots { display: inline-flex; align-items: center; gap: 5px; }
      .typing-dots span {
        width: 7px; height: 7px; border-radius: 50%; background: #57cbcc;
        animation: rsil-typing 1.2s ease-in-out infinite;
      }
      .typing-dots span:nth-child(2) { animation-delay: 0.18s; }
      .typing-dots span:nth-child(3) { animation-delay: 0.36s; }
      @keyframes rsil-typing {
        0%, 60%, 100% { opacity: 0.35; transform: translateY(0); }
        30% { opacity: 1; transform: translateY(-4px); }
      }
      .panel {
        position: fixed; right: 22px; bottom: 78px; z-index: 99999;
        width: min(370px, calc(100vw - 28px)); height: min(530px, calc(100vh - 110px));
        background: #1d2024; color: #f3f5f7;
        border: 1px solid rgba(87, 203, 204, 0.35); border-radius: 14px;
        box-shadow: 0 20px 50px rgba(0, 0, 0, 0.6);
        display: none; flex-direction: column; overflow: hidden;
      }
      .panel.open { display: flex; }
      .header {
        background: #292f36; padding: 14px 16px;
        border-bottom: 1px solid rgba(255, 255, 255, 0.08);
        display: flex; justify-content: space-between; align-items: center;
      }
      .title { font-size: 15px; font-weight: 700; color: #fff; }
      .subtitle { font-size: 11px; color: #57cbcc; margin-top: 2px; }
      .close-btn {
        background: transparent; border: none; color: rgba(255,255,255,0.7);
        font-size: 20px; line-height: 1; cursor: pointer; padding: 4px;
      }
      .close-btn:hover { color: #fff; }
      .messages {
        flex: 1; overflow-y: auto; padding: 14px; display: flex; flex-direction: column; gap: 10px;
      }
      .msg {
        max-width: 86%; padding: 10px 13px; border-radius: 12px;
        font-size: 13.5px; line-height: 1.6; white-space: pre-wrap; word-break: break-word;
      }
      .msg.bot {
        align-self: flex-start; background: #292f36; color: #e9edf2;
        border: 1px solid rgba(255, 255, 255, 0.08);
      }
      .msg.user {
        align-self: flex-end; background: #57cbcc; color: #1d2024; font-weight: 500;
      }
      .chips {
        padding: 8px 12px; display: flex; flex-wrap: wrap; gap: 6px;
        border-top: 1px solid rgba(255, 255, 255, 0.06); background: #22262b;
      }
      .chip {
        background: transparent; color: #57cbcc; border: 1px solid rgba(87, 203, 204, 0.4);
        border-radius: 999px; padding: 4px 10px; font-size: 12px; cursor: pointer;
      }
      .chip:hover { background: rgba(87, 203, 204, 0.16); }
      .actions {
        padding: 6px 12px; display: flex; gap: 8px; background: #22262b;
      }
      .action-link {
        flex: 1; text-align: center; font-size: 12px; padding: 6px 8px;
        border-radius: 6px; border: 1px solid rgba(255,255,255,0.18);
        color: #fff; background: #292f36; cursor: pointer; text-decoration: none;
      }
      .action-link:hover { border-color: #57cbcc; color: #57cbcc; }
      .input-row {
        display: flex; gap: 8px; padding: 10px 12px; background: #292f36;
        border-top: 1px solid rgba(255, 255, 255, 0.08);
      }
      .input-row input {
        flex: 1; background: #1d2024; color: #fff; border: 1px solid rgba(255,255,255,0.18);
        border-radius: 8px; padding: 8px 11px; font-size: 13.5px; outline: none;
      }
      .input-row input:focus { border-color: #57cbcc; }
      .input-row button {
        background: #57cbcc; color: #1d2024; border: none; border-radius: 8px;
        padding: 0 14px; font-size: 13.5px; font-weight: 700; cursor: pointer;
      }
    </style>
    <button class="fab" id="rsil-fab" type="button" aria-label="開啟紅盾太陽能顧問小茜">
      <span class="fab-avatar-wrap">
        <img class="fab-avatar" src="https://rsil.tw/images/ai-advisor.jpg" alt="紅盾太陽能顧問小茜" />
        <span class="fab-dot"></span>
      </span>
      <span>太陽能顧問 小茜</span>
    </button>
    <div class="panel" id="rsil-panel" role="dialog" aria-label="紅盾太陽能顧問小茜">
      <div class="header">
        <div class="header-left">
          <img class="header-avatar" src="https://rsil.tw/images/ai-advisor.jpg" alt="紅盾太陽能顧問小茜" />
          <div>
            <div class="title">紅盾太陽能顧問 小茜</div>
            <div class="subtitle">${WORKER_URL ? '即時在線諮詢 · 經濟部 GL001913' : '24H 智慧試算與常見問題解答'}</div>
          </div>
        </div>
        <button class="close-btn" id="rsil-close" type="button" aria-label="關閉">×</button>
      </div>
      <div class="messages" id="rsil-messages"></div>
      <div class="chips" id="rsil-chips"></div>
      <div class="actions">
        <button class="action-link" id="rsil-go-calc" type="button">前往 30 秒試算 →</button>
        <button class="action-link" id="rsil-go-contact" type="button">預約免費勘查 →</button>
      </div>
      <form class="input-row" id="rsil-form">
        <input type="text" id="rsil-input" placeholder="輸入屋頂坪數（如 120坪）或任何問題..." autocomplete="off" />
        <button type="submit">送出</button>
      </form>
    </div>
  `;

  const fab = shadow.getElementById('rsil-fab');
  const panel = shadow.getElementById('rsil-panel');
  const closeBtn = shadow.getElementById('rsil-close');
  const messagesEl = shadow.getElementById('rsil-messages');
  const chipsEl = shadow.getElementById('rsil-chips');
  const formEl = shadow.getElementById('rsil-form');
  const inputEl = shadow.getElementById('rsil-input');

  function addMessage(role, text) {
    const div = document.createElement('div');
    div.className = 'msg ' + role;
    div.textContent = text;
    messagesEl.appendChild(div);
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  addMessage(
    'bot',
    '您好，我是紅盾太陽能顧問小茜，請問有什麼可以幫到您的?'
  );

  CHIPS.forEach(function (c) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'chip';
    btn.textContent = c.label;
    btn.addEventListener('click', function () {
      sendQuery(c.query);
    });
    chipsEl.appendChild(btn);
  });

  function showTyping() {
    const wrap = document.createElement('div');
    wrap.className = 'typing-bubble';
    wrap.innerHTML = '<div class="typing-dots"><span></span><span></span><span></span></div>';
    messagesEl.appendChild(wrap);
    messagesEl.scrollTop = messagesEl.scrollHeight;
    return wrap;
  }

  async function sendQuery(query) {
    const clean = (query || '').trim();
    if (!clean) return;
    addMessage('user', clean);
    const typingEl = showTyping();

    if (WORKER_URL) {
      try {
        const res = await fetch(WORKER_URL + '/chat', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ message: clean, lang: 'zh-TW' })
        });
        if (res.ok) {
          const data = await res.json();
          if (data && data.reply) {
            typingEl.remove();
            addMessage('bot', data.reply);
            return;
          }
        }
      } catch (_) {}
    }

    setTimeout(function () {
      typingEl.remove();
      addMessage('bot', localReply(clean));
    }, 550);
  }

  fab.addEventListener('click', function () {
    panel.classList.toggle('open');
    if (panel.classList.contains('open')) inputEl.focus();
  });
  closeBtn.addEventListener('click', function () {
    panel.classList.remove('open');
  });
  formEl.addEventListener('submit', function (e) {
    e.preventDefault();
    const val = inputEl.value;
    inputEl.value = '';
    sendQuery(val);
  });

  function scrollToSection(id) {
    panel.classList.remove('open');
    const el = document.querySelector(id);
    if (el) el.scrollIntoView({ behavior: 'smooth' });
  }
  shadow.getElementById('rsil-go-calc').addEventListener('click', function () {
    scrollToSection('#calculator');
  });
  shadow.getElementById('rsil-go-contact').addEventListener('click', function () {
    scrollToSection('#contact');
  });
})();
