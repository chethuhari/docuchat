/**
 * theme.js - Dark / Light mode toggle saved in localStorage.
 */

(function () {
  const root = document.documentElement;
  const savedTheme = localStorage.getItem("docuchat_theme") || "light";
  if (savedTheme === "dark") {
    root.setAttribute("data-theme", "dark");
  }

  document.addEventListener("DOMContentLoaded", () => {
    const toggleBtn = document.getElementById("theme-toggle");
    if (!toggleBtn) return;

    function updateLabel() {
      const isDark = root.getAttribute("data-theme") === "dark";
      toggleBtn.textContent = isDark ? "Light" : "Dark";
      toggleBtn.setAttribute(
        "aria-label",
        isDark ? "Switch to light mode" : "Switch to dark mode"
      );
    }

    updateLabel();

    toggleBtn.addEventListener("click", () => {
      const isDark = root.getAttribute("data-theme") === "dark";
      if (isDark) {
        root.removeAttribute("data-theme");
        localStorage.setItem("docuchat_theme", "light");
      } else {
        root.setAttribute("data-theme", "dark");
        localStorage.setItem("docuchat_theme", "dark");
      }
      updateLabel();
    });
  });
})();
