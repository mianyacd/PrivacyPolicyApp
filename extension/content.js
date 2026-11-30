let highlightElements = [];
let currentIndex = 0;
let nextBtn = null;
let prevBtn = null;

chrome.runtime.onMessage.addListener((msg) => {
  if (msg.action === "highlight") {
    clearHighlights();
    highlightElements = [];
    currentIndex = 0;

    (msg.details || []).forEach(detail => {
      highlightSentenceWithSpan(detail.sentence, detail.span);
    });

    highlightElements = Array.from(document.querySelectorAll(".privacy-highlight"));

    if (highlightElements.length > 0) {
      focusHighlight(0);
      showNavButtons();
      updateCounter();
    } else {
      console.warn("⚠️ No highlights found");
    }
  }
});

function highlightSentenceWithSpan(sentence, spanText) {
  if (!sentence || !spanText) return;

  const escapeRegex = str => str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

  // ✅ Fix API extraction bug: insert missing spaces before capital letters
  let fixedSentence = sentence.replace(/([a-z])([A-Z])/g, "$1 $2");

  // Normalize spaces
  let cleanSentence = fixedSentence.replace(/\s+/g, " ").trim().toLowerCase();
  let pageText = document.body.innerText.replace(/\s+/g, " ").trim().toLowerCase();

  // Step 1: Check if the fixed sentence exists in page
  if (!pageText.includes(cleanSentence)) {
    console.warn("Sentence not found in page (after fixing):", cleanSentence);
    return;
  }

  // Step 2: Highlight the span wherever it appears in DOM
  let regexSpan = new RegExp(escapeRegex(spanText), "gi");
  let walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null, false);

  while (walker.nextNode()) {
    let node = walker.currentNode;

    if (node.nodeValue.toLowerCase().includes(spanText.toLowerCase())) {
      let replaced = node.nodeValue.replace(regexSpan, `<mark class="privacy-highlight">$&</mark>`);

      let wrapper = document.createElement("span");
      wrapper.className = "privacy-sentence";
      wrapper.innerHTML = replaced;

      node.parentNode.replaceChild(wrapper, node);

      wrapper.querySelectorAll(".privacy-highlight").forEach(el => {
        highlightElements.push(el);
      });
    }
  }
}

function focusHighlight(index) {
  // Reset all sentence wrappers
  document.querySelectorAll(".privacy-sentence").forEach(el => {
    el.style.backgroundColor = "";
    el.style.border = "";
    el.style.padding = "";
    el.style.borderRadius = "";
  });

  highlightElements.forEach(el => (el.style.outline = "")); 

  let el = highlightElements[index];
  if (el) {
    // Highlight the span
    el.style.outline = "2px solid red";

    // Highlight the whole sentence container
    let sentenceWrapper = el.closest(".privacy-sentence");
    if (sentenceWrapper) {
      sentenceWrapper.style.backgroundColor = "rgba(255, 255, 0, 0.3)";
      sentenceWrapper.style.border = "1px dashed orange";
      sentenceWrapper.style.padding = "2px 4px";
      sentenceWrapper.style.borderRadius = "4px";
    }

    // Scroll into view
    el.scrollIntoView({ behavior: "smooth", block: "center" });
  }
  updateCounter();
}

function showNavButtons() {
  if (nextBtn) nextBtn.remove();
  if (prevBtn) prevBtn.remove();

  // Helper styling function
  function styleNavButton(btn, position) {
    btn.style.position = "fixed";
    btn.style.bottom = "20px";
    btn.style[position] = "20px"; // left or right
    btn.style.zIndex = "99999";
    btn.style.padding = "10px 18px";
    btn.style.fontSize = "14px";
    btn.style.fontWeight = "600";
    btn.style.border = "none";
    btn.style.borderRadius = "25px";
    btn.style.cursor = "pointer";
    btn.style.color = "#fff";
    btn.style.background = "linear-gradient(135deg, #667eea, #764ba2)";
    btn.style.boxShadow = "0 4px 10px rgba(0,0,0,0.2)";
    btn.style.transition = "all 0.2s ease";
    btn.onmouseover = () => (btn.style.opacity = "0.85");
    btn.onmouseout = () => (btn.style.opacity = "1");
  }

  // Prev button
  prevBtn = document.createElement("button");
  prevBtn.id = "prevHighlightBtn";
  prevBtn.textContent = "Prev";
  styleNavButton(prevBtn, "left");
  prevBtn.addEventListener("click", () => {
    if (highlightElements.length === 0) return;
    currentIndex = (currentIndex - 1 + highlightElements.length) % highlightElements.length;
    focusHighlight(currentIndex);
  });
  document.body.appendChild(prevBtn);

  // Next button
  nextBtn = document.createElement("button");
  nextBtn.id = "nextHighlightBtn";
  nextBtn.textContent = "Next";
  styleNavButton(nextBtn, "right");
  nextBtn.addEventListener("click", () => {
    if (highlightElements.length === 0) return;
    currentIndex = (currentIndex + 1) % highlightElements.length;
    focusHighlight(currentIndex);
  });
  document.body.appendChild(nextBtn);
}
function updateCounter() {
  if (nextBtn && highlightElements.length > 0) {
    nextBtn.textContent = `Next (${currentIndex + 1}/${highlightElements.length})`;
  }
  if (prevBtn && highlightElements.length > 0) {
    prevBtn.textContent = `Prev (${currentIndex + 1}/${highlightElements.length})`;
  }
}

function clearHighlights() {
  document.querySelectorAll(".privacy-highlight").forEach(m => {
    m.replaceWith(m.textContent);
  });
  document.querySelectorAll(".privacy-sentence").forEach(m => {
    m.replaceWith(m.textContent);
  });
  if (nextBtn) { nextBtn.remove(); nextBtn = null; }
  if (prevBtn) { prevBtn.remove(); prevBtn = null; }
}