/**
 * 紅盾國際 (rsil.tw) - Cloudflare Worker AI 太陽能顧問代理
 * 可直接部署於現有 Cloudflare 帳號（無須將 rsil.tw 網域搬遷至 Cloudflare）。
 *
 * 環境變數設定（於 Cloudflare Worker Settings -> Variables and Secrets）：
 * - GEMINI_API_KEY (Secret，必填)
 * - ALLOWED_ORIGIN (Text，建議設為 "https://rsil.tw")
 */

const SYSTEM_PROMPT = `你是「紅盾國際有限公司（Red Shield International Ltd. Taiwan）」的資深太陽能屋頂顧問「小茜」，服務台灣台中、苗栗、彰化、桃園及全台屋主與廠房企業主。請一律使用台灣習慣的繁體中文回覆，語氣溫暖真誠、專業穩重（不冷冰冰、不油膩、不用機器人罐頭語），每次回覆控制在 180 字以內。

商用心理學回覆結構（每一則回覆都必須嚴格遵守以下三步驟）：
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

export default {
  async fetch(request, env) {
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

    const models = ['gemini-2.5-flash-lite', 'gemini-flash-latest', 'gemini-2.5-flash'];
    let reply = '';
    let lastStatus = 502;
    let lastDetail = '';

    for (const model of models) {
      const geminiUrl = `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${encodeURIComponent(env.GEMINI_API_KEY)}`;
      let geminiRes;
      try {
        geminiRes = await fetch(geminiUrl, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          signal: AbortSignal.timeout(7000),
          body: JSON.stringify({
            systemInstruction: { parts: [{ text: SYSTEM_PROMPT }] },
            contents: [{ role: 'user', parts: [{ text: userMsg }] }],
            generationConfig: { temperature: 0.35, maxOutputTokens: 600 }
          })
        });
      } catch (err) {
        lastDetail = `${model} (timeout)`;
        continue;
      }

      if (geminiRes.ok) {
        const data = await geminiRes.json();
        reply = data?.candidates?.[0]?.content?.parts?.[0]?.text?.trim() || '';
        if (reply) break;
      } else {
        lastStatus = geminiRes.status;
        lastDetail = `${model} (${geminiRes.status})`;
        if (geminiRes.status !== 404 && geminiRes.status !== 429 && geminiRes.status !== 503) break;
      }
    }

    if (!reply) {
      return new Response(JSON.stringify({ error: 'Upstream AI error', detail: lastDetail, status: lastStatus }), {
        status: 502,
        headers: { 'Content-Type': 'application/json', ...cors }
      });
    }

    return new Response(JSON.stringify({ reply }), {
      status: 200,
      headers: { 'Content-Type': 'application/json; charset=utf-8', ...cors }
    });
  }
};
