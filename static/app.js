const form = document.getElementById("shorten-form");
const urlInput = document.getElementById("url-input");
const aliasInput = document.getElementById("alias-input");
const expiryInput = document.getElementById("expiry-input");
const feedback = document.getElementById("feedback");
const linksBody = document.getElementById("links-body");
const totalCount = document.getElementById("total-count");
const statsCard = document.getElementById("stats-card");
const statsCode = document.getElementById("stats-code");
const statsSummary = document.getElementById("stats-summary");
const statsEvents = document.getElementById("stats-events");
const closeStatsBtn = document.getElementById("close-stats");

function showFeedback(message, isError = false) {
  feedback.textContent = message;
  feedback.className = `feedback ${isError ? "error" : "success"}`;
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

async function loadLinks() {
  const response = await fetch("/api/links");
  const data = await response.json();
  const links = data.links || [];
  totalCount.textContent = `${links.length} ${links.length === 1 ? "link" : "links"}`;

  if (links.length === 0) {
    linksBody.innerHTML =
      '<tr><td colspan="5" class="empty-state">No links created yet. Shorten your first URL above.</td></tr>';
    return;
  }

  linksBody.innerHTML = links
    .map((link) => {
      const statusText = link.is_expired ? "Expired" : "Active";
      const safeCode = escapeHtml(link.short_code);
      const safeShortUrl = escapeHtml(link.short_url);
      const safeOriginal = escapeHtml(link.original_url);
      return `
        <tr>
          <td><a href="/${safeCode}" target="_blank" rel="noopener">/${safeCode}</a></td>
          <td class="dest-cell" title="${safeOriginal}">${safeOriginal}</td>
          <td>${link.clicks}</td>
          <td>${statusText}</td>
          <td>
            <button class="btn-secondary btn-sm" data-copy="${safeShortUrl}">Copy</button>
            <button class="btn-secondary btn-sm" data-stats="${safeCode}">Stats</button>
            <button class="btn-danger btn-sm" data-delete="${safeCode}">Delete</button>
          </td>
        </tr>
      `;
    })
    .join("");
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const payload = {
    url: urlInput.value.trim(),
    alias: aliasInput.value.trim(),
    expires_in_days: expiryInput.value ? Number(expiryInput.value) : null,
  };

  const response = await fetch("/api/shorten", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json();

  if (!response.ok) {
    showFeedback(data.error || "Could not shorten URL.", true);
    return;
  }

  showFeedback(`Short link ready: ${data.short_url}`);
  form.reset();
  await loadLinks();
});

linksBody.addEventListener("click", async (event) => {
  const target = event.target;
  if (!(target instanceof HTMLButtonElement)) return;

  if (target.dataset.copy) {
    await navigator.clipboard.writeText(target.dataset.copy);
    showFeedback(`Copied ${target.dataset.copy} to clipboard.`);
  } else if (target.dataset.stats) {
    const res = await fetch(`/api/links/${encodeURIComponent(target.dataset.stats)}/stats`);
    const data = await res.json();
    if (!res.ok) return;
    statsCode.textContent = `/${data.short_code}`;
    statsSummary.textContent = `Total clicks: ${data.clicks} | Destination: ${data.original_url}`;
    statsEvents.innerHTML =
      data.recent_clicks.length > 0
        ? data.recent_clicks
            .map(
              (ev) =>
                `<li>${escapeHtml(new Date(ev.clicked_at).toLocaleString())} — Referrer: ${escapeHtml(
                  ev.referrer
                )}</li>`
            )
            .join("")
        : '<li class="muted">No clicks recorded yet.</li>';
    statsCard.classList.remove("hidden");
  } else if (target.dataset.delete) {
    await fetch(`/api/links/${encodeURIComponent(target.dataset.delete)}`, {
      method: "DELETE",
    });
    statsCard.classList.add("hidden");
    await loadLinks();
  }
});

closeStatsBtn.addEventListener("click", () => {
  statsCard.classList.add("hidden");
});

loadLinks();
