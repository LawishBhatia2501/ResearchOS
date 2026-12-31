"use client";
import { useEffect, useRef, useState } from "react";
import {
  Plus,
  House,
  LibraryBig,
  Bookmark,
  Folder,
  Paperclip,
  Search,
  X,
  Check,
  Clock3,
  Moon,
  Sun,
  PanelLeft,
  ChevronDown,
  ArrowUp,
  ArrowRight,
  ChevronRight,
  FileText,
  Files,
  Globe,
  GraduationCap,
  GitCompare,
  BookOpen,
  LoaderCircle,
  Trash2,
  Ellipsis,
  Settings2,
  Sparkles,
  LogOut,
  UserRound,
  FolderInput,
  Upload,
  Telescope,
} from "lucide-react";
import { Home, Detail, Run, api, day, working } from "./data";
import { Progress, Report } from "./Research";

const modes = [
  {
    label: "Deep research",
    icon: Telescope,
    info: "Review a plan, then search across sources",
  },
  {
    label: "Quick search",
    icon: Search,
    info: "Search immediately without plan review",
  },
  {
    label: "Academic",
    icon: GraduationCap,
    info: "Explore published abstracts and preprints",
  },
  {
    label: "Documents",
    icon: Files,
    info: "Search only the files you attach",
  },
  {
    label: "Compare",
    icon: GitCompare,
    info: "Compare evidence in a side-by-side table",
  },
];
const channels = [
  ["All", "All sources", "Web articles and paper abstracts"],
  ["Papers", "Papers", "Research articles and preprints"],
  ["Web", "Web", "Wikipedia and Wikibooks"],
  ["Files", "My files", "Use attachments only"],
];
const items = [
  ["Home", House],
  ["Library", LibraryBig],
  ["Bookmarks", Bookmark],
  ["Documents", Files],
] as const;
const colors = ["#28877d", "#d49459", "#9275c9", "#629ac9"];
const exampleTopics = ["Environment", "Space", "Neuroscience"];
const empty: Home = {
  name: null,
  runs: [],
  spaces: [],
  docs: [],
  ready: false,
  hosted: false,
};
const art = (r: Run) =>
  r.question.includes("forests") ? 0 : r.question.includes("planet") ? 1 : 2;
