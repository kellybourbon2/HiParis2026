/* SubtitlesForTruth concept site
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
    { q: "“This is an embarrassment to our country.”", v: "opinion", c: "An opinion, not a factual claim, so SubtitlesForTruth doesn't check it.", s: "no check needed" }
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
  source: location.protocol === "file:" ? "sim" : "video", // real clip by default; animated version is the fallback
  mode: "browser",
  events: [], idx: 0, lastT: -1, playing: false,
  simT: 0, raf: 0, lastFrame: 0,
  player: null, ytReady: false, ytFailed: false, poll: 0,
  stats: null
};

const el = {
  device: $("#device"), caption: $("#live-caption"), alert: $("#screen-alert"), consoleBox: $("#agent-console"),
  feed: $("#feed"), empty: $("#feed-empty"), status: $("#status-pill"), clock: $("#clip-clock"),
  transcript: $("#transcript"), summary: $("#summary"), playBtn: $("#play-btn"), sim: $("#sim-stage"),
  notice: $("#video-notice"), simLed: $("#sim-led"), poster: $("#video-poster"), yt: $("#yt-player")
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
  } else {
    if (demo.player && demo.ytReady) demo.player.playVideo();
    // watchdog: if the video hasn't started after 8 s, fall back to the animation (no black screen)
    clearTimeout(demo.watch);
    demo.watch = setTimeout(() => {
      const st = demo.player && demo.player.getPlayerState ? demo.player.getPlayerState() : -1;
      if (demo.source === "video" && demo.playing && st !== 1) ytFail("The video didn't start in your browser, so here is the animated version.");
    }, 8000);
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
  s.onerror = () => ytFail("The YouTube player couldn't load. Showing the animated version instead.");
  document.head.appendChild(s);
  setTimeout(() => { if (!demo.ytReady && demo.source === "video") ytFail("The YouTube player is taking too long. Showing the animated version instead."); }, 9000);
}
function createPlayer() {
  if (demo.player) return;
  demo.player = new YT.Player("yt-player", {
    host: "https://www.youtube-nocookie.com",
    videoId: CLIP.videoId,
    playerVars: { start: CLIP.start, end: CLIP.end, rel: 0, modestbranding: 1, playsinline: 1, cc_load_policy: 0, iv_load_policy: 3 },
    events: {
      onReady: () => { demo.ytReady = true; el.yt = $("#yt-player"); if (demo.playing) demo.player.playVideo(); },
      onError: () => ytFail("This video can't be embedded here. Showing the animated version instead."),
      onStateChange: (e) => {
        const S = YT.PlayerState;
        if (e.data === S.PLAYING) {
          clearTimeout(demo.watch); el.poster.hidden = true;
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
  el.poster.hidden = src !== "video" || (demo.player && demo.player.getPlayerState && demo.player.getPlayerState() !== 5 && demo.player.getPlayerState() !== -1);
  clearTimeout(demo.watch);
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
  browser: "Web: you installed the extension, and fact-checks open in a side panel next to the video.",
  social: "Social: with the extension installed, a correction sheet slides up over the video in your feed.",
  tv: "TV: the channel chose to use the SubtitlesForTruth mic, and corrections share the screen with the speech."
};
$$("[data-mode]").forEach((b) => b.addEventListener("click", () => {
  demo.mode = b.dataset.mode;
  el.device.dataset.mode = demo.mode;
  $$("[data-mode]").forEach((x) => { const on = x === b; x.classList.toggle("is-on", on); x.setAttribute("aria-pressed", String(on)); });
  $("#mode-caption").textContent = demo.on ? MODE_CAPTIONS[demo.mode] : OFF_CAPTION;
}));

/* ---- Opt-in switch: the viewer decides ---- */
const OFF_CAPTION = "SubtitlesForTruth is off: no extension, no overlay. The video plays exactly as published.";
demo.on = true;
function setOn(on) {
  demo.on = on;
  el.device.classList.toggle("cs-off", !on);
  $("#off-note").hidden = on;
  const sw = $("#cs-switch");
  sw.classList.toggle("is-on", on); sw.setAttribute("aria-checked", String(on));
  $("span", sw).textContent = on ? "ON" : "OFF";
  $("#mode-caption").textContent = on ? MODE_CAPTIONS[demo.mode] : OFF_CAPTION;
}
$("#cs-switch").addEventListener("click", () => setOn(!demo.on));

const big = $("#big-switch");
big.addEventListener("click", () => {
  const on = !big.classList.contains("is-on");
  big.classList.toggle("is-on", on); big.setAttribute("aria-checked", String(on));
  $("#big-switch-label").innerHTML = on ? "<b>ON</b>: you see corrections next to the video" : "<b>OFF</b>: the video, exactly as published";
});

/* init demo */
buildEvents();
resetState();
$$("[data-source]").forEach((b) => { const on = b.dataset.source === demo.source; b.classList.toggle("is-on", on); b.setAttribute("aria-pressed", String(on)); });
el.sim.hidden = demo.source !== "sim";
el.poster.hidden = demo.source !== "video";
el.poster.style.backgroundImage = `url(https://i.ytimg.com/vi/${CLIP.videoId}/hqdefault.jpg)`;
el.poster.addEventListener("click", play);
if (demo.source === "video") loadYouTube();

/* ============== HARDWARE ============== */
const HW = [
  { tag: "1 · MICROPHONE", h: "Hears only the speaker", p: "A directional mic array focuses on the person at the podium and filters out crowd noise." },
  { tag: "2 · STATUS LIGHT", h: "Everyone can see it", p: "Green: listening. Amber: checking a claim. Red: a false claim was flagged." },
  { tag: "3 · ON-DEVICE AI", h: "Audio stays in the mic", p: "Speech-to-text runs inside the base. Only the text of a claim is sent to be checked." },
  { tag: "4 · OUTPUT", h: "Plugs into the broadcast", p: "HDMI/SDI output sends a ready-made fact-check overlay to the TV control room." }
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
