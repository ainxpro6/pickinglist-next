const DEFAULT_TARGET_URL = "https://pickinglist-next.vercel.app";

function isValidDestyPdfUrl(rawUrl) {
  try {
    const parsed = new URL(rawUrl);
    if (parsed.protocol !== "https:") return false;
    const isDestyHost =
      parsed.hostname.startsWith("desty-upload-indonesia") ||
      parsed.hostname.endsWith(".aliyuncs.com");
    const isPdf = parsed.pathname.toLowerCase().endsWith(".pdf") || rawUrl.toLowerCase().includes(".pdf");
    return isDestyHost && isPdf;
  } catch {
    return false;
  }
}

// Listen for the extension icon click
chrome.action.onClicked.addListener((tab) => {
  if (!tab.url) return;

  const url = tab.url.trim();

  if (isValidDestyPdfUrl(url)) {
    chrome.storage.sync.get({ targetUrl: DEFAULT_TARGET_URL }, (items) => {
      let targetAppUrl = (items.targetUrl || DEFAULT_TARGET_URL).trim();

      if (targetAppUrl.endsWith("/")) {
        targetAppUrl = targetAppUrl.slice(0, -1);
      }

      const redirectUrl = `${targetAppUrl}/?pdf_url=${encodeURIComponent(url)}`;

      chrome.tabs.create({
        url: redirectUrl,
        index: tab.index + 1,
        active: true,
      });
    });
  } else {
    chrome.notifications.create({
      type: "basic",
      iconUrl: "icon.png",
      title: "Picking List App",
      message: "Halaman ini bukan PDF Desty Omni yang valid! Buka file PDF Desty lalu klik ikon lagi.",
      priority: 2,
    });
  }
});
