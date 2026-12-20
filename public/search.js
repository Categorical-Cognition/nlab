// Only the search page needs these indexes. All matches use local page IDs.
(() => {
  const results = document.getElementById("search-results");
  if (!results) return;
  const query = (new URLSearchParams(location.search).get("query") || "").trim().slice(0, 240);
  const input = document.getElementById("searchField");
  input.value = query;
  if (!query) {
    results.textContent = "Enter a title, alias or words from an article.";
    input.focus();
    return;
  }

  function index(file) {
    return fetch("/search-index/" + file + ".json").then(response => {
      if (!response.ok) throw new Error("Search index unavailable");
      return response.json();
    });
  }

  function fold(text) {
    return text.normalize("NFC").trim().replace(/\s+/g, " ").toLowerCase();
  }

  function url(id) {
    return "/p/" + Number(id) + "/";
  }

  function display(heading, ids, titles) {
    const label = document.createElement("h2");
    label.textContent = heading;
    const list = document.createElement("ul");
    list.className = "directory";
    for (const id of ids) {
      const item = document.createElement("li");
      const link = document.createElement("a");
      link.href = url(id);
      link.textContent = titles[id];
      link.className = "existingWikiWord";
      item.append(link);
      list.append(item);
    }
    results.append(label, list);
  }

  // Reverse the document ID gap and frequency encoding in static_search.py.
  function postings(entries) {
    let id = 0;
    const frequencies = new Map();
    for (const value of entries) {
      id += Math.floor(value / 16);
      frequencies.set(id, value % 16 + 1);
    }
    return frequencies;
  }

  async function bodyMatches(term, seen) {
    const plain = term.normalize("NFD").replace(/\p{M}/gu, "");
    const words = [...new Set(plain.match(/[\p{L}\p{N}]+/gu))];
    if (!words.length) return [];
    const shards = new Map();
    const lists = await Promise.all(words.map(async word => {
      const bucket = [...word].reduce((sum, letter) => sum + letter.codePointAt(0), 0) % 128;
      if (!shards.has(bucket)) shards.set(bucket, index(bucket));
      const shard = await shards.get(bucket);
      return postings(Object.hasOwn(shard, word) ? shard[word] : []);
    }));
    lists.sort((a, b) => a.size - b.size);
    if (!lists[0].size) return [];

    // Match every term. Favor rare terms and pages where the words occur
    // repeatedly, with a length adjustment so huge bibliographies don't win.
    const lengths = await index("lengths");
    const count = Object.keys(lengths).length;
    const weights = lists.map(list => Math.log(1 + count / list.size));
    const scores = [];
    for (const id of lists[0].keys()) {
      if (seen.has(id) || !lists.every(list => list.has(id))) continue;
      const score = lists.reduce((sum, list, i) => {
        const tf = list.get(id);
        return sum + weights[i] * tf / (tf + 0.5 + lengths[id] / 1000);
      }, 0);
      scores.push({id, score});
    }
    return scores.sort((a, b) => b.score - a.score).map(row => row.id);
  }

  async function search() {
    results.textContent = "Searching…";
    const [titles, aliases] = await Promise.all([index("titles"), index("aliases")]);
    const names = Object.entries(titles).map(([id, name]) => [name, Number(id)]);
    const term = fold(query);
    const matches = [];
    let exact, insensitive;
    for (const [entries, priority] of [[names, 0], [Object.entries(aliases), 2]]) {
      for (const [name, id] of entries) {
        if (name === query) exact ??= id;
        const folded = fold(name);
        if (folded === term) insensitive ??= id;
        const pos = folded.indexOf(term);
        if (pos >= 0) matches.push({id, name, rank: priority + (pos > 0 ? 1 : 0)});
      }
    }
    if (exact || insensitive) {
      location.replace(url(exact || insensitive) + location.hash);
      return;
    }

    matches.sort((a, b) => a.rank - b.rank || a.name.length - b.name.length ||
      a.name.localeCompare(b.name));
    const seen = new Set(matches.map(match => match.id));
    const limit = 200;
    results.replaceChildren();
    if (seen.size) {
      display("Titles and aliases", [...seen].slice(0, limit), titles);
      if (seen.size >= limit) return;
    }
    const status = document.createElement("p");
    status.textContent = "Searching article text…";
    results.append(status);
    const body = await bodyMatches(term, seen);
    status.remove();
    if (body.length) display("Articles containing all search terms", body.slice(0, limit - seen.size), titles);
    else if (!seen.size) results.textContent = "No matches found. Try a shorter query.";
  }

  search().catch(() => {
    const status = results.querySelector("p") || results;
    status.textContent = "The search index could not be loaded. Reload the page to try again.";
  });
})();
