/* SR Steels Admin — Interactive Motion & Spotlight Controller */
(function initAdminMotion() {
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function bindSpotlights(root = document) {
    if (reducedMotion || !window.matchMedia("(pointer: fine)").matches) return;
    const targets = root.querySelectorAll(
      ".kpi-card, .panel-card, .gallery-stat-card, .settings-card, .photo-card"
    );
    targets.forEach((card) => {
      if (card.dataset.spotlightBound === "1") return;
      card.dataset.spotlightBound = "1";
      let rafId = null;
      card.addEventListener("pointermove", (e) => {
        const rect = card.getBoundingClientRect();
        const x = e.clientX - rect.left;
        const y = e.clientY - rect.top;
        if (rafId) cancelAnimationFrame(rafId);
        rafId = requestAnimationFrame(() => {
          card.style.setProperty("--mx", `${x.toFixed(1)}px`);
          card.style.setProperty("--my", `${y.toFixed(1)}px`);
        });
      });
    });
  }

  function animateDynamicRows() {
    const tbody = document.getElementById("activityTableBody");
    if (!tbody || reducedMotion) return;
    const applyRowStagger = () => {
      tbody.querySelectorAll("tr").forEach((tr, idx) => {
        if (!tr.classList.contains("activity-row-anim")) {
          tr.style.setProperty("--row-delay", `${Math.min(idx, 12) * 40}ms`);
          tr.classList.add("activity-row-anim");
        }
      });
    };
    applyRowStagger();
    const obs = new MutationObserver(() => applyRowStagger());
    obs.observe(tbody, { childList: true });
  }

  function watchDynamicCards() {
    if (reducedMotion) return;
    const gridIds = ["productsAdminGrid", "projectsAdminGrid"];
    gridIds.forEach((id) => {
      const el = document.getElementById(id);
      if (!el) return;
      const obs = new MutationObserver(() => bindSpotlights(el));
      obs.observe(el, { childList: true });
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    bindSpotlights(document);
    animateDynamicRows();
    watchDynamicCards();
  });
})();
