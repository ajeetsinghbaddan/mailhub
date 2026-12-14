import { useMemo, useRef, useState } from "react";
import { ImageIcon } from "./icons.jsx";

const REMOTE_CONTENT = /(src|background)\s*=\s*["']?\s*https?:|url\(\s*["']?\s*https?:/i;
const HAS_QUOTE = /class\s*=\s*["'][^"']*gmail_quote/i;

export default function EmailFrame({ html, attachments }) {
  const [showImages, setShowImages] = useState(false);
  const [showQuoted, setShowQuoted] = useState(false);
  const [height, setHeight] = useState(150);
  const frameRef = useRef(null);

  const hasRemoteImages = useMemo(() => REMOTE_CONTENT.test(html), [html]);
  const hasQuote = useMemo(() => HAS_QUOTE.test(html), [html]);

  const srcDoc = useMemo(() => {
    const byCid = Object.fromEntries(
      attachments.filter((a) => a.content_id).map((a) => [a.content_id, `/api/attachments/${a.id}`])
    );
    const body = html.replace(/(["'(])cid:([^"')\s]+)/gi, (match, q, cid) =>
      byCid[cid] ? q + byCid[cid] : match
    );

    const imgSrc = showImages ? "'self' data: https: http:" : "'self' data:";
    const csp = `default-src 'none'; img-src ${imgSrc}; style-src 'unsafe-inline'; font-src data:;`;
    const hideQuotes = showQuoted ? "" : ".gmail_quote { display: none !important; }";

    return `<!doctype html><html><head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="${csp}">
<base target="_blank">
<style>
  body { margin: 0; padding: 16px; font-family: system-ui, sans-serif; font-size: 14px; color: #222; overflow-wrap: anywhere; }
  img { max-width: 100%; height: auto; }
  table { max-width: 100%; }
  ${hideQuotes}
</style>
</head><body>${body}</body></html>`;
  }, [html, attachments, showImages, showQuoted]);

  const fitHeight = () => {
    const doc = frameRef.current?.contentDocument;
    if (doc) setHeight(doc.documentElement.scrollHeight + 4);
  };

  return (
    <div>
      {hasRemoteImages && !showImages && (
        <button className="images-banner" onClick={() => setShowImages(true)}>
          <ImageIcon size={15} /> Remote images blocked for privacy. Show images
        </button>
      )}
      <div className="frame-wrap">
        <iframe
          ref={frameRef}
          title="Email content"
          sandbox="allow-same-origin allow-popups allow-popups-to-escape-sandbox"
          srcDoc={srcDoc}
          onLoad={fitHeight}
          style={{ width: "100%", height, border: 0, display: "block" }}
        />
      </div>
      {hasQuote && (
        <button type="button" className="quote-toggle" onClick={() => setShowQuoted(!showQuoted)}
                title={showQuoted ? "Hide quoted text" : "Show quoted text"}>
          •••
        </button>
      )}
    </div>
  );
}