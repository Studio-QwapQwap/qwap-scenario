/**
 * QwapScenario <-> TaleMoa Non-Invasive Bridge Adapter (v5.0-alpha)
 *
 * Activates ONLY when `?qwap=http://<host>:<port>` is passed to TaleMoa's `play.html`
 * (e.g., `play.html?id=sc-13&qwap=http://127.0.0.1:8765`), preserving 100% of TaleMoa's
 * existing Solo / Supabase / BroadcastChannel behavior when omitted!
 *
 * Features when active:
 *  - Connects TaleMoa's session bar & chat composer to QwapScenario's Multi-Device Room Server
 *  - Enforces server-side `seatToken` visibility isolation & SSE real-time multi-device sync
 *  - Adds a 1-click `[QwapLab 피드백]` button right in TaleMoa's top session bar
 */
(function () {
  const params = new URLSearchParams(window.location.search);
  const qwapUrl = (params.get("qwap") || "").trim().replace(/\/+$/, "");
  if (!qwapUrl) return; // Zero side-effects when TaleMoa runs normally!

  const state = {
    baseUrl: qwapUrl,
    roomId: (params.get("room") || "").trim().toUpperCase() || null,
    token: null,
    seat: null,
    lastPlayerText: "",
    lastEngineOutput: "",
    es: null,
  };

  async function api(path, options = {}) {
    const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
    if (state.token) headers["X-Qwap-Token"] = state.token;
    const res = await fetch(`${state.baseUrl}${path}`, { ...options, headers });
    const data = await res.json().catch(() => ({ error: `HTTP ${res.status}` }));
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  function appendLog(who, text) {
    const feed = document.getElementById("publicLogFeed");
    if (!feed) return;
    const item = document.createElement("div");
    item.className = "log-item";
    item.style.whiteSpace = "pre-wrap";
    const label = document.createElement("strong");
    label.style.color = "#d4a853";
    label.textContent = `[QwapScenario · ${who}] `;
    item.appendChild(label);
    const span = document.createElement("span");
    span.textContent = text;
    item.appendChild(span);
    feed.appendChild(item);
    feed.scrollTop = feed.scrollHeight;
  }

  function applySnapshotToTaleMoa(snap) {
    const v = snap.view || {};
    const isGm = snap.seat?.viewer === "gm_only";
    const trpg = isGm ? (v.scenario?.talemoaRuntime || {}) : (v.trpg || {});
    const st = isGm ? (v.state || {}) : {};
    const curScene = isGm ? (trpg.scenes || [])[st.currentScene || 0] : trpg.currentScene;

    const titleEl = document.getElementById("stageSceneTitle");
    const narEl = document.getElementById("stageNarration");
    const codePill = document.getElementById("sessionCodePill");
    if (codePill) codePill.textContent = `QWAP · ${snap.roomId}`;
    if (titleEl && curScene?.name) titleEl.textContent = curScene.name;
    if (narEl && curScene?.desc) narEl.textContent = curScene.desc;

    // Sync Doom Clock pips
    const doomVal = isGm ? (st.doomClock || 0) : (trpg.doomClock || 0);
    const pips = document.querySelectorAll("#sessionDoomPips .doom-pip");
    pips.forEach((p, idx) => p.classList.toggle("is-lit", idx < doomVal));
  }

  async function initBridge() {
    try {
      const health = await api("/health");
      const barRight = document.querySelector(".session-bar-right");
      if (barRight) {
        const badge = document.createElement("span");
        badge.className = "status-pill";
        badge.style.borderColor = "#58c48d";
        badge.textContent = `QwapEngine v${health.knowledgePackageVersion ?? 4}`;
        barRight.prepend(badge);

        const fbBtn = document.createElement("button");
        fbBtn.type = "button";
        fbBtn.className = "btn btn-sm";
        fbBtn.textContent = "QwapLab 제보";
        fbBtn.onclick = async () => {
          if (!state.roomId || !state.token) return;
          const note = window.prompt("방금 턴에서 어색했던 점이나 기대한 반응을 짧게 적어 주세요:");
          if (!note) return;
          await api(`/rooms/${encodeURIComponent(state.roomId)}/feedback`, {
            method: "POST",
            body: JSON.stringify({
              category: "unnatural",
              playerText: state.lastPlayerText,
              engineOutput: state.lastEngineOutput,
              note,
            }),
          });
          appendLog("QwapLab", "실플레이 피드백이 기록되었습니다!");
        };
        barRight.appendChild(fbBtn);
      }

      // Join existing room (?room=TM-XXXX) or auto-create a live room for this playtest
      const nick = (document.getElementById("entryNickInput")?.value || "테모아 플레이어").trim();
      if (state.roomId) {
        const joined = await api(`/rooms/${encodeURIComponent(state.roomId)}/join`, {
          method: "POST",
          body: JSON.stringify({ playerName: nick }),
        });
        state.token = joined.token;
        state.seat = joined.seat;
      } else {
        const created = await api("/rooms", {
          method: "POST",
          body: JSON.stringify({ roomName: `${nick}의 테모아 세션` }),
        });
        state.roomId = created.roomId;
        state.token = created.gmToken;
        state.seat = created.seat;
      }

      // Subscribe to real-time per-viewer SSE stream
      const es = new EventSource(
        `${state.baseUrl}/rooms/${encodeURIComponent(state.roomId)}/events?token=${encodeURIComponent(state.token)}`
      );
      es.onmessage = (ev) => {
        const parsed = JSON.parse(ev.data);
        if (parsed.snapshot) applySnapshotToTaleMoa(parsed.snapshot);
      };
      state.es = es;

      // Mirror TaleMoa chat submissions to QwapScenario v4 freeform engine in real time!
      const chatForm = document.getElementById("sessionChatForm");
      const chatInput = document.getElementById("sessionChatInput");
      if (chatForm && chatInput) {
        chatForm.addEventListener(
          "submit",
          async (e) => {
            const text = chatInput.value.trim();
            if (!text || !state.roomId || !state.token) return;
            e.preventDefault();
            e.stopImmediatePropagation();
            chatInput.value = "";
            state.lastPlayerText = text;
            try {
              const res = await api(`/rooms/${encodeURIComponent(state.roomId)}/step`, {
                method: "POST",
                body: JSON.stringify({ action: { type: "freeform", text } }),
              });
              state.lastEngineOutput = res.narration || "";
              appendLog(state.seat?.playerName || "엔진", res.narration || "");
            } catch (err) {
              appendLog("오류", err.message);
            }
          },
          true
        );
      }

      window.QWAP_BRIDGE = { state, api };
      appendLog("연결됨", `방 코드 ${state.roomId} (${state.seat.role}) — QwapScenario v4 실시간 엔진 활성화`);
    } catch (err) {
      console.warn("[QwapBridge] 서버 연결 실패, 테모아 기본 로컬 모드로 동작합니다:", err.message);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initBridge);
  } else {
    initBridge();
  }
})();