function getRoute() {
  return location.hash.slice(1) || "Home";
}
function Status({ r }: { r: Run }) {
  return (
    <small className={working(r) || r.status === "review" ? "activeText" : ""}>
      {working(r) ? (
        <>
          <LoaderCircle className="spin" /> {r.step}
        </>
      ) : r.status === "review" ? (
        "Review plan"
      ) : r.status === "done" ? (
        <>
          {r.example ? exampleTopics[art(r)] : r.mode}
          <i /> {r.count} passages
        </>
      ) : r.status === "error" ? (
        "No report"
      ) : (
        "Stopped"
      )}
    </small>
  );
}
export default function Page() {
  const [updates, tick] = useState(0);
  const [home, setHome] = useState<Home>(empty),
    [route, setRoute] = useState("Home"),
    [ready, init] = useState(false),
    [space, setSpace] = useState(""),
    [detail, setDetail] = useState<Detail>(),
    [error, fail] = useState(""),
    [mobile, drawer] = useState(false),
    [small, collapse] = useState(false),
    [dark, theme] = useState(false);
  const [modal, show] = useState(""),
    [menu, drop] = useState(""),
    [query, ask] = useState(""),
    [mode, choose] = useState("Deep research"),
    [channel, select] = useState("All"),
    [selected, attach] = useState<string[]>([]),
    [filter, search] = useState(""),
    [name, rename] = useState(""),
    [password, pass] = useState(""),
    [busy, setBusy] = useState(false),
    [target, mark] = useState(""),
    [loading, load] = useState(false);
  const text = useRef<HTMLTextAreaElement>(null),
    file = useRef<HTMLInputElement>(null);
  const runId = route.startsWith("run/") ? route.slice(4) : "",
    shared = route.startsWith("share/");
  const active = home.spaces.find((s) => s.id === space) || home.spaces[0];
  const personal = home.spaces[0]?.id;
  const inFlight = useRef(new Set<string>());
  const maxMB = home.hosted ? 4 : 12;
  const chosen = modes.find((m) => m.label === mode)!;
  const docs = home.docs.filter((d) => d.space === active?.id);
  const recent = home.runs.filter((r) => !r.example && r.space === active?.id);
  const visible = home.runs.filter((r) =>
    route === "Bookmarks"
      ? !!r.star
      : route === "Examples"
        ? r.example
        : route === "Workspace"
          ? r.space === active?.id && !r.example
          : true,
  );
  const matches = (s: string) =>
    s.toLowerCase().includes(filter.trim().toLowerCase());
  const title = shared
    ? "Shared report"
    : runId
      ? "Research"
      : route === "Workspace"
        ? active?.name
        : route;
  const selectedRun = home.runs.find((r) => r.id === target);
  const job =
    detail && (detail.id === runId || (shared && !detail.id))
      ? detail
      : undefined;
  function go(to: string) {
    drawer(false);
    search("");
    drop("");
    show("");
    fail("");
    if (getRoute() !== to) location.hash = to;
    else window.scrollTo(0, 0);
  }
  function fresh() {
    go("Home");
    ask("");
    choose("Deep research");
    select("All");
    attach([]);
    setTimeout(() => text.current?.focus(), 80);
  }
  function swap(s: string) {
    setSpace(s);
    localStorage.setItem("space", s);
    attach([]);
    select("All");
    choose("Deep research");
    ask("");
    drop("");
  }
  function open(key: string, id = "") {
    show(key);
    drop("");
    mark(id);
    rename("");
    pass("");
    search("");
    drawer(false);
  }
  function toggle(id: string) {
    drop(menu === id ? "" : id);
  }
  async function sync() {
    const data = await api<Home>("home");
    setHome(data);
    setSpace((old) =>
      data.spaces.some((s) => s.id === old) ? old : data.spaces[0].id,
    );
  }
  async function refresh() {
    if (runId || shared) {
      const updated = await api<Detail>(
        shared ? "shared/" + route.slice(6) : "runs/" + runId,
      );
      if (getRoute() === route) setDetail(updated);
    }
    if (!shared) await sync();
  }
  async function task(fn: () => Promise<void>) {
    if (busy) return;
    fail("");
    setBusy(true);
    try {
      await fn();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    const hash = () => {
      setDetail(undefined);
      setRoute(getRoute());
      show("");
      search("");
      fail("");
      window.scrollTo(0, 0);
    };
    hash();
    theme(localStorage.getItem("theme") === "dark");
    setSpace(localStorage.getItem("space") || "");
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        drop("");
        drawer(false);
        show("");
      }
      if (
        !getRoute().startsWith("share/") &&
        (e.metaKey || e.ctrlKey) &&
        e.key === "k"
      ) {
        e.preventDefault();
        open("Search");
      }
    };
    window.addEventListener("hashchange", hash);
    window.addEventListener("keydown", key);
    init(true);
    return () => {
      window.removeEventListener("hashchange", hash);
      window.removeEventListener("keydown", key);
    };
  }, []);
  useEffect(() => {
    if (!ready) return;
    let stale = false,
      timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        let current: Detail | undefined;
        if (runId || shared) {
          current = await api<Detail>(
            shared ? "shared/" + route.slice(6) : "runs/" + runId,
          );
          if (stale) return;
          setDetail(current);
        }
        const h = shared ? empty : await api<Home>("home");
        if (stale) return;
        if (!shared) {
          setHome(h);
          // The hosted worker lives for one request. A reload can pick up queued jobs.
          if (h.hosted) {
            for (const r of h.runs) {
              if (r.status !== "queued" || inFlight.current.has(r.id)) continue;
              inFlight.current.add(r.id);
              void api("runs/" + r.id + "/process", {})
                .catch((e) => {
                  if (!stale) fail((e as Error).message);
                })
                .finally(() => inFlight.current.delete(r.id));
            }
          }
          setSpace(
            (old) =>
              current?.space ||
              (h.spaces.some((s) => s.id === old) ? old : h.spaces[0].id),
          );
        }
        if (h.runs.some((r) => working(r)) || working(current))
          timer = setTimeout(poll, h.hosted ? 2400 : 1600);
      } catch (e) {
        if (!stale) fail((e as Error).message);
      }
    };
    poll();
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [ready, route, updates]);
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    if (ready) localStorage.setItem("theme", dark ? "dark" : "light");
  }, [dark, ready]);
  useEffect(() => {
    if (!error || ((shared || runId) && !job)) return;
    const timer = setTimeout(() => fail(""), 7000);
    return () => clearTimeout(timer);
  }, [error, shared, runId, job]);
  function submit() {
    if (selected.some((id) => !docs.some((d) => d.id === id))) {
      attach([]);
      fail("Choose files from the current workspace.");
      return;
    }
    if (!selected.length && (mode === "Documents" || channel === "Files"))
      return open("Attach");
    if (query.trim().length < 2) {
      text.current?.focus();
      return;
    }
    task(async () => {
      const id = await api("runs", {
        question: query,
        mode,
        channel,
        docs: selected,
        space: active.id,
      });
      ask("");
      attach([]);
      choose("Deep research");
      select("All");
      go("run/" + id);
    });
  }
  function action(id: string, action: string, data?: object) {
    if (action === "retry" && job) {
      fresh();
      ask(job.question);
      choose(job.mode);
      select(job.channel);
      attach(job.docs?.filter((x) => docs.some((d) => x === d.id)) || []);
      return;
    }
    task(async () => {
      await api("runs/" + id, { action, ...data });
      await refresh();
      show("");
      if (action === "approve") tick((t) => t + 1);
    });
  }
  async function upload(list: FileList | null, force = false) {
    if (!list?.length || !active) return;
    const files = Array.from(list);
    load(true);
    try {
      for (const f of files) {
        if (f.size > maxMB * 1_000_000)
          throw new Error("Choose a file up to " + maxMB + " MB.");
        const data = new FormData();
        data.append("space", active.id);
        data.append("file", f);
        const id = await api<string>("files", data);
        if (force || modal === "Attach")
          attach((old) => [...old, id].slice(0, 6));
        await sync();
      }
    } catch (e) {
      fail((e as Error).message);
    } finally {
      load(false);
      if (file.current) file.current.value = "";
    }
  }
  function account(action: string) {
    task(async () => {
      await api("account", { action, name, password });
      setHome(empty);
      setDetail(undefined);
      pass("");
      localStorage.removeItem("space");
      await sync();
      fresh();
      tick((t) => t + 1);
    });
  }
  function row(r: Run) {
    return (
      <div className="runRow" key={r.id}>
        <button className="rowLink" onClick={() => go("run/" + r.id)}>
          <span className="tile">
            <BookOpen />
          </span>
          <span>
            {r.question}
            <Status r={r} />
          </span>
        </button>
        {!r.example && <small className="stamp">{day(r.created)}</small>}
        <button
          className="icon"
          aria-label={r.star ? "Remove bookmark" : "Bookmark"}
          onClick={() => action(r.id, "star")}
        >
          <Bookmark fill={r.star ? "currentColor" : "none"} />
        </button>
        <button
          className="icon"
          aria-label="Research options"
          onClick={() => open("Manage", r.id)}
        >
          <Ellipsis />
        </button>
      </div>
    );
  }
  function searchbox() {
    return (
      <div className="search">
        <Search />
        <input
          autoFocus={modal === "Search"}
          value={filter}
          onChange={(e) => search(e.target.value)}
          placeholder="Search research…"
          aria-label="Search research"
        />
      </div>
    );
  }
  function plus() {
    return (
      <button className="primary new" onClick={fresh}>
        <Plus />
        New research
      </button>
    );
  }
  function triggerSelect(value: string) {
    if (value === "Files") {
      open("Attach");
      return;
    }
    select(value);
    attach([]);
    if (mode === "Documents" || mode === "Academic") choose("Deep research");
    drop("");
  }
  function examples() {
    return (
      <section className="examples">
        <div className="between">
          <h2>Explore examples</h2>
        </div>
        <div className="cards">
          {home.runs
            .filter((r) => r.example)
            .map((r) => (
              <div key={r.id} className="example">
                <button onClick={() => go("run/" + r.id)} className="cardBody">
                  <img alt="" src={"/cover-" + art(r) + ".svg"} />
                  <div>
                    <small>{exampleTopics[art(r)]}</small>
                    <h3>{r.question}</h3>
                    <span>
                      View report <ArrowRight />
                    </span>
                  </div>
                </button>
                <button
                  className="icon save"
                  title={r.star ? "Remove bookmark" : "Bookmark"}
                  aria-label={r.star ? "Remove bookmark" : "Bookmark"}
                  onClick={() => action(r.id, "star")}
                >
                  <Bookmark fill={r.star ? "currentColor" : "none"} />
                </button>
              </div>
            ))}
        </div>
      </section>
    );
  }
  const isHome = route === "Home";
  return (
    <div
      className={
        "shell " +
        (small ? "compact " : "") +
        (mobile ? "reveal " : "") +
        (shared ? "sharePage" : "")
      }
      onClick={(e) => {
        if (!(e.target as HTMLElement).closest(".dropdown")) drop("");
      }}
    >
      <input
        ref={file}
        type="file"
        multiple
        hidden
        accept=".pdf,.txt,.md,.docx,.html,.htm"
        onChange={(e) => upload(e.target.files)}
      />
      {mobile && <div className="scrim" onClick={() => drawer(false)} />}
      {!shared && (
        <nav>
          <button className="brand" onClick={() => go("Home")}>
            <img alt="" src="/mark.svg" />
            Research<span>OS</span>
          </button>
          {plus()}
          <div className="navScroll">
            {items.map(([k, Icon]) => (
              <button
                key={k}
                className={"navLink " + (route === k ? "current" : "")}
                onClick={() => go(k)}
              >
                <Icon />
                {k}
              </button>
            ))}
            <div className="navLabel">
              Workspaces
              <button
                className="icon"
                aria-label="Create workspace"
                onClick={() => open("Workspace")}
              >
                <Plus />
              </button>
            </div>
            {home.spaces.map((s, i) => (
              <button
                key={s.id}
                className={
                  "navLink " +
                  (route === "Workspace" && active?.id === s.id
                    ? "current"
                    : "")
                }
                onClick={() => {
                  swap(s.id);
                  go("Workspace");
                }}
              >
                <Folder color={colors[i % 4]} />
                <span className="trim">{s.name}</span>
              </button>
            ))}
            {recent.length > 0 && (
              <>
                <div className="navLabel">Recent</div>
                {recent.slice(0, 6).map((r) => (
                  <button
                    key={r.id}
                    className={
                      "navLink rec " + (runId === r.id ? "current" : "")
                    }
                    onClick={() => go("run/" + r.id)}
                  >
                    {working(r) ? (
                      <LoaderCircle className="spin" />
                    ) : (
                      <Clock3 />
                    )}
                    <span className="trim">{r.question}</span>
                  </button>
                ))}
              </>
            )}
          </div>
          <button className="navLink" onClick={() => open("Settings")}>
            <Settings2 />
            Settings
          </button>
          <button
            className="profile"
            onClick={() => open(home.name ? "Settings" : "Sign in")}
          >
            <b>{home.name ? home.name[0].toUpperCase() : <UserRound />}</b>
            <span className="trim">
              {home.name || "Guest"}
              <small>
                {home.name
                  ? home.hosted
                    ? "Cloud account"
                    : "Local account"
                  : home.hosted
                    ? "Guest session"
                    : "Local guest session"}
              </small>
            </span>
            <ChevronRight />
          </button>
        </nav>
      )}
      <div className="surface">
        <header className="bar">
          {shared ? (
            <button className="brand" onClick={() => go("Home")}>
              <img src="/mark.svg" alt="" />
              Research<span>OS</span>
            </button>
          ) : (
            <>
              <button
                className="icon"
                aria-label="Toggle navigation"
                onClick={() =>
                  window.innerWidth <= 850 ? drawer(!mobile) : collapse(!small)
                }
              >
                <PanelLeft />
              </button>
              <i className="divider" />
              {runId && (
                <>
                  <button onClick={() => go("Library")}>Library</button>
                  <ChevronRight />
                </>
              )}
              <b className="trim">
                {isHome && active?.id !== personal ? active?.name : title}
              </b>
            </>
          )}
          <div className="right">
            {!shared && (
              <button className="quick" onClick={() => open("Search")}>
                <Search />
                <span>Search</span>
                <kbd>Ctrl K</kbd>
              </button>
            )}
            <button
              className="icon"
              aria-label="Toggle dark mode"
              onClick={() => theme(!dark)}
            >
              {dark ? <Sun /> : <Moon />}
            </button>
            {!shared && !home.name && (
              <button className="soft login" onClick={() => open("Sign in")}>
                Sign in
              </button>
            )}
          </div>
        </header>
        {isHome ? (
          <main>
            <div className="hero">
              <div className="heroArt" />
              <div className="composerArea">
                <div className="badge">
                  <Sparkles />
                  AI research workspace
                </div>
                <h1>
                  What are you <em>researching?</em>
                </h1>
                <div
                  className="composer"
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={(e) => {
                    e.preventDefault();
                    open("Attach");
                    upload(e.dataTransfer.files, true);
                  }}
                >
                  <textarea
                    ref={text}
                    aria-label="Research question"
                    maxLength={420}
                    placeholder="Ask a question, explore a topic, or attach a document…"
                    value={query}
                    onChange={(e) => ask(e.target.value)}
                    onKeyDown={(e) => {
                      if (
                        e.key === "Enter" &&
                        !e.shiftKey &&
                        !e.nativeEvent.isComposing
                      ) {
                        e.preventDefault();
                        submit();
                      }
                    }}
                  />
                  {selected.length > 0 && (
                    <div className="chips">
                      {docs
                        .filter((d) => selected.includes(d.id))
                        .map((d) => (
                          <button
                            key={d.id}
                            onClick={() =>
                              attach(selected.filter((x) => x !== d.id))
                            }
                          >
                            <FileText />
                            <span className="trim">{d.name}</span>
                            <X />
                          </button>
                        ))}
                    </div>
                  )}
                  <div className="controls">
                    <button
                      className="icon clip"
                      aria-label="Attach files"
                      title="Attach files"
                      onClick={() => open("Attach")}
                    >
                      <Paperclip />
                    </button>
                    <div className="dropdown">
                      <button
                        className="choice mode"
                        onClick={() => toggle("mode")}
                      >
                        <chosen.icon />
                        {mode}
                        <ChevronDown />
                      </button>
                      {menu === "mode" && (
                        <div className="menu">
                          {modes.map((m) => (
                            <button
                              className="option"
                              key={m.label}
                              onClick={() => {
                                choose(m.label);
                                drop("");
                                if (m.label === "Documents") open("Attach");
                                else if (m.label !== "Compare") {
                                  attach([]);
                                  select(
                                    m.label === "Academic" ? "Papers" : "All",
                                  );
                                }
                              }}
                            >
                              <m.icon />
                              <span>
                                {m.label}
                                <small>{m.info}</small>
                              </span>
                              {mode === m.label && <Check />}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                    <div className="dropdown">
                      <button
                        aria-label="Select sources"
                        className="choice"
                        onClick={() => toggle("source")}
                      >
                        {selected.length ? <Files /> : <Globe />}
                        <span>
                          {selected.length
                            ? "My files"
                            : channels.find((x) => x[0] === channel)?.[1]}
                        </span>
                        <ChevronDown />
                      </button>
                      {menu === "source" && (
                        <div className="menu sources">
                          {channels.map(([k, name, hint]) => (
                            <button
                              className="option"
                              key={k}
                              onClick={() => triggerSelect(k)}
                            >
                              <span>
                                {name}
                                <small>{hint}</small>
                              </span>
                              {(selected.length ? "Files" : channel) === k && (
                                <Check />
                              )}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                    <button
                      className="go"
                      aria-label="Start research"
                      disabled={busy || loading || !ready || !active}
                      onClick={submit}
                    >
                      {busy || loading ? (
                        <LoaderCircle className="spin" />
                      ) : (
                        <ArrowUp />
                      )}
                    </button>
                  </div>
                </div>
                <div className="suggestions">
                  {["Quantum computing", "AI in healthcare", "Renewables"].map(
                    (x, i) => (
                      <button
                        key={x}
                        onClick={() => {
                          ask(
                            [
                              "How does quantum computing differ from classical computing?",
                              "How is AI changing medical imaging?",
                              "How do batteries help integrate renewable energy into the grid?",
                            ][i],
                          );
                          text.current?.focus();
                        }}
                      >
                        {x}
                        <ArrowUp />
                      </button>
                    ),
                  )}
                </div>
              </div>
            </div>
            <div className="below">
              {recent.length > 0 && (
                <section className="recent">
                  <div className="between">
                    <h2>Recent research</h2>
                    <button className="subtle" onClick={() => go("Library")}>
                      View all <ArrowRight />
                    </button>
                  </div>
                  {recent.slice(0, 3).map(row)}
                </section>
              )}
              {home.runs.some((r) => r.example) && examples()}
              <div className="foot">
                <span className={home.ready ? "dot" : "dot off"} />
                {home.ready
                  ? (home.hosted ? "Hosted" : "Local") +
                    " AI · Qwen 2.5, MiniLM & DeBERTa"
                  : active
                    ? "AI models unavailable"
                    : "Connecting to ResearchOS…"}
              </div>
            </div>
          </main>
        ) : runId || shared ? (
          job ? (
            job.status === "done" ? (
              <Report
                key={route}
                run={job}
                shared={shared}
                act={(a, d) => action(job.id, a, d)}
                refresh={refresh}
                fail={fail}
              />
            ) : (
              <Progress
                key={job.id + job.status}
                run={job}
                act={(a, d) => action(job.id, a, d)}
              />
            )
          ) : (
            <main className="inner">
              <p>{error || "Opening research…"}</p>
              <button className="soft" onClick={fresh}>
                Go home
              </button>
            </main>
          )
        ) : (
          <main className="inner listing">
            <div className="between">
              <h1>{title}</h1>
              {route === "Documents" ? (
                <button
                  className="primary"
                  disabled={loading}
                  onClick={() => file.current?.click()}
                >
                  <Upload />
                  {loading ? "Indexing…" : "Upload"}
                </button>
              ) : (
                plus()
              )}
            </div>
            {route === "Documents" ? (
              <>
                <p>
                  Private files in {active?.name}. Upload PDF, DOCX, HTML,
                  Markdown or text files up to {maxMB} MB each.{" "}
                  {home.hosted &&
                    "Extracted text and search vectors are stored in the cloud. Avoid sensitive files."}
                </p>
                {docs.map((d) => (
                  <div className="runRow" key={d.id}>
                    <button
                      className="rowLink"
                      onClick={() => {
                        fresh();
                        attach([d.id]);
                        choose("Documents");
                        select("Files");
                      }}
                    >
                      <span className="tile">
                        <FileText />
                      </span>
                      <span>
                        {d.name}
                        <small>
                          {d.count} passages · {day(d.created)}
                        </small>
                      </span>
                    </button>
                    <button
                      className="icon"
                      aria-label="Delete document"
                      onClick={() => open("Delete file", d.id)}
                    >
                      <Trash2 />
                    </button>
                  </div>
                ))}
                {!docs.length && (
                  <div className="empty">
                    <Files />
                    <h3>No documents yet</h3>
                    <p>Upload a file to ask questions about it.</p>
                  </div>
                )}
              </>
            ) : (
              <>
                <p>
                  {route === "Workspace"
                    ? "Reports and documents in this workspace."
                    : route === "Bookmarks"
                      ? "Reports you saved across all workspaces."
                      : "All your research and examples, across workspaces."}
                </p>
                {route === "Workspace" && (
                  <div className="between">
                    <button className="subtle" onClick={() => go("Documents")}>
                      <Files />
                      {docs.length} documents
                    </button>
                    {space !== personal && (
                      <button
                        className="subtle danger"
                        onClick={() => open("Delete workspace", space)}
                      >
                        Delete workspace
                      </button>
                    )}
                  </div>
                )}
                {searchbox()}
                {visible.filter((r) => matches(r.question)).map(row)}
                {!visible.some((r) => matches(r.question)) && (
                  <div className="empty">
                    <BookOpen />
                    <h3>{filter ? "No matches" : "Nothing here yet"}</h3>
                    <p>
                      {route === "Bookmarks"
                        ? "Use the bookmark icon on any report."
                        : "Start research or change the search term."}
                    </p>
                  </div>
                )}
              </>
            )}
          </main>
        )}
      </div>
      {modal && (
        <div className="veil" onClick={() => show("")}>
          <div
            className="dialog"
            role="dialog"
            aria-modal="true"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              className="icon close"
              aria-label="Close"
              onClick={() => show("")}
            >
              <X />
            </button>
            {modal === "Search" && (
              <>
                <h2>Search library</h2>
                {searchbox()}
                {home.runs.filter((r) => matches(r.question)).map(row)}
                {!home.runs.some((r) => matches(r.question)) && (
                  <p>No research found.</p>
                )}
              </>
            )}
            {modal === "Manage" && selectedRun && (
              <>
                <h2>Manage research</h2>
                <p>{selectedRun.question}</p>
                {selectedRun.channel !== "Files" &&
                  home.spaces
                    .filter((s) => s.id !== selectedRun.space)
                    .map((s) => (
                      <button
                        className="option"
                        key={s.id}
                        onClick={() => action(target, "move", { space: s.id })}
                      >
                        <FolderInput />
                        Move to {s.name}
                      </button>
                    ))}
                <button
                  className="option danger"
                  onClick={() => open("Delete report", target)}
                >
                  <Trash2 />
                  Delete report
                </button>
              </>
            )}
            {modal.startsWith("Delete") && (
              <>
                <h2>{modal}?</h2>
                <p>
                  {modal === "Delete workspace"
                    ? "This removes every report and file in the workspace."
                    : modal === "Delete file"
                      ? "Saved reports keep quoted passages. Delete those reports separately to remove excerpts."
                      : "This also removes the conversation and revokes any shared link."}
                </p>
                <div className="end">
                  <button className="soft" onClick={() => show("")}>
                    Cancel
                  </button>
                  <button
                    className="primary danger"
                    disabled={busy}
                    onClick={() =>
                      task(async () => {
                        await api(
                          (modal === "Delete workspace"
                            ? "spaces"
                            : modal === "Delete file"
                              ? "files"
                              : "runs") +
                            "/" +
                            target,
                          undefined,
                          "DELETE",
                        );
                        if (modal === "Delete workspace") {
                          swap(personal);
                          go("Home");
                        }
                        attach(selected.filter((d) => d !== target));
                        await sync();
                        show("");
                      })
                    }
                  >
                    Confirm delete
                  </button>
                </div>
              </>
            )}
            {modal === "Workspace" && (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  task(async () => {
                    const id = await api<string>("spaces", { name });
                    await sync();
                    swap(id);
                    go("Workspace");
                  });
                }}
              >
                <h2>Create workspace</h2>
                <p>Group related research and files.</p>
                <input
                  autoFocus
                  aria-label="Workspace name"
                  required
                  maxLength={64}
                  placeholder="Workspace name"
                  value={name}
                  onChange={(e) => rename(e.target.value)}
                />
                <div className="end">
                  <button className="primary" disabled={busy}>
                    Create workspace
                  </button>
                </div>
              </form>
            )}
            {modal === "Attach" && (
              <>
                <h2>Attach documents</h2>
                <p>
                  Choose up to six files in {active?.name}. Web search is
                  disabled for these runs.{" "}
                  {home.hosted
                    ? "ResearchOS stores extracted text and search vectors in the cloud. Avoid sensitive files."
                    : "Files and questions stay on this device."}
                </p>
                <button
                  className="upload"
                  disabled={loading}
                  onClick={() => file.current?.click()}
                >
                  {loading ? <LoaderCircle className="spin" /> : <Upload />}
                  {loading ? "Indexing file…" : "Upload files"}
                  <small>PDF, DOCX, HTML, TXT or MD · {maxMB} MB each</small>
                </button>
                {docs.map((d) => (
                  <button
                    className="option"
                    key={d.id}
                    disabled={selected.length === 6 && !selected.includes(d.id)}
                    onClick={() =>
                      attach(
                        selected.includes(d.id)
                          ? selected.filter((x) => x !== d.id)
                          : [...selected, d.id],
                      )
                    }
                  >
                    <FileText />
                    <span className="trim">{d.name}</span>
                    {selected.includes(d.id) && <Check />}
                  </button>
                ))}
                <div className="end">
                  <button
                    className="primary"
                    disabled={loading}
                    onClick={() => {
                      select(selected.length ? "Files" : "All");
                      choose(
                        selected.length
                          ? mode === "Compare"
                            ? mode
                            : "Documents"
                          : "Deep research",
                      );
                      show("");
                      text.current?.focus();
                    }}
                  >
                    Done
                  </button>
                </div>
              </>
            )}
            {(modal === "Sign in" || modal === "Create account") && (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  account(modal === "Sign in" ? "login" : "signup");
                }}
              >
                <h2>{modal}</h2>
                <p>
                  {modal === "Sign in"
                    ? "Sign in to open your saved library. To keep your guest research, create a new account."
                    : "Keep your current library. Save your password securely. There is no email reset."}
                </p>
                <label>
                  Username
                  <input
                    autoFocus
                    required
                    value={name}
                    minLength={3}
                    maxLength={32}
                    autoComplete="username"
                    onChange={(e) => rename(e.target.value)}
                  />
                </label>
                <label>
                  Password
                  <input
                    type="password"
                    required
                    minLength={8}
                    maxLength={128}
                    placeholder="At least 8 characters"
                    value={password}
                    autoComplete={
                      modal === "Sign in" ? "current-password" : "new-password"
                    }
                    onChange={(e) => pass(e.target.value)}
                  />
                </label>
                <div className="end">
                  <button
                    type="button"
                    className="subtle"
                    onClick={() =>
                      open(modal === "Sign in" ? "Create account" : "Sign in")
                    }
                  >
                    {modal === "Sign in" ? "Create account" : "Sign in"}
                  </button>
                  <button className="primary" disabled={busy}>
                    {modal}
                  </button>
                </div>
              </form>
            )}
            {modal === "Settings" && (
              <>
                <h2>Settings</h2>
                <p>
                  {home.name
                    ? "Signed in as " + home.name
                    : "Guest sessions expire after 24 hours or when the browser session ends."}
                </p>
                <button className="option" onClick={() => theme(!dark)}>
                  {dark ? <Sun /> : <Moon />}Switch to {dark ? "light" : "dark"}{" "}
                  mode
                </button>
                <p>
                  <b>{home.hosted ? "Cloud workspace" : "Local inference"}</b>
                  <br />
                  Qwen 2.5 1.5B · MiniLM L6
                  <br />
                  Web queries go to public search providers. Quick searches run
                  immediately.{" "}
                  {home.hosted
                    ? "Reports and indexed files are stored in the cloud. File research runs on this server without sending your files to search providers."
                    : "File research stays on this machine."}
                </p>
                {home.name ? (
                  <button className="soft" onClick={() => account("logout")}>
                    <LogOut />
                    Sign out
                  </button>
                ) : (
                  <button
                    className="primary"
                    onClick={() => open("Create account")}
                  >
                    Create account
                  </button>
                )}
              </>
            )}
          </div>
        </div>
      )}
      {error && (
        <button role="alert" className="toast" onClick={() => fail("")}>
          {error}
          <X />
        </button>
      )}
    </div>
  );
}
