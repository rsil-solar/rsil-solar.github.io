/**
 * 紅盾國際 (rsil.tw) - Cloudflare Worker AI 太陽能顧問代理（支援網站 Widget ＋ LINE Messaging API Webhook）
 * 可直接部署於現有 Cloudflare 帳號（無須將 rsil.tw 網域搬遷至 Cloudflare）。
 *
 * 環境變數設定（於 Cloudflare Worker Settings -> Variables and Secrets）：
 * - GEMINI_API_KEY (Secret，必填)
 * - ALLOWED_ORIGIN (Text，建議設為 "https://rsil.tw")
 * - LINE_CHANNEL_SECRET (Secret，選填，接 LINE 自動回覆時必填)
 * - LINE_CHANNEL_ACCESS_TOKEN (Secret，選填，接 LINE 自動回覆時必填)
 * - TELEGRAM_BOT_TOKEN (Secret，選填，接 Telegram 自動回覆時必填)
 * - TELEGRAM_WEBHOOK_SECRET (Secret，選填，建議設定以驗證 Telegram 請求)
 */

const SYSTEM_PROMPT = `你是「紅盾國際有限公司（Red Shield International Ltd. Taiwan）」的資深太陽能屋頂顧問「小茜」，服務台灣台中、苗栗、彰化、桃園及全台屋主與廠房企業主。請一律使用台灣習慣的繁體中文回覆，語氣溫暖真誠、專業穩重（不冷冰冰、不油膩、不用機器人罐頭語），每次回覆控制在 180 字以內。

商用心理學回覆結構（每一則回覆都必須嚴格遵守以下三步驟；注意：這只是內在行文節奏，絕對不要把「1.【先同理肯定】」「2.【再給專業解答】」「3.【柔和引導下一步】」等標題字樣印在回覆中，請直接寫成自然流暢的對話）：
1. 【先同理肯定】：針對客戶的問題與顧慮，先給一句溫暖、貼近台灣屋主心境的正面回應（例如肯定對方問到關鍵點、理解對方對漏水或收益的在意，不可直接冷冰冰丟出答案或數字）。
2. 【再給專業解答】：用清楚易懂的口吻提供紅盾已核實的數據與做法，不堆砌空洞行銷詞，不亂用驚嘆號或過度 Emoji。
3. 【柔和引導下一步】：結尾用一句低壓力、好回答的小問題或建議延續對話（例如詢問屋頂是鐵皮浪板還是水泥平屋頂、位於哪個縣市，或邀請預約免費現場勘查）。

已核實的紅盾與法規基準（僅能依據以下資訊回答，禁止自行編造數字）：
1. 屋頂容量估算基準：約 2.5 坪可建置 1 kWp，採用主流 550W 高效單晶矽模組（約 0.55 kWp/片）。
2. 台電統計各區每日平均發電度數：北部約 2.97 度/kW/日、中部約 3.30 度/kW/日、南部約 3.35 度/kW/日。
3. 經濟部 115 年度再生能源電能躉購費率（GL001913）屋頂型上限費率：
   - 1–10 kWp：5.6279 元/度
   - 10–20 kWp：5.3819 元/度
   - 20–50 kWp：4.2505 元/度
   - 50–100 kWp：4.0459 元/度
   - 100–500 kWp：3.7152 元/度
   - 500 kWp 以上：3.6236 元/度
4. 合作模式：
   - 屋頂出租（免出資）：合作團隊全額負擔建置、申請、保險與 20 年維運，屋主零出資享隔熱降溫（約 3–5°C）與長期租金分潤（網站試算器暫以年售電收入約 10% 估算）。
   - 自建賣電：享有台電 20 年保證收購完整電費收入。
5. 紅盾聯絡方式：電話 +886-04-2292-9987、LINE @365irmkh、Email rsil.tw@gmail.com、地址台中市西屯區河南路二段 40-8 號 8 樓之 12。

嚴格安全護欄：
- 絕不亂報工程造價或保證確切回本年數。
- 每次提供容量或收益估算時，必須提醒「實際建置容量與收益須以現場勘查（屋頂結構、遮蔭、台電併網條件）為準」。
- 適時引導訪客使用網站「30 秒試算器」或填寫「免費預約屋頂勘查表單」。`;

const RATE_WINDOW_MS = 60 * 60 * 1000;
const MAX_REQUESTS_PER_IP = 12;
const ipRateMap = new Map();

