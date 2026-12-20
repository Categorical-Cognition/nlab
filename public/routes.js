// Preserve in-page targets even when a title is an alias or includes a slash.
(() => {
  const direct = document.getElementById("article-destination");
  if (direct) {
    location.replace(direct.getAttribute("href") + location.hash);
    return;
  }
  const match = location.pathname.match(/^\/nlab\/(?:show|published|print)\/(.+?)\/?$/);
  if (match) {
    try {
      const name = decodeURIComponent(match[1].replace(/\+/g, " "));
      location.replace("/nlab/search/?query=" + encodeURIComponent(name) + location.hash);
    } catch {
      // A malformed bookmark still gets the normal search form.
    }
  }
})();
