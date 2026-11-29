/* ClearSignal concept site
 * --------------------------------------------------------------
 * CLIP: the YouTube video used in the demo.
 *   start / end: seconds into the YouTube video for the ~30 s extract.
 *   Each line's `at` is in seconds FROM `start`. Use the clock shown in the
 *   panel footer ("Clip 00:00") to line them up with what is actually said.
 */
const CLIP = {
  videoId: "YlmaKdbC6ZM", // "President Trump's election night remarks", ABC News
  start: 446, // ≈ 7:26 (Rev's transcript has the passage at 07:28). Adjust if ABC's upload is offset.
  end: 446 + 44
};

const WORD = 0.38; // seconds per word while transcribing (approx. speaking pace)

const SRC = {
  cisa: { name: "CISA", url: "https://www.cisa.gov/news-events/news/joint-statement-elections-infrastructure-government-coordinating-council-election" },
  archives: { name: "National Archives", url: "https://www.archives.gov/electoral-college/2020" },
  fec: { name: "FEC", url: "https://www.fec.gov/resources/cms-content/documents/2020presgeresults.pdf" },
  reuters: { name: "Reuters Fact Check", url: "https://www.reuters.com/fact-check/" },
  eac: { name: "U.S. EAC", url: "https://www.eac.gov/" },
  ncsl: { name: "NCSL", url: "https://www.ncsl.org/elections-and-campaigns" },
  pa: { name: "Pennsylvania Dept. of State", url: "https://www.vote.pa.gov/" }
};

const LINES = [
  {
    at: 1.0,
    text: "This is a fraud on the American public.",
    verdict: "false",
    label: "Correction",
    topic: "election fraud",
    fix: "There was no evidence of fraud. Federal election-security officials called 2020 “the most secure in American history”, and more than 60 lawsuits alleging fraud were dismissed or withdrawn.",
    sources: ["cisa", "reuters"],
    confidence: 97,
    search: [["cisa.gov", true], ["reuters.com/fact-check", true], ["electionfraud-truth.net", false], ["x.com/post/1324…", false]]
  },
  {
    at: 4.6,
    text: "This is an embarrassment to our country.",
    verdict: "opinion",
    note: "Value judgement. No verifiable fact to check."
  },
  {
    at: 7.6,
    text: "We were getting ready to win this election. Frankly, we did win this election. We did win this election.",
    span: "Frankly, we did win this election.",
    verdict: "false",
    label: "Correction",
    topic: "2020 presidential result",
    fix: "Votes were still being counted. Final certified result: Joe Biden 306 electoral votes, Donald Trump 232. Biden also won the popular vote by about 7 million (81.3M to 74.2M).",
    sources: ["archives", "fec"],
    confidence: 99,
    search: [["archives.gov", true], ["fec.gov", true], ["patriot-news-daily.com", false], ["youtube.com/watch?v=…", false]]
  },
  {
    at: 19,
    text: "This is a major fraud in our nation.",
    verdict: "false",
    label: "Correction",
    topic: "election fraud (repeat)",
    cachedFrom: 0,
    fix: "Repeated claim, already checked: there was no evidence of fraud. Election-security officials found no votes deleted, lost or changed, and courts rejected the fraud lawsuits.",
    sources: ["cisa", "reuters"],
    confidence: 97,
    search: []
  },
  {
    at: 24.5,
    text: "So we'll be going to the U.S. Supreme Court.",
    verdict: "opinion",
    note: "Statement of intent. Not a factual claim."
  },
  {
    at: 28,
    text: "We want all voting to stop.",
    verdict: "misleading",
    label: "Context",
    topic: "vote counting after Election Day",
    fix: "Voting had already ended when the polls closed. What was still going on was counting ballots cast on time. Every state keeps counting after election night, and no result is official until it is certified weeks later.",
    sources: ["eac", "ncsl"],
    confidence: 93,
    search: [["eac.gov", true], ["ncsl.org", true], ["stopthecount.org", false], ["forum.example/thread", false]]
  },
  {
    at: 30.5,
    text: "We don't want them to find any ballots at four o'clock in the morning and add them to the list.",
    span: "find any ballots at four o'clock in the morning and add them to the list",
    verdict: "misleading",
    label: "Context",
    topic: "late-counted mail ballots",
    fix: "The ballots counted overnight weren't “found”. They were mail ballots that voters returned on time. In states like Pennsylvania, the law didn't allow officials to start processing mail ballots before Election Day, so those ballots were counted last.",
    sources: ["pa", "ncsl"],
    confidence: 91,
    search: [["vote.pa.gov", true], ["ncsl.org", true], ["tiktok.com/@…", false], ["anon-blog.substack…", false]]
  }
];