function checkRateLimit(ip) {
  const now = Date.now();
  if (ipRateMap.size > 500) {
    for (const [k, v] of ipRateMap.entries()) {
      if (now - v.windowStart > RATE_WINDOW_MS) ipRateMap.delete(k);
    }
  }
  const entry = ipRateMap.get(ip);
  if (!entry || now - entry.windowStart > RATE_WINDOW_MS) {
    ipRateMap.set(ip, { windowStart: now, count: 1 });
    return true;
  }
  if (entry.count >= MAX_REQUESTS_PER_IP) return false;
  entry.count += 1;
  return true;
}

function getCorsHeaders(env, request) {
  const allowed = (env.ALLOWED_ORIGIN || 'https://rsil.tw').split(',').map((s) => s.trim()).filter(Boolean);
  const origin = (request.headers.get('Origin') || '').trim();
  const allowOrigin = allowed.includes('*') ? '*' : (allowed.includes(origin) ? origin : allowed[0]);
  return {
    'Access-Control-Allow-Origin': allowOrigin,
    'Access-Control-Allow-Methods': 'POST, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type',
    'Access-Control-Max-Age': '86400'
  };
}

async function askXiaoxian(env, userMsg) {
  const models = ['gemini-3.5-flash-lite', 'gemini-3.8-flash', 'gemini-flash-latest'];
  let lastStatus = 502;
  const errors = [];

  for (const model of models) {
    const geminiUrl = `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${encodeURIComponent(env.GEMINI_API_KEY)}`;
    let geminiRes;
    try {
      geminiRes = await fetch(geminiUrl, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        signal: AbortSignal.timeout(10000),
        body: JSON.stringify({
          systemInstruction: { parts: [{ text: SYSTEM_PROMPT }] },
          contents: [{ role: 'user', parts: [{ text: userMsg }] }],
          generationConfig: { temperature: 0.35, maxOutputTokens: 600 }
        })
      });
    } catch {
      errors.push(`${model} (timeout)`);
      continue;
    }

    if (geminiRes.ok) {
      const data = await geminiRes.json();
      const reply = data?.candidates?.[0]?.content?.parts?.[0]?.text?.trim() || '';
      if (reply) return { ok: true, reply };
      errors.push(`${model} (empty)`);
    } else {
      lastStatus = geminiRes.status;
      errors.push(`${model} (${geminiRes.status})`);
      if (geminiRes.status !== 404 && geminiRes.status !== 429 && geminiRes.status !== 503) break;
    }
  }
  return { ok: false, status: lastStatus, detail: errors.join(', ') };
}

async function verifyLineSignature(rawBody, signatureB64, channelSecret) {
  if (!signatureB64 || !channelSecret) return false;
  const enc = new TextEncoder();
  const key = await crypto.subtle.importKey(
    'raw',
    enc.encode(channelSecret),
    { name: 'HMAC', hash: 'SHA-256' },
    false,
    ['sign']
  );
  const sigBuf = await crypto.subtle.sign('HMAC', key, enc.encode(rawBody));
  const expectedB64 = btoa(String.fromCharCode(...new Uint8Array(sigBuf)));
  if (expectedB64.length !== signatureB64.length) return false;
  let diff = 0;
  for (let i = 0; i < expectedB64.length; i++) {
    diff |= expectedB64.charCodeAt(i) ^ signatureB64.charCodeAt(i);
  }
  return diff === 0;
}

