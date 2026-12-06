// Minimal, safe markdown renderer for AI agronomist output (headings, bullets, bold).
function inline(text) {
  const parts = text.split(/(\*\*[^*]+\*\*|\*[^*\s][^*]*\*)/g);
  return parts.map((p, i) => {
    if (p.startsWith("**") && p.endsWith("**")) return <strong key={i}>{p.slice(2, -2)}</strong>;
    if (p.startsWith("*") && p.endsWith("*") && p.length > 2) return <em key={i}>{p.slice(1, -1)}</em>;
    return p;
  });
}

export default function Markdown({ text }) {
  const lines = (text || "").split("\n");
  const out = [];
  let list = [];
  const flush = () => { if (list.length) { out.push(<ul key={`u${out.length}`}>{list}</ul>); list = []; } };
  lines.forEach((raw, i) => {
    const line = raw.trim();
    if (!line) { flush(); return; }
    const h = line.match(/^#{1,4}\s+(.*)/);
    const b = line.match(/^([-*•]|\d+[.)])\s+(.*)/);
    if (h) { flush(); out.push(<h3 key={i}>{inline(h[1].replace(/\*\*/g, ""))}</h3>); }
    else if (b) list.push(<li key={i}>{inline(b[2])}</li>);
    else { flush(); out.push(<p key={i}>{inline(line)}</p>); }
  });
  flush();
  return <div className="prose-ai">{out}</div>;
}