const VERDICT_LABEL = { false: "✕ FALSE", misleading: "! MISLEADING", true: "✓ ACCURATE", opinion: "OPINION · NOT CHECKED" };
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const fmt = (t) => { t = Math.max(0, Math.floor(t)); return String(Math.floor(t / 60)).padStart(2, "0") + ":" + String(t % 60).padStart(2, "0"); };
const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

/* ============== HERO CYCLER ============== */
(function hero() {
  const items = [
    { q: "“Frankly, we did win this election.”", v: "false", c: "Joe Biden won 306 electoral votes to 232. Results were certified by all 50 states.", s: "archives.gov · fec.gov" },
    { q: "“We want all voting to stop.”", v: "misleading", c: "Voting had already ended. Counting ballots cast on time always continues after election night.", s: "eac.gov · ncsl.org" },
    { q: "“This is an embarrassment to our country.”", v: "opinion", c: "An opinion, not a factual claim, so ClearSignal doesn't check it.", s: "no check needed" }
  ];
  let i = 0;
  const card = $("#hero-card"), badge = $("#hero-badge");
  setInterval(() => {
    i = (i + 1) % items.length;
    const it = items[i];
    $("#hero-caption").textContent = it.q;
    badge.className = "badge v-" + it.v;
    badge.textContent = VERDICT_LABEL[it.v];
    card.className = "hero-card v-" + it.v;
    void card.offsetWidth; // restart animation
    card.style.animation = "none"; void card.offsetWidth; card.style.animation = "";
    $("#hero-correction").textContent = it.c;
    $("#hero-source").textContent = it.s;
  }, 4200);
})();

/* ============== DEMO ENGINE ============== */
const demo = {
  source: location.protocol === "file:" ? "sim" : "video",
  mode: "tv",
  events: [], idx: 0, lastT: -1, playing: false,
  simT: 0, raf: 0, lastFrame: 0,
  player: null, ytReady: false, ytFailed: false, poll: 0,
  stats: null
};

const el = {
  device: $("#device"), caption: $("#live-caption"), alert: $("#screen-alert"), consoleBox: $("#agent-console"),
  feed: $("#feed"), empty: $("#feed-empty"), status: $("#status-pill"), clock: $("#clip-clock"),
  transcript: $("#transcript"), summary: $("#summary"), playBtn: $("#play-btn"), sim: $("#sim-stage"),
  notice: $("#video-notice"), simLed: $("#sim-led"), yt: $("#yt-player")
};

function buildEvents() {
  const ev = [];
  const push = (t, fn) => ev.push({ t, fn });
  LINES.forEach((line, i) => {
    const words = line.text.split(" ");
    push(line.at - 0.05, () => startLine(i));
    words.forEach((_, k) => push(line.at + k * WORD, () => showWords(i, k + 1)));
    const end = line.at + words.length * WORD;
    push(end + 0.1, () => { log(`<span class="hl">ASR</span> “${esc(short(line.text))}” · 0.3s`); stage("transcribe"); });
    if (line.verdict === "opinion") {
      push(end + 0.6, () => { stage("detect"); log(`<span class="warn">skip</span> opinion / intent, no check`); markLine(i, "opinion"); addOpinion(i); });
      push(end + 1.0, () => stage(null));
      return;
    }
    push(end + 0.5, () => { stage("detect"); setStatus("checking"); log(`<span class="hl">claim</span> factual · topic: ${esc(line.topic)}`); markLine(i, "pending"); });
    if (line.cachedFrom !== undefined) push(end + 0.75, () => { stage("search"); log(`<span class="ok">⚡ cache hit</span> same claim checked at ${fmt(LINES[line.cachedFrom].at)}`); });
    line.search.forEach(([dom, ok], k) => push(end + 0.85 + k * 0.32, () => {
      stage("search");
      log(ok ? `<span class="ok">✓ ${esc(dom)}</span> in registry, read` : `<span class="no">✕ ${esc(dom)}</span> not in registry, ignored`);
    }));
    const vt = end + 0.95 + line.search.length * 0.32 + 0.3;
    push(vt, () => { stage("verdict"); verdictFor(i, (vt - end).toFixed(1)); });
    push(vt + 1.2, () => { stage(null); setStatus("listening"); });
    push(vt + 3.4, () => el.alert.classList.remove("is-on"));
  });
  const last = LINES[LINES.length - 1];
  const tail = last.at + last.text.split(" ").length * WORD + 4;
  push(Math.min(tail, CLIP.end - CLIP.start + 2), () => finish());
  demo.events = ev.sort((a, b) => a.t - b.t);
}
const short = (s) => (s.length > 44 ? s.slice(0, 42) + "…" : s);

