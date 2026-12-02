/* Stadium Scout - browser behaviour.
 *
 * Runs once when the page has loaded (scout_ui wraps this file in a function
 * and hands it to Gradio). It does three small jobs:
 *
 *   1. Menu: switch between Discover, Plan, Explore and About.
 *   2. Buttons drawn inside our own HTML (Approve, Reject, New session, the
 *      Plan form) "press" the real, hidden Gradio buttons, so every action
 *      still goes through the Python handlers.
 *   3. Keep the chat scrolled to the newest message.
 */

if (!window.stadiumScoutReady) {
  window.stadiumScoutReady = true;

  const VIEWS = ["discover", "plan", "explore", "about"];

  /* ---- helpers -------------------------------------------------------- */

  // Click one of the hidden Gradio buttons inside #ss-bridge.
  const pressBridge = (id) => {
    const host = document.getElementById(id);
    if (!host) return false;
    const button = host.tagName === "BUTTON" ? host : host.querySelector("button");
    if (!button) return false;
    button.click();
    return true;
  };

  const scrollChat = (behavior) => {
    const chat = document.getElementById("ss-chat");
    if (chat) chat.scrollTo({ top: chat.scrollHeight, behavior: behavior || "smooth" });
  };

  const paintRange = (input) => {
    const min = Number(input.min) || 0;
    const max = Number(input.max) || 100;
    const fill = ((Number(input.value) - min) / (max - min || 1)) * 100;
    input.style.setProperty("--ss-fill", fill + "%");
    const label = document.getElementById("ss-plan-radius-out");
    if (label) label.textContent = input.value + (input.value === "1" ? " mile" : " miles");
  };

  /* ---- 1. menu -------------------------------------------------------- */

  const showView = (name) => {
    const view = VIEWS.includes(name) ? name : "discover";
    const app = document.getElementById("ss-app");
    if (app) app.dataset.ssView = view;   // style.css shows the matching panel
    document.querySelectorAll("[data-ss-nav]").forEach((item) => {
      const active = item.dataset.ssNav === view;
      item.classList.toggle("is-active", active);
      if (active) item.setAttribute("aria-current", "page");
      else item.removeAttribute("aria-current");
    });
    if (view === "discover") {
      scrollChat("auto");
    } else {
      const panel = document.getElementById("ss-views");
      if (panel) panel.scrollTop = 0;
    }
  };

  /* A club crest that fails to load is removed, so the default icon shows. */
  document.addEventListener("error", (event) => {
    const image = event.target;
    if (image instanceof HTMLImageElement && image.classList.contains("ss-avatar__crest")) {
      image.remove();
    }
  }, true);

  /* ---- 2. buttons inside our own HTML --------------------------------- */

  document.addEventListener("click", (event) => {
    const target = event.target instanceof Element ? event.target : null;
    if (!target) return;

    const navItem = target.closest("[data-ss-nav]");
    if (navItem) {
      showView(navItem.dataset.ssNav);
      return;
    }

    const control = target.closest("[data-ss-action]");
    if (!control || control.disabled) return;

    switch (control.dataset.ssAction) {
      case "approve":
      case "reject": {
        // Lock both buttons at once so a double click cannot fire twice.
        const group = control.closest(".ss-proposal__actions");
        if (group) group.querySelectorAll("button").forEach((button) => { button.disabled = true; });
        pressBridge(control.dataset.ssAction === "approve" ? "ss-approve" : "ss-reject");
        break;
      }
      case "download-pdf": {
        // Itinerary PDF: it is in the page as base64, so save it as a file here.
        try {
          const bytes = Uint8Array.from(atob(control.dataset.pdf || ""), (c) => c.charCodeAt(0));
          const url = URL.createObjectURL(new Blob([bytes], { type: "application/pdf" }));
          const link = document.createElement("a");
          link.href = url;
          link.download = control.dataset.file || "stadium-scout-itinerary.pdf";
          document.body.appendChild(link);
          link.click();
          link.remove();
          setTimeout(() => URL.revokeObjectURL(url), 10000);
        } catch (error) {
          console.warn("Stadium Scout: the PDF could not be saved", error);
        }
        break;
      }
      case "new-session":
        pressBridge("ss-new-session");
        showView("discover");
        break;
      case "plan-fixture": {
        // Fixture card: plan a trip around this match (same route as the Plan form).
        document.querySelectorAll("[data-ss-action=plan-fixture]").forEach((button) => { button.disabled = true; });
        window.ssPlanMessage = "Plan match " + control.dataset.eventId + ": " + (control.dataset.label || "");
        pressBridge("ss-plan-submit");
        break;
      }
      case "team-fixtures": {
        // Plan form: list the fixtures of the team typed in the form.
        const form = document.getElementById("ss-plan-form");
        const hint = form && form.querySelector(".ss-form__hint");
        const team = form ? String(form.elements.team.value || "").replace(/[|;\r\n]+/g, " ").trim() : "";
        if (!team) {
          if (hint) hint.textContent = "Add a team to see its fixtures.";
          if (form) form.elements.team.focus();
          break;
        }
        if (hint) hint.textContent = "";
        window.ssPlanMessage = "Schedule: " + team;
        showView("discover");
        pressBridge("ss-plan-submit");
        break;
      }
      case "random-stadium":
      case "random-team": {
        // Plan form: fill one box with a random club or stadium from the
        // Premier League, La Liga, Serie A or Bundesliga (never the same one twice in a row).
        const form = document.getElementById("ss-plan-form");
        if (!form) break;
        let choices = {};
        try {
          choices = JSON.parse(form.dataset.random || "{}");
        } catch (error) {
          break;
        }
        const field = control.dataset.ssAction === "random-stadium" ? "stadium" : "team";
        const input = form.elements[field];
        const options = (choices[field === "stadium" ? "stadiums" : "teams"] || [])
          .filter((option) => option !== input.value);
        if (!options.length) break;
        input.value = options[Math.floor(Math.random() * options.length)];
        const hint = form.querySelector(".ss-form__hint");
        if (hint) hint.textContent = "";
        break;
      }
      case "pick-stadium": {
        // Explore card: copy the stadium and team into the Plan form.
        const form = document.getElementById("ss-plan-form");
        if (form) {
          form.elements.stadium.value = control.dataset.stadium || "";
          form.elements.team.value = control.dataset.team || "";
          const hint = form.querySelector(".ss-form__hint");
          if (hint) hint.textContent = "";
        }
        showView("plan");
        break;
      }
      default:
        break;
    }
  });

  // Plan form: build the structured request the agent already understands
  // ("Stadium: ... | Team: ... | Radius: ...") and send it like a chat message.
  document.addEventListener("submit", (event) => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement) || form.id !== "ss-plan-form") return;
    event.preventDefault();

    const tidy = (value) => String(value || "").replace(/[|;\r\n]+/g, " ").replace(/\s+/g, " ").trim();
    const stadium = tidy(form.elements.stadium.value);
    const team = tidy(form.elements.team.value);
    const radius = parseInt(form.elements.radius.value, 10) || 5;
    const hint = form.querySelector(".ss-form__hint");

    if (!stadium || !team) {
      if (hint) hint.textContent = "Add both a stadium and a team to continue.";
      (stadium ? form.elements.team : form.elements.stadium).focus();
      return;
    }
    if (hint) hint.textContent = "";

    let planMessage = "Stadium: " + stadium + " | Team: " + team + " | Radius: " + radius;
    // Optional: with a date, the agent checks API-Football for a game at the stadium.
    const visitDate = form.elements.visit_date ? tidy(form.elements.visit_date.value) : "";
    const visitTime = form.elements.visit_time ? tidy(form.elements.visit_time.value) : "";
    if (visitDate) planMessage += " | Date: " + visitDate;
    if (visitDate && visitTime) planMessage += " | Time: " + visitTime;
    window.ssPlanMessage = planMessage;
    showView("discover");
    pressBridge("ss-plan-submit");
  });

  document.addEventListener("input", (event) => {
    const target = event.target;
    if (target instanceof HTMLInputElement && target.id === "ss-plan-radius") paintRange(target);
  });

  /* ---- 3. keep the newest message in view ----------------------------- */

  // Team colours: the chat carries the supported team's accent shades
  // (data-ss-theme="accent light pale deep"); without them the app is green.
  const THEME_VARS = ["--ss-accent", "--ss-accent-light", "--ss-accent-pale", "--ss-accent-deep"];
  const GREEN_HUE = 142;          // hue of the default accent (#22c55e)
  const GREEN_SATURATION = 0.71;  // and its saturation
  let appliedTheme = null;

  // Hue and saturation of a "#rrggbb" colour (0-360, 0-1).
  const hueAndSaturation = (hex) => {
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
    const max = Math.max(r, g, b);
    const min = Math.min(r, g, b);
    const chroma = max - min;
    const lightness = (max + min) / 2;
    if (!chroma) return [0, 0];
    const saturation = chroma / (1 - Math.abs(2 * lightness - 1));
    let hue = max === r ? ((g - b) / chroma) % 6 : max === g ? (b - r) / chroma + 2 : (r - g) / chroma + 4;
    hue = (hue * 60 + 360) % 360;
    return [hue, saturation];
  };
  const applyTheme = () => {
    const app = document.getElementById("ss-app");
    if (!app) return;
    const log = document.querySelector("#ss-chat [data-ss-theme]");
    const shades = log ? String(log.dataset.ssTheme || "").split(" ") : [];
    const valid = shades.length === 4 && shades.every((c) => /^#[0-9a-f]{6}$/i.test(c));
    const theme = valid ? shades.join(" ") : "";
    if (theme === appliedTheme) return;
    appliedTheme = theme;
    THEME_VARS.forEach((name, index) => {
      if (valid) app.style.setProperty(name, shades[index]);
      else app.style.removeProperty(name);
    });
    // The sidebar and header artwork are drawn in many greens: shift their
    // hue (and saturation) towards the team colour instead of recolouring each.
    if (valid) {
      const [hue, saturation] = hueAndSaturation(shades[0]);
      const shift = Math.round(((hue - GREEN_HUE + 540) % 360) - 180);
      const strength = Math.min(1.4, Math.max(0.15, saturation / GREEN_SATURATION));
      app.style.setProperty("--ss-hue-shift", shift + "deg");
      app.style.setProperty("--ss-saturation", strength.toFixed(2));
      app.dataset.ssThemed = "1";
    } else {
      app.style.removeProperty("--ss-hue-shift");
      app.style.removeProperty("--ss-saturation");
      delete app.dataset.ssThemed;
    }
  };

  new MutationObserver((mutations) => {
    const touchedChat = mutations.some((mutation) => {
      const node = mutation.target;
      return node instanceof Element && node.closest("#ss-chat");
    });
    if (touchedChat) {
      scrollChat("smooth");
      applyTheme();
    }
  }).observe(document.body, { childList: true, subtree: true });

  /* ---- start ---------------------------------------------------------- */

  const range = document.getElementById("ss-plan-radius");
  if (range) paintRange(range);
  applyTheme();
  showView("discover");
}
