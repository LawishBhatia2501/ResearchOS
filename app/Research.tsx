import { useState, useEffect, useRef } from "react";
import {
  ArrowUp,
  ChevronRight,
  X,
  BookOpen,
  LoaderCircle,
  Check,
  Network,
  ExternalLink,
  Copy,
  Bookmark,
  Download,
  Share2,
  ListChecks,
  MessageSquare,
  Table2,
  Plus,
  TriangleAlert,
  FileText,
  ArrowRight,
  FileSearch,
} from "lucide-react";
import { Detail, Source, Claim, api, day, working } from "./data";

export function Progress({
  run,
  act,
}: {
  run: Detail;
  act: (action: string, data?: object) => void;
}) {
  const [plan, set] = useState<string[]>(run.plan || []);
  const review = run.status === "review";
  const waiting = working(run);
  const failed = !waiting && !review;
  return (
    <main className="inner process">
      <span className="eyebrow">
        <FileSearch />
        {run.mode}
      </span>
      <h1>{run.question}</h1>
      <section className="sheet">
        {review ? (
          <>
            <h2>Review your research plan</h2>
            <p>
              Adjust the queries before sending them to{" "}
              {run.channel === "Web"
                ? "Wikipedia and Wikibooks"
                : run.channel === "Papers"
                  ? "Crossref, Europe PMC and arXiv"
                  : "Wikipedia, Wikibooks, Crossref, Europe PMC and arXiv"}
              . If coverage is thin, the agent may also search a shorter version
              of the first query.
            </p>
            {plan.map((s, i) => (
              <div className="planRow" key={i}>
                <span>{i + 1}</span>
                <input
                  value={s}
                  aria-label={"Search " + (i + 1)}
                  maxLength={180}
                  onChange={(e) =>
                    set(plan.map((p, j) => (i === j ? e.target.value : p)))
                  }
                />
                <button
                  className="icon"
                  aria-label="Remove query"
                  disabled={plan.length <= 1}
                  onClick={() => set(plan.filter((_, j) => i !== j))}
                >
                  <X />
                </button>
              </div>
            ))}
            {plan.length < 4 && (
              <button className="subtle" onClick={() => set([...plan, ""])}>
                <Plus /> Add query
              </button>
            )}
          </>
        ) : failed ? (
          <>
            <h2>
              {run.status === "error" ? "Research paused" : "Research stopped"}
            </h2>
            <p>{run.step}</p>
          </>
        ) : (
          <>
            <div className="between">
              <h2>
                <LoaderCircle className="spin" />
                {run.step}
              </h2>
              <span>{run.progress}%</span>
            </div>
            <div className="progress">
              <i style={{ width: run.progress + "%" }} />
            </div>
            <p>
              Local AI can take a few minutes. Keep the server running. You can
              switch to another page while it works.
            </p>
            {run.events?.slice(0, -1).map((s, i) => (
              <div className="event" key={i}>
                <Check />
                {s}
              </div>
            ))}
          </>
        )}
        <div className="end">
          {failed ? (
            <button className="primary" onClick={() => act("retry")}>
              Try again
            </button>
          ) : (
            <button className="soft" onClick={() => act("stop")}>
              Stop research
            </button>
          )}
          {review && (
            <button
              className="primary"
              onClick={() => act("approve", { plan })}
            >
              Start research <ArrowRight />
            </button>
          )}
        </div>
      </section>
    </main>
  );
}

function Reference({ refData: r, n }: { refData: Source; n: number }) {
  return (
    <div className="passage">
      <span className="eyebrow">
        [{n}] {r.kind} {r.year} {r.page ? "· Page " + r.page : ""}
      </span>
      <h3>
        {r.url ? (
          <a href={r.url} target="_blank" rel="noreferrer">
            {r.title} <ExternalLink size={14} />
          </a>
        ) : (
          r.title
        )}
      </h3>
      {r.author && <small>{r.author}</small>}
      <blockquote>{r.text}</blockquote>
      {(r.kind === "Wikipedia" || r.kind === "Wikibooks") && (
        <small>
          {r.kind} contributors ·{" "}
          <a
            target="_blank"
            rel="noreferrer"
            href="https://creativecommons.org/licenses/by-sa/4.0/"
          >
            CC BY-SA 4.0
          </a>
        </small>
      )}
    </div>
  );
}

