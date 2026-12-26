"use strict";
/* Обучение внутри программы: кнопка «?» (справка и уроки), окно «Что нового», «Первые шаги». Файл одинаков в бесплатной
   и Pro; тексты — help-common.json и help-free.json или help-pro.json (оба языка сразу, поэтому translate="no").
   Уроки ничего не записывают и сами не нажимают кнопок: только открывают раздел и подсвечивают место. */
const Guide = (() => {
  const W = {
    help:["Help","Справка"], search:["Search…","Поиск…"], lessons:["Lessons","Уроки"], here:["This screen","Этот экран"], all:["All topics","Все темы"],
    steps:["steps","шагов"], news:["What's new","Что нового"], manual:["Full manual →","Полный мануал →"], back:["← Back","← Назад"], params:["Settings","Параметры"],
    show:["Show me","Показать"], more:["Read more","Подробнее"], close:["Close","Закрыть"], next:["Next","Дальше"], prev:["Back","Назад"], skip:["Skip","Пропустить"], done:["Done","Готово"],
    none:["Nothing found","Ничего не нашлось"], key:["needs a key","нужен ключ"], passed:["Completed","Пройден"],
    found:["Found","Найдено"], fail:["Could not load the help. Reload the page.","Справка не загрузилась. Обновите страницу."],
    hello:["Take a one-minute tour?\n\nSix short steps: connecting Move, projects, samples and presets. You can always find it under “?” at the top.",
           "Показать программу за минуту?\n\nШесть коротких шагов: подключение Move, проекты, сэмплы и пресеты. Потом это всегда можно найти под «?» вверху."],
    yes:["Show me","Показать"], no:["Not now","Не сейчас"]};
  const NAMES = {start:["Getting started","Начало"], projects:["Projects","Проекты"], key:["Key and tempo","Тональность и темп"], listen:["Listening","Прослушивание"],
    clips:["Tracks and clips","Треки и клипы"], drumgen:["Drum generator","Генератор ударных"], samples:["Samples","Сэмплы"], presets:["Presets","Пресеты"],
    history:["History","История"], schwung:["Schwung","Schwung"], app:["The app","Программа"], safety:["Safety","Безопасность"], trouble:["If something goes wrong","Если что-то не работает"]};
  const ru = () => LANG === "ru", w = k => W[k][ru() ? 1 : 0], tx = o => o ? (ru() ? o.ru : o.en) : "";
  const md = s => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`(.+?)`/g, "<code>$1</code>");
  let D = null, st = {edition:"free", version:"0", lessons:[], dots:[]}, view = {name:"home"}, busy = true, run = null, panel, hole, card;

  /* ── чистая логика (проверяется через Node) ── */
  const num = v => String(v || "0").split(".").map(Number);
  const cmp = (a, b) => { const x = num(a), y = num(b); for(let i = 0; i < 3; i++) if((x[i]||0) !== (y[i]||0)) return (x[i]||0) - (y[i]||0); return 0; };
  /* какие новинки показать: known — версия, которую человек уже видел (null — программой пользовался, но записи нет) */
  function pickNews(news, current, known){
    const all = news.filter(n => cmp(n.version, current) <= 0).sort((a, b) => cmp(b.version, a.version));
    return known ? all.filter(n => cmp(n.version, known) > 0).slice(0, 6) : all.slice(0, 4);
  }
  /* из исходников номер версии ещё старый, а новинки следующей уже есть — показываем и их */
  const currentOf = (version, frozen, news) => frozen ? version : news.reduce((v, n) => cmp(n.version, v) > 0 ? n.version : v, version);
  function search(topics, q){
    const words = q.toLowerCase().split(/\s+/).filter(Boolean), text = o => Object.values(o || {}).join(" ").toLowerCase();
    return topics.map(t => {
      const title = text(t.title), rest = [t.what, ...(t.steps||[]), ...(t.notes||[]), ...(t.params||[]).flatMap(p => [p.label, p.what, p.values])].map(text).join(" ");
      return words.every(x => title.includes(x) || rest.includes(x)) ? [words.every(x => title.includes(x)) ? 0 : 1, t] : null;
    }).filter(Boolean).sort((a, b) => a[0] - b[0]).map(x => x[1]);
  }

  const topic = id => D.topics.find(t => t.id === id), lesson = id => D.lessons.find(l => l.id === id);
  const locked = l => !!l.pro && !S.pro?.licensed;
  const post = b => { Object.assign(st, b); api("POST", "/api/guide", b).catch(() => {}); };
  const visible = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const find = sel => sel ? [...document.querySelectorAll(sel)].find(visible) || null : null;

  /* ── что сейчас на экране ── */
  function here(){
    const own = [];
    if(find("#pe")) own.push("midi-editor");
    if(find("#se")) own.push("sample-editor", "slice");
    if(find("#ed")) own.push("sample-edit-simple");
    if(find("#gen")) own.push("drumgen");
    const sect = S.view === "samples" ? ["samples"] : S.view === "presets" ? ["presets"]
      : !find("#insp .tabs") ? ["start", "projects", "listen"] : S.tab === "clips" ? ["clips"] : S.tab === "history" ? ["history", "safety"] : ["projects", "key"];
    return [...own.map(topic).filter(Boolean), ...D.topics.filter(t => sect.includes(t.section) && !own.includes(t.id))];
  }

  /* ── панель справки ── */
  const li = t => `<button class="hl-i" data-topic="${t.id}"><span>${esc(tx(t.title))}</span>${t.pro ? '<i class="hl-pro">Pro</i>' : ""}</button>`;
  function home(){
    const L = D.lessons.map(l => `<button class="hl-i" data-lesson="${l.id}"><span>${esc(tx(l.title))}</span>${l.pro ? `<i class="hl-pro">Pro${locked(l) ? " · "+w("key") : ""}</i>` : ""}<em>${
      st.lessons.includes(l.id) ? `<b title="${w("passed")}">✓</b>` : l.steps.length+" "+w("steps")}</em></button>`).join("");
    const sect = Object.keys(NAMES).map(s => [s, D.topics.filter(t => t.section === s)]).filter(x => x[1].length);
    return `<h3>${w("lessons")}</h3>${L}<h3>${w("here")}</h3><div class="hl-here">${here().map(li).join("")}</div><h3>${w("all")}</h3>${
      sect.map(([s, ts]) => `<details><summary>${esc(NAMES[s][ru() ? 1 : 0])}</summary>${ts.map(li).join("")}</details>`).join("")}`;
  }
  /* «Этот экран» идёт за программой: раздел, вкладка или редактор сменились — меняется только этот список, прокрутка на месте */
  function follow(){
    const box = !panel.hidden && D && view.name === "home" && panel.querySelector(".hl-here"); if(!box) return;
    const now = here(), ids = [...box.children].map(b => b.dataset.topic).join();
    if(now.map(t => t.id).join() !== ids) box.innerHTML = now.map(li).join("");
  }
  function topicHTML(t){
    const l = D.lessons.find(x => x.topic === t.id);
    return `<button class="hl-back" data-home>${w("back")}</button><h2>${esc(tx(t.title))}${t.pro ? ' <i class="hl-pro">Pro</i>' : ""}</h2><p>${md(tx(t.what))}</p>${
      l ? `<button class="primary" data-lesson="${l.id}">${w("show")}</button>` : ""}${
      t.steps?.length ? `<ol>${t.steps.map(s => `<li>${md(tx(s))}</li>`).join("")}</ol>` : ""}${
      t.params?.length ? `<h3>${w("params")}</h3><dl>${t.params.map(p => `<dt>${esc(tx(p.label))}</dt><dd>${md(tx(p.what))}${p.values ? `<small>${md(tx(p.values))}</small>` : ""}</dd>`).join("")}</dl>` : ""}${
      (t.notes||[]).map(n => `<p class="hl-note">${md(tx(n))}</p>`).join("")}`;
  }
  const newsHTML = items => items.map(n => `<div class="hl-news"><b>${esc(tx(n.title))}</b><p>${md(tx(n.text))}</p>${
    n.lesson ? `<button data-lesson="${n.lesson}">${w("show")}</button>` : n.topic ? `<button data-topic="${n.topic}">${w("more")}</button>` : ""}</div>`).join("");
  function draw(){
    const body = panel.querySelector(".hl-body"), q = panel.querySelector("input");
    panel.querySelector("h2.hl-t").textContent = w("help"); q.placeholder = w("search"); q.setAttribute("aria-label", w("search"));
    panel.querySelector("[data-news]").textContent = w("news"); panel.querySelector("[data-close]").setAttribute("aria-label", w("close"));
    const a = panel.querySelector("a"); a.textContent = w("manual");
    a.href = "https://krjuka.github.io/MoveManager/manual/" + "?lang=" + (ru() ? "ru" : "en") + (view.name === "topic" ? "#"+view.id : "");
    if(!D){ body.innerHTML = `<p>${w("fail")}</p>`; return; }
    if(view.name === "search"){ const r = search(D.topics, q.value); body.innerHTML = r.length ? r.map(li).join("") : `<p>${w("none")}</p>`; }
    else if(view.name === "topic") body.innerHTML = topicHTML(topic(view.id));
    else if(view.name === "news"){
      const cur = currentOf(st.version, st.frozen, D.news), all = D.news.filter(n => cmp(n.version, cur) <= 0).sort((x, y) => cmp(y.version, x.version));
      body.innerHTML = `<button class="hl-back" data-home>${w("back")}</button><h2>${w("news")}</h2>` +
        [...new Set(all.map(n => n.version))].map(v => `<h3>${v}</h3>${newsHTML(all.filter(n => n.version === v))}`).join("");
    }
    else body.innerHTML = home();
    body.scrollTop = 0;
  }
  function place(){ panel.style.top = $("header").getBoundingClientRect().bottom + "px"; }
  function open(v = {name:"home"}){ view = v; if(v.name !== "search") panel.querySelector("input").value = ""; place(); panel.hidden = false; $("#helpBtn").classList.add("on"); draw(); }
  function close(){ panel.hidden = true; $("#helpBtn").classList.remove("on"); }
  function click(e){
    const b = e.target.closest("button"); if(!b) return;
    if(b.dataset.topic){ hideNews(); open({name:"topic", id:b.dataset.topic}); }
    else if(b.dataset.lesson){ hideNews(); start(b.dataset.lesson); }
    else if("home" in b.dataset) open();
    else if("news" in b.dataset) open({name:"news"});
    else if("close" in b.dataset){ hideNews(); close(); }
  }

  /* ── «Что нового» ── */
  let news;
  function showNews(items){
    news.querySelector(".box").innerHTML = `<h4>${w("news")}</h4>${newsHTML(items)}<div class="row"><button class="primary" data-close>${w("close")}</button></div>`;
    news.classList.add("on"); news.querySelector("[data-close]").focus();
  }
  const hideNews = () => news.classList.remove("on");

  /* ── точки на новых кнопках: правила CSS, чтобы они переживали перерисовку панелей ── */
  function dots(){
    const on = D.news.filter(n => n.sel && st.dots.includes(n.id));
    $("#guideDots").textContent = on.map(n => `${n.sel}{position:relative}${n.sel}::after{content:"";position:absolute;top:-3px;right:-3px;width:7px;height:7px;border-radius:50%;background:var(--accent);pointer-events:none}`).join("");
  }
  const undot = ids => { const left = st.dots.filter(x => !ids.includes(x)); if(left.length !== st.dots.length){ post({dots:left}); dots(); } };

  /* ── урок ── */
  const PREP = {
    projects: () => setView("projects"), samples: () => setView("samples"), presets: () => setView("presets"),
    tracks: () => tab("tracks"), clips: () => tab("clips"), history: () => tab("history")};
  function tab(t){ setView("projects"); if(S.tab !== t){ S.tab = t; renderInspector(); } }
  function start(id){
    const l = lesson(id); if(!l) return;
    close(); stop(); run = {l, i:0, at:null, tick:setInterval(aim, 200)};
    hole.hidden = card.hidden = false; step(0);
  }
  function stop(){ if(!run) return; clearInterval(run.tick); run = null; hole.hidden = card.hidden = true; }
  function finish(){
    const {l} = run; stop();
    if(!st.lessons.includes(l.id)) post({lessons:[...st.lessons, l.id]});
    undot(D.news.filter(n => n.lesson === l.id).map(n => n.id));
  }
  function step(i){
    run.i = i; run.at = undefined;
    const s = run.l.steps[i]; if(s.prep) PREP[s.prep]?.();
    aim();
  }
  function text(say){
    const {l, i} = run, last = i === l.steps.length - 1;
    card.innerHTML = `<div class="gc-t"><span>${esc(tx(l.title))}</span><span>${i+1} / ${l.steps.length}</span></div><p>${md(tx(say))}</p>
      <div class="row"><button class="ghost" data-g="skip">${last ? "" : w("skip")}</button><button data-g="prev" ${i ? "" : "disabled"}>${w("prev")}</button><button class="primary" data-g="next">${w(last ? "done" : "next")}</button></div>`;
    if(last) card.querySelector("[data-g=skip]").style.visibility = "hidden";
    if(!["INPUT","TEXTAREA"].includes(document.activeElement?.tagName)) card.querySelector("[data-g=next]").focus({preventScroll:true});
  }
  /* место подсветки: проверяется пять раз в секунду — панели перерисовываются, элемент может появиться позже */
  function aim(){
    const s = run.l.steps[run.i], waits = s.wait || [];
    let el = find(s.sel), at = el ? "sel" : "none", say = s.text;
    if(!el) for(const [n, o] of waits.entries()){ const x = find(o.sel); if(x){ el = x; at = "wait"+n; say = o.text; break; } }
    if(at !== run.at){ run.at = at; if(el) el.scrollIntoView({block:"nearest"}); text(say); }
    hole.classList.toggle("off", !el);
    const vw = innerWidth, vh = innerHeight, c = card.getBoundingClientRect();
    if(!el){ card.style.left = (vw - c.width)/2 + "px"; card.style.top = (vh - c.height)/2 + "px"; return; }
    const r = el.getBoundingClientRect(), p = 5, x = Math.max(0, r.left-p), y = Math.max(0, r.top-p), x2 = Math.min(vw, r.right+p), y2 = Math.min(vh, r.bottom+p);
    Object.assign(hole.style, {left:x+"px", top:y+"px", width:x2-x+"px", height:y2-y+"px"});
    const g = 12, clamp = (v, hi) => Math.max(g, Math.min(hi - g, v));
    // карточка — там, где не закрывает подсвеченное: снизу, сверху, слева, справа; иначе в углу внутри
    const spots = [[x, y2+g], [x, y-g-c.height], [x-g-c.width, y], [x2+g, y]].filter(([l, t]) => t >= g && t+c.height <= vh-g && (t >= y2 || t+c.height <= y || l >= g && l+c.width <= vw-g));
    const [l, t] = spots[0] || [x2-c.width-g, y2-c.height-g];
    card.style.left = clamp(l, vw-c.width) + "px"; card.style.top = clamp(t, vh-c.height) + "px";
  }
  const go = d => { const i = run.i + d; if(i < 0) return; if(i >= run.l.steps.length) finish(); else step(i); };

  /* ── запуск ── */
  async function load(){
    const own = st.edition === "pro" ? "pro" : "free", get = f => fetch("/static/help-"+f+".json").then(r => r.json());
    const [a, b] = await Promise.all([get("common"), get(own)]);
    const mark = x => own === "pro" ? {...x, pro:true} : x;
    D = {topics:[...a.topics, ...b.topics.map(mark)], lessons:[...(a.lessons||[]), ...(b.lessons||[]).map(mark)], news:b.news||[]};
  }
  const quiet = async () => { while($(".modal.on") || run) await new Promise(r => setTimeout(r, 700)); };
  async function welcome(){
    const cur = currentOf(st.version, st.frozen, D.news);
    if(st.first){
      await quiet();
      const yes = await ask(w("hello"), {ok:w("yes"), no:w("no")});
      post({version:cur}); if(yes) start("first-steps");
      return;
    }
    const items = pickNews(D.news, cur, st.known);
    if(items.length){ await quiet(); showNews(items); post({version:cur, dots:[...new Set([...st.dots, ...items.filter(n => n.sel).map(n => n.id)])]}); dots(); }
    else if(!st.known || cmp(cur, st.known) > 0) post({version:cur});
  }
  async function init(){
    const make = (html, cls) => { const e = document.createElement("div"); e.className = cls; e.setAttribute("translate", "no"); e.innerHTML = html; document.body.append(e); return e; };
    panel = make('<div class="hl-h"><h2 class="hl-t"></h2><button class="ghost" data-close>×</button></div><input type="search"><div class="hl-body"></div><div class="hl-f"><button class="ghost" data-news></button><a target="_blank" rel="noopener"></a></div>', "helppanel");
    panel.id = "help"; panel.hidden = true;
    hole = make("", "guidehole"); card = make("", "guidecard"); hole.hidden = card.hidden = true; card.setAttribute("role", "dialog");
    news = make('<div class="box newsbox"></div>', "modal"); news.id = "whatsNew";
    document.head.append(Object.assign(document.createElement("style"), {id:"guideDots"}));
    panel.addEventListener("click", click);
    news.addEventListener("click", e => { if(e.target === news) hideNews(); else click(e); });
    panel.querySelector("input").oninput = e => { view = {name:e.target.value.trim() ? "search" : "home"}; draw(); };
    card.addEventListener("click", e => { const g = e.target.closest("[data-g]")?.dataset.g; if(!g || !run) return; if(g === "skip") stop(); else go(g === "next" ? 1 : -1); });
    $("#helpBtn").onclick = () => panel.hidden ? open() : close();
    $("#langBtn").addEventListener("click", () => { if(!panel.hidden) draw(); if(run) run.at = undefined; });
    setInterval(follow, 250);
    addEventListener("resize", () => { if(!panel.hidden) place(); });
    document.addEventListener("click", e => { if(!D || !st.dots.length || !(e.target instanceof Element)) return;
      undot(D.news.filter(n => n.sel && st.dots.includes(n.id) && e.target.closest(n.sel)).map(n => n.id)); }, true);
    document.addEventListener("keydown", e => {
      const stopIt = () => { e.preventDefault(); e.stopImmediatePropagation(); };
      if(news.classList.contains("on")){ if(e.key === "Escape"){ stopIt(); hideNews(); } else if(e.key === "Backspace" || e.key === "Delete") stopIt(); return; }
      if($(".modal.on")) return;
      const typing = ["INPUT","TEXTAREA","SELECT"].includes(e.target.tagName);
      if(run){
        if(e.key === "Escape"){ stopIt(); stop(); }
        else if(!typing && (e.key === "ArrowRight" || e.key === "ArrowLeft")){ stopIt(); go(e.key === "ArrowRight" ? 1 : -1); }
      }else if(!panel.hidden && e.key === "Escape"){ stopIt(); close(); }
      else if(panel.contains(e.target) && (e.key === "Backspace" || e.key === "Delete")) e.stopImmediatePropagation();
    }, true);
    try{
      const r = await api("GET", "/api/guide");
      st = {edition:r.edition, version:r.version, frozen:r.frozen, first:r.first, known:r.seen.version || null, lessons:r.seen.lessons || [], dots:r.seen.dots || []};
      await load(); dots();
      await new Promise(ok => setTimeout(ok, 3000));       // сначала вход на Move и окно обновления
      for(let i = 0; i < 45 && !S.updChecked; i++) await new Promise(ok => setTimeout(ok, 200));
      await welcome();
    }catch(e){ console.warn("guide", e); }
    busy = false;
  }
  return {init, open, close, start, stop, pickNews, currentOf, search, cmp, busy: () => busy || !!run, state: () => ({D, st, run})};
})();
if(typeof document !== "undefined") Guide.init();
