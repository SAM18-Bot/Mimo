"use strict";
// Both the dashboard and the full focus page use the same revisioned server clock.
window.MimoClock = class {
  constructor(request) {
    this.request = request;
    this.state = null;
    this.received = 0;
  }
  async read() {
    return this.accept(await this.request("/focus/timer"));
  }
  async change(action, options = {}) {
    if (!this.state) await this.read();
    return this.accept(
      await this.request("/focus/timer", "POST", {
        ...options,
        action,
        revision: this.state.revision,
      }),
    );
  }
  accept(state) {
    if (
      !this.state ||
      state.revision > this.state.revision ||
      (state.revision === this.state.revision &&
        state.server_now >= this.state.server_now)
    ) {
      this.state = state;
      this.received = performance.now();
    }
    return this.state;
  }
  snapshot() {
    const t = this.state?.timer;
    if (!t) return null;
    const delta =
      t.since === null
        ? 0
        : Math.max(0, Math.floor((performance.now() - this.received) / 1000));
    return {
      ...t,
      remaining: Math.max(0, t.remaining - delta),
      elapsed: Math.min(t.total, t.elapsed + delta),
    };
  }
};