function resetState() {
  demo.idx = 0; demo.lastT = -1;
  demo.stats = { false: 0, misleading: 0, opinion: 0, latency: [] };
  el.caption.classList.remove("is-on"); el.caption.innerHTML = "";
  el.alert.classList.remove("is-on");
  el.consoleBox.innerHTML = '<div class="log-line muted">› waiting for audio…</div>';
  $$(".card", el.feed).forEach((c) => c.remove());
  el.empty.hidden = false;
  el.transcript.innerHTML = '<span class="muted">The transcript builds here as the speech plays. Click a highlighted claim to jump to its fact-check.</span>';
  el.summary.hidden = true;
  stage(null); setStatus("standby"); setLed("");
}

function update(t) {
  if (t < demo.lastT - 0.75) resetState();
  demo.lastT = t;
  el.clock.textContent = fmt(t);
  while (demo.idx < demo.events.length && demo.events[demo.idx].t <= t) demo.events[demo.idx++].fn();
}

function startLine(i) {
  if (i === 0) { el.transcript.innerHTML = ""; setStatus("listening"); log('<span class="ok">● mic</span> audio stream open · 16 kHz'); }
  stage("capture");
  const span = document.createElement("span");
  span.className = "t-line"; span.dataset.i = i;
  el.transcript.appendChild(span);
  el.transcript.appendChild(document.createTextNode(" "));
}

function lineHTML(i, n, cls) {
  const line = LINES[i];
  const words = line.text.split(" ").slice(0, n).join(" ");
  if (!cls) return esc(words);
  const span = line.span || line.text.replace(/[.!?]$/, "");
  const at = line.text.indexOf(span);
  const before = line.text.slice(0, at), after = line.text.slice(at + span.length);
  const onClick = cls !== "opinion" && cls !== "pending";
  return `${esc(before)}<mark class="${cls === "pending" ? "" : "v-" + cls}"${onClick ? ` data-card="${i}" title="See the fact-check"` : ""}>${esc(span)}</mark>${esc(after)}`;
}

function showWords(i, n) {
  el.caption.classList.add("is-on");
  el.caption.innerHTML = lineHTML(i, n, null);
  el.caption.dataset.i = i;
  const t = $(`.t-line[data-i="${i}"]`, el.transcript);
  if (t) t.innerHTML = lineHTML(i, n, null);
}

function markLine(i, cls) {
  const html = lineHTML(i, Infinity, cls);
  const t = $(`.t-line[data-i="${i}"]`, el.transcript);
  if (t) t.innerHTML = html;
  if (el.caption.dataset.i === String(i)) el.caption.innerHTML = html;
}

function log(html) {
  const d = document.createElement("div");
  d.className = "log-line"; d.innerHTML = "› " + html;
  el.consoleBox.appendChild(d);
  while (el.consoleBox.children.length > 6) el.consoleBox.firstChild.remove();
}

function stage(name) {
  const order = ["capture", "transcribe", "detect", "search", "verdict"];
  const k = order.indexOf(name);
  $$(".pl-node").forEach((n, j) => {
    n.classList.toggle("is-active", j === k);
    n.classList.toggle("is-done", k > -1 && j < k);
  });
}

function setStatus(s) {
  el.status.className = "status-pill" + (s === "standby" ? "" : " is-" + s);
  $("b", el.status).textContent = { standby: "Standby", listening: "Listening", checking: "Checking…" }[s];
  setLed(s === "checking" ? "is-checking" : "");
}
function setLed(cls) { $$(".mic-led").forEach((l) => { if (!l.closest(".hero-art")) l.className = "mic-led " + cls; }); }

