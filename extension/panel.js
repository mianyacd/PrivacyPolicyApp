// Backend address (local dev). Change this one line when the backend moves.
const API_BASE = "http://127.0.0.1:8000";

// Show current website info
chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
  let tab = tabs[0];
  document.getElementById("site").innerHTML = `<small>${tab.url}</small>`;
});

document.getElementById("readBtn").addEventListener("click", async () => {
  let [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  let currentUrl = tab.url;

  try {
    document.getElementById("ppblock").textContent = "Analyzing… this can take up to a minute.";

    // Send the page as the user sees it, so the backend does not have to fetch it
    // (many sites block requests that come from servers).
    let [{ result: pageHtml }] = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: () => {
        // Drop scripts, styles and media so the upload stays small
        const copy = document.documentElement.cloneNode(true);
        copy.querySelectorAll("script, style, svg, noscript, iframe, link").forEach(el => el.remove());
        return copy.outerHTML;
      }
    });

    let response = await fetch(`${API_BASE}/api/collected-and-shared-detailed/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url: currentUrl, html: pageHtml })
    });

    let data = await response.json();
    if (!response.ok) throw new Error(data.message || data.error || ("API failed " + response.status));

    // Show site URL
    document.getElementById("site").innerText = currentUrl;

    // Set full report link
    let reportDiv = document.getElementById("report-link");
    let reportAnchor = document.getElementById("reportAnchor");
    reportAnchor.href = `${API_BASE}/?url=${encodeURIComponent(currentUrl)}`;
    reportDiv.style.display = "block";
    
    console.log("API DATA:", data);   // debug log

    let container = document.getElementById("ppblock");
    container.innerHTML = "";

    function renderSection(title, items) {
      if (!items || !Array.isArray(items)) {
        console.log("Missing section:", title, items);
        return;
      }

      let section = document.createElement("div");
      section.innerHTML = `<h3>${title}</h3>`;

      items.forEach(attr => {
        let div = document.createElement("div");
        div.className = "attr";
        div.textContent = attr.attribute;

        div.addEventListener("click", async () => {
  try {
    // ✅ Ensure content.js is injected
    await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      files: ["content.js"]
    });

    // ✅ Now safe to send message
    chrome.tabs.sendMessage(tab.id, {
      action: "highlight",
      details: attr.details
    });
  } catch (e) {
    console.error("❌ Could not inject or send message:", e);
  }
});
        section.appendChild(div);
      });

      container.appendChild(section);
    }

    renderSection("First Party Collected", data.first_party_collected);
    renderSection("Third Party Shared", data.third_party_shared);

  } catch (err) {
    console.error("ERROR:", err);
    document.getElementById("ppblock").textContent = "Error: " + err.message;
  }
});