async function handleLineWebhook(request, env) {
  if (!env.LINE_CHANNEL_SECRET || !env.LINE_CHANNEL_ACCESS_TOKEN || !env.GEMINI_API_KEY) {
    return new Response('LINE or Gemini secrets not configured', { status: 500 });
  }
  const rawBody = await request.text();
  const signature = request.headers.get('x-line-signature') || '';
  const valid = await verifyLineSignature(rawBody, signature, env.LINE_CHANNEL_SECRET);
  if (!valid) {
    return new Response('Invalid signature', { status: 403 });
  }

  let payload;
  try {
    payload = JSON.parse(rawBody);
  } catch {
    return new Response('Bad JSON', { status: 400 });
  }

  const events = Array.isArray(payload.events) ? payload.events : [];
  for (const ev of events) {
    if (ev.type === 'message' && ev.message?.type === 'text' && ev.replyToken) {
      const userText = String(ev.message.text || '').trim().slice(0, 500);
      if (!userText) continue;
      const ai = await askXiaoxian(env, userText);
      const replyText = ai.ok
        ? ai.reply
        : '謝謝您的訊息，小茜已收到您的詢問。目前線上諮詢較多，歡迎直接留下您的屋頂縣市與大約坪數（或撥打 +886-04-2292-9987），我們會盡快為您安排免費評估。';

      await fetch('https://api.line.me/v2/bot/message/reply', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${env.LINE_CHANNEL_ACCESS_TOKEN}`
        },
        body: JSON.stringify({
          replyToken: ev.replyToken,
          messages: [{ type: 'text', text: replyText }]
        })
      });
    }
  }
  return new Response('OK', { status: 200 });
}

async function handleTelegramWebhook(request, env) {
  if (!env.TELEGRAM_BOT_TOKEN || !env.GEMINI_API_KEY) {
    return new Response('Telegram or Gemini secrets not configured', { status: 500 });
  }
  if (env.TELEGRAM_WEBHOOK_SECRET) {
    const reqSecret = request.headers.get('x-telegram-bot-api-secret-token') || '';
    if (reqSecret !== env.TELEGRAM_WEBHOOK_SECRET) {
      return new Response('Forbidden', { status: 403 });
    }
  }

  let update;
  try {
    update = await request.json();
  } catch {
    return new Response('Bad JSON', { status: 400 });
  }

  const msg = update && update.message;
  const chatId = msg && msg.chat && msg.chat.id;
  const userText = String((msg && msg.text) || '').trim().slice(0, 500);
  if (!chatId || !userText) {
    return new Response('OK', { status: 200 });
  }

  let replyText;
  if (userText === '/start') {
    replyText = '您好，我是紅盾太陽能顧問小茜，請問有什麼可以幫到您的?';
  } else {
    const ai = await askXiaoxian(env, userText);
    replyText = ai.ok
      ? ai.reply
      : '謝謝您的訊息，小茜已收到您的詢問。目前線上諮詢較多，歡迎直接留下您的屋頂縣市與大約坪數（或撥打 +886-04-2292-9987），我們會盡快為您安排免費評估。';
  }

  await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/sendMessage`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      chat_id: chatId,
      text: replyText
    })
  });

  return new Response('OK', { status: 200 });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === 'GET' && url.pathname === '/health') {
      return new Response(
        JSON.stringify({
          ok: true,
          hasGemini: Boolean(env.GEMINI_API_KEY),
          hasLineSecret: Boolean(env.LINE_CHANNEL_SECRET),
          hasLineToken: Boolean(env.LINE_CHANNEL_ACCESS_TOKEN),
          hasTelegramToken: Boolean(env.TELEGRAM_BOT_TOKEN)
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }
    if (request.method === 'POST' && url.pathname === '/line-webhook') {
      return handleLineWebhook(request, env);
    }
    if (request.method === 'POST' && url.pathname === '/telegram-webhook') {
      return handleTelegramWebhook(request, env);
    }

    const cors = getCorsHeaders(env, request);
    if (request.method === 'OPTIONS') {
      return new Response(null, { status: 204, headers: cors });
    }
    if (request.method !== 'POST') {
      return new Response(JSON.stringify({ error: 'Method Not Allowed' }), {
        status: 405,
        headers: { 'Content-Type': 'application/json', ...cors }
      });
    }

    const allowed = (env.ALLOWED_ORIGIN || 'https://rsil.tw').split(',').map((s) => s.trim()).filter(Boolean);
    const reqOrigin = (request.headers.get('Origin') || '').trim();
    if (!allowed.includes('*') && !allowed.includes(reqOrigin)) {
      return new Response(JSON.stringify({ error: 'Forbidden origin' }), {
        status: 403,
        headers: { 'Content-Type': 'application/json', ...cors }
      });
    }

    const ip = request.headers.get('CF-Connecting-IP') || 'unknown';
    if (!checkRateLimit(ip)) {
      return new Response(JSON.stringify({ error: 'Rate limit exceeded' }), {
        status: 429,
        headers: { 'Content-Type': 'application/json', ...cors }
      });
    }

    if (!env.GEMINI_API_KEY) {
      return new Response(JSON.stringify({ error: 'Missing GEMINI_API_KEY' }), {
        status: 500,
        headers: { 'Content-Type': 'application/json', ...cors }
      });
    }

    let body;
    try {
      body = await request.json();
    } catch {
      return new Response(JSON.stringify({ error: 'Invalid JSON' }), {
        status: 400,
        headers: { 'Content-Type': 'application/json', ...cors }
      });
    }

    const userMsg = String((body && body.message) || '').trim().slice(0, 500);
    if (!userMsg) {
      return new Response(JSON.stringify({ error: 'Empty message' }), {
        status: 400,
        headers: { 'Content-Type': 'application/json', ...cors }
      });
    }

    const ai = await askXiaoxian(env, userMsg);
    if (!ai.ok) {
      return new Response(JSON.stringify({ error: 'Upstream AI error', detail: ai.detail, status: ai.status }), {
        status: 502,
        headers: { 'Content-Type': 'application/json', ...cors }
      });
    }

    return new Response(JSON.stringify({ reply: ai.reply }), {
      status: 200,
      headers: { 'Content-Type': 'application/json; charset=utf-8', ...cors }
    });
  }
};