function addCard(node) { el.empty.hidden = true; el.feed.prepend(node); el.feed.scrollTop = 0; }

function addOpinion(i) {
  const line = LINES[i];
  demo.stats.opinion++;
  const c = document.createElement("article");
  c.className = "card is-opinion v-opinion"; c.id = "card-" + i;
  c.innerHTML = `<div class="card-top"><span class="badge v-opinion">${VERDICT_LABEL.opinion}</span><span class="card-time">${fmt(line.at)}</span></div>
    <p class="card-claim">“${esc(line.text)}”</p><p class="note">${esc(line.note)}</p>`;
  addCard(c);
}

function verdictFor(i, secs) {
  const line = LINES[i];
  demo.stats[line.verdict]++; demo.stats.latency.push(+secs);
  markLine(i, line.verdict);
  const c = document.createElement("article");
  c.className = `card is-flash v-${line.verdict}`; c.id = "card-" + i;
  const srcs = line.sources.map((k) => `<a class="src-chip" href="${SRC[k].url}" target="_blank" rel="noopener noreferrer">${esc(SRC[k].name)}</a>`).join("");
  const trace = line.cachedFrom !== undefined
    ? `<li class="ok">⚡ matched claim already verified at ${fmt(LINES[line.cachedFrom].at)}, reused its evidence</li>`
    : line.search.map(([d, ok]) => `<li class="${ok ? "ok" : "no"}">${ok ? "✓" : "✕"} ${esc(d)}: ${ok ? "registry source, evidence extracted" : "not in registry, discarded"}</li>`).join("");
  c.innerHTML = `<div class="card-top"><span class="badge v-${line.verdict}">${VERDICT_LABEL[line.verdict]}</span><span class="card-time">${fmt(line.at)} · checked in ${secs}s</span></div>
    <p class="card-claim">“${esc(line.span || line.text)}”</p>
    <span class="card-label">${esc(line.label.toUpperCase())}</span>
    <p class="card-fix">${esc(line.fix)}</p>
    <div class="card-srcs">${srcs}</div>
    <div class="card-conf"><span>Confidence</span><span class="conf-bar"><i style="width:${line.confidence}%"></i></span><b>${line.confidence}%</b></div>
    <button class="trace-toggle" type="button" aria-expanded="false">How the agent checked this ▾</button>
    <ol class="trace" hidden>${trace}<li>→ ${line.sources.length} trusted sources agree · verdict: ${line.verdict}</li></ol>`;
  addCard(c);
  log(`<span class="${line.verdict === "false" ? "no" : "warn"}">verdict ${line.verdict.toUpperCase()}</span> · ${line.confidence}% · ${secs}s`);
  el.alert.className = `screen-alert is-on v-${line.verdict}`;
  el.alert.textContent = line.verdict === "false" ? "✕ FALSE CLAIM: correction on screen" : "! MISLEADING: context added";
  setLed(line.verdict === "false" ? "is-false" : "is-checking");
}

function finish() {
  const s = demo.stats;
  if (!s || !s.latency.length) return;
  const avg = (s.latency.reduce((a, b) => a + b, 0) / s.latency.length).toFixed(1);
  el.summary.hidden = false;
  el.summary.innerHTML = `<span class="v-false"><b>${s.false}</b> false</span><span class="v-misleading"><b>${s.misleading}</b> misleading</span><span class="v-opinion"><b>${s.opinion}</b> opinions skipped</span><span><b>${avg}s</b> avg. time to correction</span><span><b>${s.latency.length * 2}</b> trusted sources cited</span>`;
  el.caption.classList.remove("is-on");
  setStatus("standby"); stage(null);
  if (demo.source === "sim") pause();
}