function Finding({
  item,
  inspect,
}: {
  item: Claim;
  inspect: (n: number) => void;
}) {
  return (
    <div className="finding">
      {item.text}{" "}
      {item.refs.map((n) => (
        <button
          className="cite"
          aria-label={"Inspect citation " + n}
          key={n}
          onClick={() => inspect(n)}
        >
          {n}
        </button>
      ))}{" "}
      {["Review", "Possible conflict"].includes(item.check) && (
        <span className="flag">
          <TriangleAlert size={13} />{" "}
          {item.check === "Review" ? "Review citation" : item.check}
        </span>
      )}
    </div>
  );
}

function MapView({ r, open }: { r: Detail; open: (n: number) => void }) {
  const used = [...new Set(r.findings.flatMap((l) => l.refs))];
  const W = 620,
    H = Math.max(290, Math.max(used.length, r.findings.length) * 80 + 60);
  const y = (i: number, l: number) => (H * (i + 1)) / (l + 1);
  const [focus, set] = useState<number>(0);
  return (
    <>
      <p>
        Select a finding to trace its citations. Select a source to see its
        text.
      </p>
      <div className="graph">
        <svg viewBox={"0 0 " + W + " " + H}>
          {r.findings.map((f, i) =>
            f.refs.map((n) => (
              <path
                key={i + "-" + n}
                d={
                  "M180 " +
                  y(i, r.findings.length) +
                  " C330 " +
                  y(i, r.findings.length) +
                  ", 270 " +
                  y(used.indexOf(n), used.length) +
                  ", 423 " +
                  y(used.indexOf(n), used.length)
                }
                stroke="var(--green)"
                strokeWidth={focus === i ? 3 : 1.5}
                strokeOpacity={focus === i ? 1 : 0.28}
                fill="none"
              />
            )),
          )}
          {r.findings.map((f, i) => (
            <g
              tabIndex={0}
              role="button"
              key={i}
              onClick={() => set(i)}
              onKeyDown={(e) => e.key === "Enter" && set(i)}
            >
              <rect
                x={6}
                y={y(i, r.findings.length) - 24}
                rx="10"
                width="178"
                height="48"
                fill={focus === i ? "var(--solid)" : "var(--tint)"}
              />
              <text
                x="29"
                y={y(i, r.findings.length) + 6}
                fill={focus === i ? "white" : "var(--ink)"}
              >
                Finding {i + 1}
              </text>
            </g>
          ))}
          {used.map((n, i) => (
            <g
              key={n}
              tabIndex={0}
              role="button"
              onClick={() => open(n)}
              onKeyDown={(e) => e.key === "Enter" && open(n)}
            >
              <rect
                x={417}
                y={y(i, used.length) - 24}
                rx="10"
                width="198"
                height="48"
                stroke="var(--line)"
                fill={
                  r.findings[focus].refs.includes(n)
                    ? "var(--tint)"
                    : "var(--panel)"
                }
              />
              <text fill="var(--ink)" x={429} y={y(i, used.length) + 6}>
                [{n}] {r.refs[n - 1].kind}
              </text>
            </g>
          ))}
        </svg>
      </div>
      <Finding item={r.findings[focus]} inspect={open} />
    </>
  );
}

