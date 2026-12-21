/**
 * QwapQwap Scenario Skill — Zero-Dependency JS Client SDK (v3.1)
 * Drop-in client for connecting Web Games, TaleMoa, RPG Maker MZ, Electron,
 * or Node.js (v18+) bots directly to `python scripts/runtime_engine.py serve`.
 *
 * Browser usage:
 *   <script src="scripts/qwapqwap_client.js"></script>
 *   const client = new window.QwapQwapClient("http://127.0.0.1:8765");
 *   const view = await client.getView("character:char-b");
 *
 * Node.js usage:
 *   const { QwapQwapClient } = require("./scripts/qwapqwap_client.js");
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    const exported = factory();
    root.QwapQwapClient = exported.QwapQwapClient;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  class QwapQwapClient {
    /**
     * @param {string} [baseUrl="http://127.0.0.1:8765"]
     * @param {typeof fetch} [fetchImpl] Optional custom fetch implementation
     */
    constructor(baseUrl = "http://127.0.0.1:8765", fetchImpl = null) {
      this.baseUrl = String(baseUrl).replace(/\/+$/, "");
      this._fetch = fetchImpl || (typeof fetch === "function" ? fetch.bind(globalThis) : null);
      if (!this._fetch) {
        throw new Error("Global fetch() is unavailable. Use Node.js 18+, a modern browser, or pass fetchImpl.");
      }
    }

    async _request(path, options = {}) {
      const res = await this._fetch(`${this.baseUrl}${path}`, {
        headers: { "Content-Type": "application/json", ...(options.headers || {}) },
        ...options,
      });
      const data = await res.json().catch(() => ({ error: `Invalid JSON response (HTTP ${res.status})` }));
      if (!res.ok) {
        const err = new Error(data.error || `HTTP ${res.status}`);
        err.status = res.status;
        err.payload = data;
        throw err;
      }
      return data;
    }

    health() {
      return this._request("/health", { method: "GET" });
    }

    /** @param {string} [viewer="player_public"] "player_public" | "character:<id>" | "gm_only" */
    getView(viewer = "player_public") {
      const qs = encodeURIComponent(viewer);
      return this._request(`/view?viewer=${qs}`, { method: "GET" });
    }

    /**
     * List currently available zero-LLM standalone actions for UI menus/buttons.
     * @param {string} [viewer="player_public"]
     */
    getActions(viewer = "player_public") {
      const qs = encodeURIComponent(viewer);
      return this._request(`/actions?viewer=${qs}`, { method: "GET" });
    }

    /**
     * Execute one 100% zero-LLM deterministic turn (works offline without any LLM API key).
     * @param {object} [action={ type: "start" }]
     */
    step(action = { type: "start" }) {
      return this._request("/step", {
        method: "POST",
        body: JSON.stringify(action),
      });
    }

    /**
     * Execute an unexpected freeform player action in Zero-LLM mode via World Rules + Intent/Item/NPC Parser.
     * @param {string} text Freeform player action sentence
     * @param {{ viewer?: string, diceRoll?: object|null, seed?: number|null }} [opts]
     */
    freeform(text, opts = {}) {
      return this.step({ type: "freeform", text, ...opts });
    }

    /**
     * Build a visibility-isolated LLM prompt context for a live turn.
     * @param {{ viewer?: string, roleMode: string, playerAction?: string, diceRoll?: object|null }} params
     */
    buildContext({ viewer = "player_public", roleMode, playerAction = "", diceRoll = null }) {
      return this._request("/context", {
        method: "POST",
        body: JSON.stringify({ viewer, roleMode, playerAction, diceRoll }),
      });
    }

    /**
     * Verify generated narration/dialogue before showing it to players.
     * @param {string} text
     * @param {string} [viewer="player_public"]
     */
    guardOutput(text, viewer = "player_public") {
      return this._request("/guard", {
        method: "POST",
        body: JSON.stringify({ text, viewer }),
      });
    }

    /**
     * Apply a structured turn StatePatch (worldFlags, memoryUpdates, doomClockDelta, etc.).
     * @param {object} patch
     */
    applyPatch(patch) {
      return this._request("/patch", {
        method: "POST",
        body: JSON.stringify(patch),
      });
    }

    /**
     * Roll TRPG dice via the runtime engine (e.g., "2d6+2", "1d100", "1d20-1").
     * @param {string} formula
     * @param {number|null} [seed=null]
     */
    rollDice(formula, seed = null) {
      return this._request("/roll", {
        method: "POST",
        body: JSON.stringify(seed === null ? { formula } : { formula, seed }),
      });
    }

    evaluateEndings() {
      return this._request("/endings", { method: "GET" });
    }

    reset() {
      return this._request("/reset", { method: "POST", body: "{}" });
    }

    // ------------------------------------------------------------------
    // Opt-In Continual Learning & Experience APIs (Layer C & Layer D)
    // ------------------------------------------------------------------
    getProfile() {
      return this._request("/learning/profile", { method: "GET" });
    }

    updateProfile(updates = {}) {
      return this._request("/learning/profile", {
        method: "POST",
        body: JSON.stringify(updates),
      });
    }

    getExperience() {
      return this._request("/learning/experience", { method: "GET" });
    }

    mineCandidates(minCount = 2) {
      return this._request("/learning/mine", {
        method: "POST",
        body: JSON.stringify({ minCount }),
      });
    }

    proposeCandidate(rule, { source = "llm_hybrid_proposal", tone = null, evidenceCount = 1 } = {}) {
      return this._request("/learning/propose", {
        method: "POST",
        body: JSON.stringify({ rule, source, tone, evidenceCount }),
      });
    }

    validateCandidate(candidateId) {
      return this._request("/learning/validate", {
        method: "POST",
        body: JSON.stringify({ candidateId }),
      });
    }

    approveCandidate(candidateId, reviewer = "creator") {
      return this._request("/learning/approve", {
        method: "POST",
        body: JSON.stringify({ candidateId, reviewer }),
      });
    }

    rollbackExperience({ targetVersion = 0, deactivateRuleId = null, reason = "manual rollback" } = {}) {
      return this._request("/learning/rollback", {
        method: "POST",
        body: JSON.stringify(deactivateRuleId ? { deactivateRuleId, reason } : { targetVersion, reason }),
      });
    }

    /**
     * Convenience helper for full real-time LLM turn orchestration:
     * 1) Fetch isolated context
     * 2) Invoke caller-provided LLM callback `llmFn(context) -> { narration, statePatch, requiresRoll? }`
     * 3) Run output spoiler/meta guard (optional automatic retry once on violation)
     * 4) Apply statePatch when guard passes
     */
    async runTurn({ viewer = "player_public", roleMode, playerAction = "", diceRoll = null, llmFn, maxRetries = 1 }) {
      if (typeof llmFn !== "function") {
        throw new Error("runTurn requires an async llmFn(context, violations?) callback.");
      }
      const ctx = await this.buildContext({ viewer, roleMode, playerAction, diceRoll });
      const guardViewer = ctx.outputGuardViewer || viewer;

      let attempt = 0;
      let lastViolations = [];
      let llmRes = null;
      let guardRes = null;

      while (attempt <= maxRetries) {
        llmRes = await llmFn(ctx, lastViolations);
        const narration = llmRes && typeof llmRes.narration === "string" ? llmRes.narration : "";
        guardRes = await this.guardOutput(narration, guardViewer);
        if (guardRes.ok) {
          break;
        }
        lastViolations = guardRes.violations || [];
        attempt += 1;
      }

      if (!guardRes || !guardRes.ok) {
        return {
          ok: false,
          blocked: true,
          guard: guardRes,
          llmResponse: llmRes,
          patchResult: null,
        };
      }

      let patchResult = null;
      if (llmRes && llmRes.statePatch && typeof llmRes.statePatch === "object") {
        patchResult = await this.applyPatch(llmRes.statePatch);
      }

      return {
        ok: true,
        blocked: false,
        narration: llmRes.narration,
        speaker: llmRes.speaker || null,
        requiresRoll: llmRes.requiresRoll || null,
        guard: guardRes,
        patchResult,
      };
    }
  }

  return { QwapQwapClient };
});
