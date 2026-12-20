// The HTML export leaves heading numbers and theorem references to the browser.
// Follow nLab's page_helper.js and thm_numbering.js without loading wiki scripts.
(() => {
  document.getElementById("print-article")?.addEventListener("click", () => window.print());
  const article = document.getElementById("revision");
  if (!article) return;

  // Native MathML treats annotations as metadata. In some nLab tables the
  // SVG annotation *is* the entire cell, so give it a visible MathML parent.
  for (const svg of article.querySelectorAll("semantics > annotation-xml:only-child > svg:only-child")) {
    const cell = document.createElementNS("http://www.w3.org/1998/Math/MathML", "mtext");
    svg.parentNode.replaceWith(cell);
    svg.style.margin = "0";
    svg.style.display = "inline-block";
    cell.append(svg);
  }

  // Chromium drops foreignObject labels inside SVG <use> instances. Expand
  // the nLab's translated groups locally, leaving ordinary symbols alone.
  for (const source of article.querySelectorAll("svg defs > g[id]")) {
    if (!source.querySelector("foreignObject math") ||
        source.querySelector("[id], use, script, image, iframe, object, embed")) continue;
    for (const use of source.ownerSVGElement.querySelectorAll("use")) {
      if (use.href.baseVal !== "#" + source.id || use.closest("defs")) continue;
      const copy = source.cloneNode(true);
      copy.removeAttribute("id");
      const move = `translate(${use.x.baseVal.value} ${use.y.baseVal.value})`;
      copy.setAttribute("transform", [use.getAttribute("transform"), move,
        source.getAttribute("transform")].filter(Boolean).join(" "));
      use.replaceWith(copy);
    }
  }

  const numbers = new Map();
  let section = 0;
  let statement = 0;
  for (const heading of article.querySelectorAll("h2, div > h6")) {
    if (heading.closest(".toc.clickDown")) continue;
    if (heading.localName === "h2") {
      heading.prepend(`${++section}. `);
      statement = 0;
      if (heading.id) numbers.set(heading.id, section);
      continue;
    }

    // The numbered environments share a counter, reset at each h2.
    const block = heading.parentElement;
    if (!/(?:^|\s)(?:num_|un_|proof\b)/.test(block.className)) continue;
    const label = document.createElement("span");
    label.className = "theorem_label";
    if (heading.id) label.id = heading.id;
    label.append(...heading.childNodes);
    if (/\bnum_(theorem|lemma|prop|cor|defn|example|note|remark)\b/.test(block.className)) {
      const number = `${section}.${++statement}`;
      label.append(` ${number}`);
      if (block.id) numbers.set(block.id, number);
      if (label.id) numbers.set(label.id, number);
    }

    let paragraph = heading.nextElementSibling;
    if (paragraph?.localName !== "p") {
      paragraph = document.createElement("p");
      heading.after(paragraph);
    }
    paragraph.prepend(label, ". ");
    heading.remove();
  }

  for (const link of article.querySelectorAll('.maruku_toc a[href^="#"], a.maruku-ref[href^="#"]')) {
    const number = numbers.get(link.getAttribute("href").slice(1));
    if (!number) continue;
    if (link.classList.contains("maruku-ref")) link.textContent = number;
    else link.prepend(`${number}. `);
  }

  for (const proof of article.querySelectorAll("div.proof")) {
    let end = proof.lastElementChild;
    if (end?.localName !== "p") {
      end = document.createElement("p");
      end.className = "tombstone";
      proof.append(end);
    }
    end.append("\u00a0\u00a0▮");
  }

  // Native MathML handles display. Double-click a formula to inspect its TeX.
  article.addEventListener("dblclick", event => {
    const tex = event.target.closest("math")?.querySelector('annotation[encoding="application/x-tex"]');
    if (!tex) return;
    const dialog = document.createElement("dialog");
    dialog.setAttribute("aria-label", "TeX source");
    const source = document.createElement("pre");
    source.textContent = tex.textContent;
    const close = document.createElement("button");
    close.textContent = "Close";
    close.addEventListener("click", () => dialog.close());
    dialog.append(source, close);
    document.body.append(dialog);
    dialog.addEventListener("close", () => dialog.remove());
    dialog.showModal();
  });
})();