export function Report({
  run: r,
  act,
  shared = false,
  refresh,
  fail,
}: {
  run: Detail;
  act: (action: string, data?: object) => void;
  shared?: boolean;
  refresh: () => Promise<void>;
  fail: (msg: string) => void;
}) {
  const [tab, select] = useState(r.mode === "Compare" ? "Compare" : "Report"),
    [refNo, inspect] = useState(0),
    [popup, show] = useState(""),
    [query, ask] = useState(""),
    [waiting, wait] = useState(false),
    [copied, copy] = useState(false);
  const chat = useRef<HTMLFormElement>(null);
  const allRefs = [...r.refs, ...(r.chat_refs ?? [])];
  const url =
    typeof window === "undefined" ? "" : location.origin + "/#share/" + r.share;
  useEffect(() => {
    if (tab === "Ask") chat.current?.scrollIntoView({ block: "nearest" });
  }, [r.chat?.length, tab, waiting]);
  useEffect(() => {
    const close = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        show("");
        inspect(0);
      }
    };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, []);
  async function submit() {
    if (!query.trim() || waiting) return;
    wait(true);
    try {
      await api("runs/" + r.id + "/ask", { question: query });
      ask("");
      await refresh();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  const tabs = [
    ["Report", BookOpen],
    ["Evidence", ListChecks],
    ["Compare", Table2],
    ["Graph", Network],
    ...(!shared ? [["Ask", MessageSquare]] : []),
  ] as [string, typeof Network][];
  return (
    <main className="inner result">
      <div className="between">
        <span className="eyebrow">
          {r.example ? "Example report" : r.mode} · {r.refs.length} passages{" "}
          {!r.example && "· " + day(r.created)}
        </span>
        {!shared && (
          <div className="tools">
            <button
              className="icon"
              title="Bookmark"
              aria-label="Bookmark report"
              onClick={() => act("star")}
            >
              <Bookmark fill={r.star ? "currentColor" : "none"} />
            </button>
            <button
              className="icon"
              title="Share"
              aria-label="Share report"
              onClick={() => show("share")}
            >
              <Share2 />
            </button>
            <button className="soft" onClick={() => show("export")}>
              <Download /> Export
            </button>
          </div>
        )}
      </div>
      <h1>{r.question}</h1>
      <div className="tabs">
        {tabs.map(([name, Icon]) => (
          <button
            className={tab === name ? "on" : ""}
            key={name}
            onClick={() => select(name)}
          >
            <Icon />
            {name}
          </button>
        ))}
      </div>
      <div className="resultBody">
        <article>
          {tab === "Report" && (
            <>
              <h2>Key findings</h2>
              {r.findings.map((f, i) => (
                <div key={i}>
                  {f.check === "Excerpt" && (
                    <small className="eyebrow">Direct excerpt</small>
                  )}
                  <Finding item={f} inspect={inspect} />
                </div>
              ))}
              {!r.example && (
                <div className="notice">
                  Generated locally with Qwen. DeBERTa checks whether each
                  excerpt supports its claim. Verify claims against the original
                  sources.
                </div>
              )}
              {r.coverage && <p className="coverage">{r.coverage}</p>}
              {r.plan && (
                <details>
                  <summary>Research plan and activity</summary>
                  <ul>
                    {r.plan.map((x, i) => (
                      <li key={i}>{x}</li>
                    ))}
                  </ul>
                  {r.events?.map((s, i) => (
                    <div key={i} className="event">
                      <Check />
                      {s}
                    </div>
                  ))}
                </details>
              )}
              {!shared && (
                <button className="soft" onClick={() => select("Ask")}>
                  <MessageSquare /> Ask a follow-up <ArrowRight />
                </button>
              )}
            </>
          )}
          {tab === "Graph" && <MapView r={r} open={inspect} />}
          {tab === "Evidence" && (
            <>
              <h2>Evidence checks</h2>
              <p>
                A match means the model found support in the cited passage.
                ResearchOS compares numbers and units without converting them.
                If a measurement is uncertain, you’ll see a direct excerpt. Open
                the source to check the context.
              </p>
              {r.findings.map((f, i) => (
                <div key={i} className="audit">
                  <span className="eyebrow">{f.check}</span>
                  <Finding item={f} inspect={inspect} />
                  {f.refs.map((n) => (
                    <Reference key={n} refData={r.refs[n - 1]} n={n} />
                  ))}
                </div>
              ))}
            </>
          )}
          {tab === "Compare" && (
            <>
              <h2>Compare sources</h2>
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Source</th>
                      <th>Evidence</th>
                    </tr>
                  </thead>
                  <tbody>
                    {r.refs.map((p, i) => (
                      <tr key={i}>
                        <td>
                          <button onClick={() => inspect(i + 1)}>
                            [{i + 1}] {p.title}
                          </button>
                          <small>
                            {p.kind} {p.year}
                          </small>
                        </td>
                        <td>
                          {p.text.slice(0, 295)}
                          {p.text.length > 295 ? "…" : ""}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
          {tab === "Ask" && (
            <>
              <h2>Ask your sources</h2>
              <p>
                Follow-ups use this report’s research material and stay local.
              </p>
              {r.chat?.map((a, i) => (
                <div className="chat" key={i}>
                  <strong>{a.question}</strong>
                  {a.lines.length ? (
                    <>
                      {a.lines.map((f, j) =>
                        f.check === "Excerpt" ? (
                          <div key={j}>
                            <small className="eyebrow">Direct excerpt</small>
                            <Finding item={f} inspect={inspect} />
                          </div>
                        ) : (
                          <Finding key={j} item={f} inspect={inspect} />
                        ),
                      )}
                      {Array.from(
                        new Set(
                          a.lines
                            .filter((line) => line.check !== "Excerpt")
                            .flatMap((line) => line.refs),
                        ),
                      ).map((n) => {
                        const source = allRefs[n - 1];
                        return (
                          <blockquote key={n}>
                            <button
                              className="quoteSource"
                              onClick={() => inspect(n)}
                            >
                              [{n}] {source.title}{" "}
                              {source.page ? "· p. " + source.page : ""}
                            </button>
                            {source.text}
                          </blockquote>
                        );
                      })}
                    </>
                  ) : (
                    <p>
                      I couldn’t find enough evidence to give a cited answer.
                      Try a more specific question.
                    </p>
                  )}
                </div>
              ))}
              {waiting && (
                <p>
                  <LoaderCircle className="spin" /> Checking the evidence…
                </p>
              )}
              <form
                ref={chat}
                className="ask"
                onSubmit={(e) => {
                  e.preventDefault();
                  submit();
                }}
              >
                <input
                  minLength={2}
                  maxLength={400}
                  value={query}
                  placeholder="Ask a follow-up…"
                  aria-label="Ask a follow-up"
                  onChange={(e) => ask(e.target.value)}
                />
                <button
                  className="go"
                  disabled={waiting || query.trim().length < 2}
                  aria-label="Send question"
                >
                  <ArrowUp />
                </button>
              </form>
            </>
          )}
        </article>
        <aside className="references">
          <h3>Sources</h3>
          {(tab === "Ask" ? allRefs : r.refs).map((p, i) => (
            <button key={i} onClick={() => inspect(i + 1)}>
              <span className="cite">{i + 1}</span>
              <span>
                {p.title}
                <small>
                  {p.kind} {p.year} {p.page ? "· p. " + p.page : ""}
                </small>
              </span>
              <ChevronRight />
            </button>
          ))}
        </aside>
      </div>
      {(refNo > 0 || popup) && (
        <div
          className="veil"
          onClick={() => {
            inspect(0);
            show("");
          }}
        >
          <div
            className="dialog"
            role="dialog"
            aria-modal="true"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              autoFocus
              className="icon close"
              aria-label="Close"
              onClick={() => {
                inspect(0);
                show("");
              }}
            >
              <X />
            </button>
            {refNo > 0 ? (
              <Reference refData={allRefs[refNo - 1]} n={refNo} />
            ) : popup === "export" ? (
              <>
                <h2>Export report</h2>
                <p>
                  Includes the original report sources. Private chat is
                  excluded.
                </p>
                {Object.entries({
                  pdf: "PDF report",
                  docx: "Word document",
                  md: "Markdown",
                  csv: "Evidence table · CSV",
                  bib: "References · BibTeX",
                }).map(([ext, name]) => (
                  <a
                    className="option"
                    key={ext}
                    download
                    href={"/api/runs/" + r.id + "/export/" + ext}
                  >
                    <FileText />
                    {name}
                    <Download />
                  </a>
                ))}
              </>
            ) : (
              <>
                <h2>Share this report</h2>
                <p>
                  Anyone who can reach this server with the link can view the
                  report and its evidence, including excerpts from your files.
                  Follow-up messages and passages found only in chat stay
                  private.
                </p>
                {r.share ? (
                  <>
                    <input
                      readOnly
                      onClick={(e) => e.currentTarget.select()}
                      value={url}
                    />
                    <div className="end">
                      <button
                        className="soft"
                        onClick={() => {
                          act("unshare");
                          copy(false);
                        }}
                      >
                        Revoke
                      </button>
                      <button
                        className="primary"
                        onClick={async () => {
                          try {
                            await navigator.clipboard.writeText(url);
                            copy(true);
                          } catch {
                            fail("Select and copy the link above.");
                          }
                        }}
                      >
                        <Copy />
                        {copied ? "Copied" : "Copy link"}
                      </button>
                    </div>
                  </>
                ) : (
                  <button className="primary" onClick={() => act("share")}>
                    Create link
                  </button>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </main>
  );
}