/* Transcript & card interactions */
el.transcript.addEventListener("click", (e) => {
  const m = e.target.closest("mark[data-card]");
  if (!m) return;
  const card = $("#card-" + m.dataset.card);
  if (!card) return;
  if (demo.mode === "social") { el.feed.prepend(card); }
  card.classList.remove("is-flash"); void card.offsetWidth; card.classList.add("is-flash");
  el.feed.scrollTo({ top: card.offsetTop - el.feed.offsetTop - 10, behavior: "smooth" });
  el.device.scrollIntoView({ behavior: "smooth", block: "center" });
});
el.feed.addEventListener("click", (e) => {
  const b = e.target.closest(".trace-toggle");
  if (!b) return;
  const tr = b.nextElementSibling, open = tr.hidden;
  tr.hidden = !open; b.setAttribute("aria-expanded", String(open));
  b.textContent = open ? "Hide agent trace ▴" : "How the agent checked this ▾";
});

/* ---- Clock sources ---- */
function simLoop(now) {
  if (!demo.playing) return;
  const dt = Math.min(0.1, (now - demo.lastFrame) / 1000 || 0);
  demo.lastFrame = now;
  demo.simT += dt;
  update(demo.simT);
  demo.raf = requestAnimationFrame(simLoop);
}

function play() {
  demo.playing = true;
  el.playBtn.classList.add("is-playing");
  $(".play-icon", el.playBtn).textContent = "❚❚"; $(".play-label", el.playBtn).textContent = "Pause";
  if (demo.source === "sim") {
    if (demo.simT > (CLIP.end - CLIP.start) + 1) { demo.simT = 0; resetState(); }
    demo.lastFrame = performance.now();
    demo.raf = requestAnimationFrame(simLoop);
  } else if (demo.player && demo.ytReady) {
    demo.player.playVideo();
  }
}
function pause() {
  demo.playing = false;
  el.playBtn.classList.remove("is-playing");
  $(".play-icon", el.playBtn).textContent = "▶"; $(".play-label", el.playBtn).textContent = "Play the speech";
  cancelAnimationFrame(demo.raf);
  if (demo.source === "video" && demo.player && demo.ytReady) demo.player.pauseVideo();
}
function restart() {
  resetState();
  demo.simT = 0;
  if (demo.source === "video" && demo.player && demo.ytReady) { demo.player.seekTo(CLIP.start, true); }
  play();
}

el.playBtn.addEventListener("click", () => (demo.playing ? pause() : play()));
$("#restart-btn").addEventListener("click", restart);

/* ---- YouTube ---- */
function loadYouTube() {
  if (window.YT && window.YT.Player) return createPlayer();
  window.onYouTubeIframeAPIReady = createPlayer;
  const s = document.createElement("script");
  s.src = "https://www.youtube.com/iframe_api";
  s.onerror = () => ytFail("The YouTube player couldn't load. Switched to the simulation.");
  document.head.appendChild(s);
  setTimeout(() => { if (!demo.ytReady && demo.source === "video") ytFail("The YouTube player is taking too long. Switched to the simulation."); }, 9000);
}
function createPlayer() {
  if (demo.player) return;
  demo.player = new YT.Player("yt-player", {
    host: "https://www.youtube-nocookie.com",
    videoId: CLIP.videoId,
    playerVars: { start: CLIP.start, end: CLIP.end, rel: 0, modestbranding: 1, playsinline: 1, cc_load_policy: 0, iv_load_policy: 3 },
    events: {
      onReady: () => { demo.ytReady = true; el.yt = $("#yt-player"); if (demo.playing) demo.player.playVideo(); },
      onError: () => ytFail("This video can't be embedded here. Switched to the simulation."),
      onStateChange: (e) => {
        const S = YT.PlayerState;
        if (e.data === S.PLAYING) {
          if (!demo.playing) { demo.playing = true; el.playBtn.classList.add("is-playing"); $(".play-icon", el.playBtn).textContent = "❚❚"; $(".play-label", el.playBtn).textContent = "Pause"; }
          startPoll();
        } else if (e.data === S.PAUSED) {
          demo.playing = false; el.playBtn.classList.remove("is-playing"); $(".play-icon", el.playBtn).textContent = "▶"; $(".play-label", el.playBtn).textContent = "Play the speech";
        } else if (e.data === S.ENDED) {
          finish(); pause();
        }
      }
    }
  });
}
function startPoll() {
  clearInterval(demo.poll);
  demo.poll = setInterval(() => {
    if (!demo.player || !demo.player.getCurrentTime || demo.source !== "video") return;
    update(demo.player.getCurrentTime() - CLIP.start);
  }, 100);
}
function ytFail(msg) {
  if (demo.ytFailed) return;
  demo.ytFailed = true;
  setSource("sim");
  el.notice.hidden = false; el.notice.textContent = msg;
  setTimeout(() => (el.notice.hidden = true), 6000);
}

function setSource(src) {
  if (demo.source === src && (src === "sim" ? !el.sim.hidden : el.sim.hidden)) return;
  const wasPlaying = demo.playing;
  pause();
  demo.source = src;
  $$("[data-source]").forEach((b) => { const on = b.dataset.source === src; b.classList.toggle("is-on", on); b.setAttribute("aria-pressed", String(on)); });
  el.sim.hidden = src !== "sim";
  const iframe = $(".video-wrap iframe");
  if (iframe) iframe.style.visibility = src === "sim" ? "hidden" : "visible";
  resetState(); demo.simT = 0;
  if (src === "video") {
    clearInterval(demo.poll);
    if (demo.player && demo.ytReady) demo.player.seekTo(CLIP.start, true);
    else loadYouTube();
  } else clearInterval(demo.poll);
  if (wasPlaying) play();
}
$$("[data-source]").forEach((b) => b.addEventListener("click", () => {
  if (b.dataset.source === "video" && location.protocol === "file:") {
    el.notice.hidden = false;
    el.notice.textContent = "YouTube won't play on a page opened from a file. Serve the site over http (for example `python -m http.server`) or use the GitHub Pages link.";
    setTimeout(() => (el.notice.hidden = true), 7000);
    return;
  }
  demo.ytFailed = false;
  setSource(b.dataset.source);
}));

/* ---- Viewing modes ---- */
const MODE_CAPTIONS = {
  tv: "TV: the ClearSignal mic feeds the broadcaster's overlay, so corrections share the screen with the speech.",
  browser: "Web: the browser extension listens to the tab's audio and opens a side panel of fact-checks.",
  social: "Social: a context sheet slides up over the video in the feed. Tap for sources."
};
$$("[data-mode]").forEach((b) => b.addEventListener("click", () => {
  demo.mode = b.dataset.mode;
  el.device.dataset.mode = demo.mode;
  $$("[data-mode]").forEach((x) => { const on = x === b; x.classList.toggle("is-on", on); x.setAttribute("aria-pressed", String(on)); });
  $("#mode-caption").textContent = MODE_CAPTIONS[demo.mode];
}));

/* init demo */
buildEvents();
resetState();
if (demo.source === "sim") {
  el.sim.hidden = false;
  $$("[data-source]").forEach((b) => { const on = b.dataset.source === "sim"; b.classList.toggle("is-on", on); b.setAttribute("aria-pressed", String(on)); });
} else {
  // load the player when the demo comes near the viewport
  const io = new IntersectionObserver((entries) => {
    if (entries.some((e) => e.isIntersecting)) { io.disconnect(); if (demo.source === "video") loadYouTube(); }
  }, { rootMargin: "400px" });
  io.observe(el.device);
}

/* ============== HOW IT WORKS ============== */
const STEPS = [
  {
    h: "Listen",
    p: "Audio comes from the ClearSignal Mic on the podium (TV and live events) or from the tab or app playing the video (extension and social). A beamforming array keeps the speaker's voice and filters out crowd noise.",
    li: ["Podium mic, browser tab audio, or social video audio", "Speaker separation for debates with several voices", "Audio is processed as a stream and never stored"],
    io: `<span class="io-label">INPUT → OUTPUT</span><span class="k">audio_stream</span> 16kHz mono · 20ms frames
<span class="k">speaker</span>  <span class="s">"Donald Trump"</span> (diarised)
<span class="k">noise</span>    crowd −18dB suppressed`
  },
  {
    h: "Transcribe",
    p: "On-device speech-to-text turns each phrase into text within a few hundred milliseconds. The transcript appears live and is the input for everything that follows.",
    li: ["Streaming speech recognition in 40+ languages", "Timestamped word by word", "Word error rate under 5% on political speech"],
    io: `<span class="io-label">OUTPUT</span>{
  <span class="k">"t"</span>: <span class="n">6.6</span>,
  <span class="k">"text"</span>: <span class="s">"Frankly, we did win this election."</span>,
  <span class="k">"latency_ms"</span>: <span class="n">320</span>
}`
  },
  {
    h: "Detect the claim",
    p: "A classifier separates checkable factual claims from opinions, promises and rhetoric. Only factual claims go on to the agent, which is why “This is an embarrassment” is never fact-checked.",
    li: ["Fact, opinion, intent or question", "Extracts the topic, entities and the exact claim", "Matches claims already checked earlier for an instant answer"],
    io: `<span class="io-label">CLASSIFICATION</span><span class="s">"Frankly, we did win this election."</span>
  → <span class="r">FACTUAL CLAIM</span> · topic: 2020 result
<span class="s">"This is an embarrassment to our country."</span>
  → <span class="n">OPINION</span> · skipped`
  },
  {
    h: "Investigate",
    p: "An AI agent turns the claim into search queries and reads the web in parallel. It only accepts evidence from domains in the Trusted Source Registry. Everything else is discarded, however popular it is.",
    li: ["Parallel web search and page reading", "Registry filter: UN, statistics offices, courts, certified fact-checkers…", "At least 2 independent trusted sources needed for a verdict"],
    io: `<span class="io-label">AGENT TRACE</span><span class="s">✓ archives.gov</span>   306–232 electoral votes
<span class="s">✓ fec.gov</span>        official 2020 results
<span class="r">✕ patriot-news…</span> not in registry
<span class="r">✕ youtube.com</span>    not in registry`
  },
  {
    h: "Correct, on screen",
    p: "A verdict card appears next to the speech: False, Misleading, Accurate or Unverified. It includes a one-sentence correction, the source links and a confidence score. Low-confidence cases go to a human fact-checker first.",
    li: ["Shown next to the speaker, never covering them", "Sources one click away", "Confidence below 85% goes to human review"],
    io: `<span class="io-label">CARD</span><span class="r">✕ FALSE</span> · confidence 99% · 2.4s
Final certified result: Biden 306,
Trump 232. Popular vote margin ≈ 7M.
<span class="k">sources</span>: archives.gov, fec.gov`
  }
];
function showStep(k) {
  $$(".step").forEach((b, j) => { b.classList.toggle("is-on", j === k); b.setAttribute("aria-selected", String(j === k)); });
  $("#latency-fill").style.width = ((k + 1) / STEPS.length) * 100 + "%";
  const s = STEPS[k], d = $("#step-detail");
  d.innerHTML = `<div><h3>${s.h}</h3><p>${s.p}</p><ul>${s.li.map((x) => `<li>${x}</li>`).join("")}</ul></div><pre class="io">${s.io}</pre>`;
  d.style.animation = "none"; void d.offsetWidth; d.style.animation = "";
}
$$(".step").forEach((b) => b.addEventListener("click", () => showStep(+b.dataset.step)));
showStep(0);

/* ============== HARDWARE ============== */
const HW = [
  { tag: "01 · CAPSULE", h: "Beamforming mic array", p: "Four MEMS microphones focus on the speaker and cut out crowd and room noise, so transcription stays accurate in noisy halls and outdoor rallies." },
  { tag: "02 · LIGHT RING", h: "Status you can see", p: "Green: listening. Amber: checking a claim. Red: a false claim was flagged. The audience and the speaker both know the speech is being fact-checked." },
  { tag: "03 · GOOSENECK", h: "Fits any podium", p: "A standard gooseneck and XLR passthrough, so it replaces or sits beside the existing podium mic. The sound engineer keeps the original audio feed." },
  { tag: "04 · BASE", h: "Edge AI, on the device", p: "A built-in AI chip runs speech-to-text and claim detection locally, in 40+ languages. Only the text of a claim is sent to the agent. Audio never leaves the mic." },
  { tag: "05 · OUTPUTS", h: "Plugs into the broadcast", p: "HDMI and SDI out with a ready-made fact-check overlay for TV control rooms, plus Wi-Fi, 5G and Ethernet so cards also reach the website and social channels." }
];
$$(".hotspot").forEach((b) => b.addEventListener("click", () => {
  const k = +b.dataset.hw, s = HW[k], box = $("#hw-spec");
  $$(".hotspot").forEach((x) => x.classList.toggle("is-on", x === b));
  box.innerHTML = `<span class="hw-spec-tag">${s.tag}</span><h3>${s.h}</h3><p>${s.p}</p>`;
  box.style.animation = "none"; void box.offsetWidth; box.style.animation = "";
}));

/* ============== REGISTRY ============== */
const REGISTRY = [
  { c: "International", n: "United Nations", d: "un.org", e: "UN data & reports" },
  { c: "International", n: "World Health Organization", d: "who.int", e: "Global health data" },
  { c: "International", n: "IMF", d: "imf.org", e: "World Economic Outlook" },
  { c: "International", n: "World Bank", d: "data.worldbank.org", e: "Development indicators" },
  { c: "International", n: "OECD", d: "oecd.org", e: "Economic statistics" },
  { c: "International", n: "IPCC", d: "ipcc.ch", e: "Climate science assessments" },
  { c: "Official statistics", n: "Eurostat", d: "ec.europa.eu/eurostat", e: "EU statistics" },
  { c: "Official statistics", n: "INSEE", d: "insee.fr", e: "French national statistics" },
  { c: "Official statistics", n: "U.S. Census Bureau", d: "census.gov", e: "Population & economy" },
  { c: "Official statistics", n: "Bureau of Labor Statistics", d: "bls.gov", e: "Jobs, wages, inflation" },
  { c: "Official statistics", n: "FBI Crime Data Explorer", d: "cde.ucr.cjis.gov", e: "U.S. crime statistics" },
  { c: "Official statistics", n: "UK Office for National Statistics", d: "ons.gov.uk", e: "UK statistics" },
  { c: "Official records", n: "U.S. National Archives", d: "archives.gov", e: "Electoral College records" },
  { c: "Official records", n: "Federal Election Commission", d: "fec.gov", e: "Official U.S. election results" },
  { c: "Official records", n: "CISA", d: "cisa.gov", e: "Election security" },
  { c: "Official records", n: "U.S. Election Assistance Commission", d: "eac.gov", e: "Election administration" },
  { c: "Official records", n: "EUR-Lex", d: "eur-lex.europa.eu", e: "EU law" },
  { c: "Official records", n: "Légifrance", d: "legifrance.gouv.fr", e: "French law" },
  { c: "Research", n: "NCSL", d: "ncsl.org", e: "U.S. state election law" },
  { c: "Research", n: "NBER", d: "nber.org", e: "Economic research" },
  { c: "Research", n: "NASA", d: "nasa.gov", e: "Climate & earth science" },
  { c: "Certified fact-checkers", n: "AFP Fact Check", d: "factcheck.afp.com", e: "IFCN signatory" },
  { c: "Certified fact-checkers", n: "Reuters Fact Check", d: "reuters.com/fact-check", e: "IFCN signatory" },
  { c: "Certified fact-checkers", n: "PolitiFact", d: "politifact.com", e: "IFCN signatory" },
  { c: "Certified fact-checkers", n: "FactCheck.org", d: "factcheck.org", e: "IFCN signatory" },
  { c: "Certified fact-checkers", n: "Full Fact", d: "fullfact.org", e: "IFCN signatory" }
];
(function registry() {
  const cats = ["All", ...new Set(REGISTRY.map((r) => r.c))];
  const chips = $("#chips"), grid = $("#source-grid");
  chips.innerHTML = cats.map((c, i) => `<button type="button" class="chip${i ? "" : " is-on"}" data-c="${c}" aria-pressed="${!i}">${c}<span>${c === "All" ? REGISTRY.length : REGISTRY.filter((r) => r.c === c).length}</span></button>`).join("");
  const render = (c) => {
    grid.innerHTML = REGISTRY.filter((r) => c === "All" || r.c === c).map((r, i) =>
      `<li style="animation-delay:${i * 25}ms"><a href="https://${r.d}" target="_blank" rel="noopener noreferrer"><small>${r.c.toUpperCase()}</small><b>${r.n}</b><em>${r.d} · ${r.e}</em></a></li>`).join("");
  };
  chips.addEventListener("click", (e) => {
    const b = e.target.closest(".chip"); if (!b) return;
    $$(".chip", chips).forEach((x) => { x.classList.toggle("is-on", x === b); x.setAttribute("aria-pressed", String(x === b)); });
    render(b.dataset.c);
  });
  render("All");
})();
