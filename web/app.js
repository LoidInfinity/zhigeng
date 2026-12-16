(() => {
  "use strict";

  const ROUTES = {
    inbox: "收件箱",
    sources: "监控",
    channels: "推送渠道",
    settings: "设置",
  };

  const BROWSER_ALERT_KEY = "zhigeng.browserAlerts";

  const S = {
    session: null,
    data: null,
    route: "inbox",
    filter: "all",
    modal: null,
    modalSeq: 0,
    localRunning: new Set(),
    knownIds: new Set(),
    alertsPrimed: false,
    pollTimer: null,
    loginMessage: "",
    lock: false,
  };

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  const ESCAPES = {
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  };

  function esc(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => ESCAPES[char]);
  }

  function truncate(value, limit) {
    const text = String(value ?? "");
    return text.length > limit ? `${text.slice(0, limit - 1)}…` : text;
  }

  const ICONS = {
    inbox:
      '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11Z"/>',
    radar:
      '<circle cx="12" cy="12" r="9"/><path d="M12 12 19 5"/><path d="M12 7a5 5 0 0 1 5 5"/><circle cx="12" cy="12" r="1.2" fill="currentColor" stroke="none"/>',
    send: '<path d="m22 2-7 20-4-9-9-4Z"/><path d="M22 2 11 13"/>',
    settings:
      '<path d="M4 6h10"/><path d="M18 6h2"/><circle cx="16" cy="6" r="2"/><path d="M4 12h2"/><path d="M10 12h10"/><circle cx="8" cy="12" r="2"/><path d="M4 18h10"/><path d="M18 18h2"/><circle cx="16" cy="18" r="2"/>',
    plus: '<path d="M12 5v14"/><path d="M5 12h14"/>',
    x: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
    play: '<path d="m7 4 13 8-13 8Z"/>',
    upload:
      '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m17 8-5-5-5 5"/><path d="M12 3v12"/>',
    download:
      '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/><path d="M12 15V3"/>',
    sparkles:
      '<path d="M12 3l1.6 4.4L18 9l-4.4 1.6L12 15l-1.6-4.4L6 9l4.4-1.6Z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8Z"/><path d="M5 15l.6 1.4L7 17l-1.4.6L5 19l-.6-1.4L3 17l1.4-.6Z"/>',
    check: '<path d="m20 6-11 11-5-5"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    trash:
      '<path d="M3 6h18"/><path d="M8 6V4h8v2"/><path d="m19 6-1 14H6L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/>',
    external:
      '<path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>',
    bell:
      '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9"/><path d="M10 21h4"/>',
    lock:
      '<rect x="4" y="10" width="16" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',
    zap: '<path d="M13 2 3 14h7l-1 8 10-12h-7Z"/>',
    link:
      '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
    chart: '<path d="M3 3v18h18"/><path d="m7 15 4-4 3 3 5-6"/>',
    github:
      '<path d="M9 19c-5 1.5-5-2.5-7-3m14 6v-3.87a3.37 3.37 0 0 0-.94-2.61c3.14-.35 6.44-1.54 6.44-7A5.44 5.44 0 0 0 20 4.77 5.07 5.07 0 0 0 19.91 1S18.73.65 16 2.48a13.38 13.38 0 0 0-7 0C6.27.65 5.09 1 5.09 1A5.07 5.07 0 0 0 5 4.77a5.44 5.44 0 0 0-1.5 3.78c0 5.42 3.3 6.61 6.44 7A3.37 3.37 0 0 0 9 18.13V22"/>',
    chat: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2Z"/>',
    globe:
      '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3a15 15 0 0 1 0 18"/><path d="M12 3a15 15 0 0 0 0 18"/>',
    "chevron-right": '<path d="m9 18 6-6-6-6"/>',
    rotate: '<path d="M21 12a9 9 0 1 1-2.64-6.36"/><path d="M21 3v6h-6"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5"/><path d="M12 8h.01"/>',
    alert:
      '<path d="M12 9v4"/><path d="M12 17h.01"/><path d="M10.3 3.7 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.7a2 2 0 0 0-3.4 0Z"/>',
  };

  function icon(name, size = 18, className = "") {
    return `<svg class="icon ${className}" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ICONS.info}</svg>`;
  }

  function brandHTML(compact = false) {
    return `<span class="brand-mark">${icon("radar", compact ? 18 : 21)}</span><span class="brand-copy"><span class="brand-name">知更</span>${compact ? "" : '<span class="brand-sub">只让重要的事来找你</span>'}</span>`;
  }

  function radarHTML(extraClass = "") {
    return `<div class="radar ${extraClass}" aria-hidden="true">
      <span class="radar-ring r1"></span>
      <span class="radar-ring r2"></span>
      <span class="radar-ring r3"></span>
      <span class="radar-ring r4"></span>
      <span class="radar-sweep"></span>
      <span class="radar-dot d1"></span>
      <span class="radar-dot d2"></span>
      <span class="radar-dot d3"></span>
    </div>`;
  }

  async function api(path, options = {}) {
    const opts = {
      method: options.method || "GET",
      credentials: "same-origin",
      headers: { Accept: "application/json", ...(options.headers || {}) },
    };
    if (Object.prototype.hasOwnProperty.call(options, "body")) {
      const body = options.body;
      if (body instanceof Blob || body instanceof ArrayBuffer || body instanceof FormData) {
        opts.body = body;
      } else {
        opts.headers["Content-Type"] = "application/json";
        opts.body = JSON.stringify(body);
      }
    }
    let response;
    try {
      response = await fetch(path, opts);
    } catch (error) {
      throw new Error("无法连接到知更服务，请确认服务正在运行。");
    }
    let payload = null;
    const text = await response.text();
    if (text) {
      try {
        payload = JSON.parse(text);
      } catch (error) {
        payload = { error: text };
      }
    }
    if (!response.ok) {
      if (response.status === 401 && path !== "/api/login") {
        handleUnauthorized();
      }
      const error = new Error((payload && payload.error) || `请求失败（${response.status}）`);
      error.status = response.status;
      throw error;
    }
    return payload;
  }

  function toast(message, type = "info", duration = 4200) {
    const root = $("#toast-root");
    if (!root) return;
    const node = document.createElement("div");
    node.className = `toast ${type}`;
    const iconName = type === "error" ? "alert" : type === "success" ? "check" : type === "warn" ? "alert" : "info";
    node.innerHTML = `${icon(iconName, 16)}<span>${esc(message)}</span>`;
    root.appendChild(node);
    while (root.children.length > 3) {
      root.firstElementChild.remove();
    }
    window.setTimeout(() => {
      node.classList.add("leaving");
      window.setTimeout(() => node.remove(), 220);
    }, duration);
  }

  function parseDate(value) {
    if (!value) return null;
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? null : date;
  }

  function pad(value) {
    return String(value).padStart(2, "0");
  }

  function fmtTime(value, withYear = false) {
    const date = parseDate(value);
    if (!date) return "—";
    const base = `${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
    return withYear ? `${date.getFullYear()}-${base}` : base;
  }

  function timeAgo(value) {
    const date = parseDate(value);
    if (!date) return "—";
    const seconds = Math.max(0, (Date.now() - date.getTime()) / 1000);
    if (seconds < 45) return "刚刚";
    if (seconds < 3600) return `${Math.max(1, Math.floor(seconds / 60))} 分钟前`;
    if (seconds < 86400) return `${Math.floor(seconds / 3600)} 小时前`;
    if (seconds < 86400 * 7) return `${Math.floor(seconds / 86400)} 天前`;
    return fmtTime(value, date.getFullYear() !== new Date().getFullYear());
  }

  function timeUntil(value) {
    const date = parseDate(value);
    if (!date) return "—";
    const diff = date.getTime() - Date.now();
    if (diff <= 0) return "即将运行";
    const minutes = Math.ceil(diff / 60000);
    if (minutes < 60) return `${minutes} 分钟后`;
    const hours = Math.floor(minutes / 60);
    const rest = minutes % 60;
    if (hours < 24) return rest ? `${hours} 小时 ${rest} 分钟后` : `${hours} 小时后`;
    const days = Math.floor(hours / 24);
    return days <= 14 ? `${days} 天后` : fmtTime(value);
  }

  function fmtDuration(ms) {
    if (ms === null || ms === undefined) return "—";
    if (ms < 1000) return `${ms} 毫秒`;
    return `${(ms / 1000).toFixed(1)} 秒`;
  }

  function fmtBytes(size) {
    if (!Number.isFinite(size)) return "";
    if (size < 1024) return `${size} B`;
    if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
    return `${(size / 1024 / 1024).toFixed(1)} MB`;
  }

  function currentSource(id) {
    return (S.data?.sources || []).find((source) => source.id === id) || null;
  }

  function currentChannel(id) {
    return (S.data?.channels || []).find((channel) => channel.id === id) || null;
  }

  function isRunningSource(id) {
    return S.localRunning.has(id) || Boolean(currentSource(id)?.running);
  }

  function sourceStatus(source) {
    if (isRunningSource(source.id)) return { label: "检查中", cls: "running" };
    if (!source.enabled) return { label: "已暂停", cls: "paused" };
    if (source.lastRun && ["error", "timeout"].includes(source.lastRun.status)) {
      return { label: "上次失败", cls: "error" };
    }
    if (source.lastRun && source.lastRun.status === "success") return { label: "运行正常", cls: "ok" };
    return { label: "等待首次检查", cls: "idle" };
  }

  function sourceLastLine(source) {
    if (isRunningSource(source.id)) {
      return `<div class="source-last-line"><span class="spinner"></span><span>正在执行脚本…</span></div>`;
    }
    const run = source.lastRun;
    if (!run) {
      return `<div class="source-last-line"><span>还没有运行记录，点“立即检查”试一试。</span></div>`;
    }
    if (run.status === "error" || run.status === "timeout") {
      return `<div class="source-last-line error">${icon("alert", 13)}<span>${esc(truncate(run.error || "检查失败", 130))}</span></div>`;
    }
    if (run.warnings) {
      return `<div class="source-last-line warn">${icon("alert", 13)}<span>${esc(truncate(run.warnings, 130))}</span></div>`;
    }
    return `<div class="source-last-line">${icon("check", 13)}<span>上次：${esc(truncate(run.summary || "检查完成", 110))}</span></div>`;
  }

  const TEMPLATE_VISUALS = {
    "github-status": { icon: "github", tone: "" },
    "openai-status": { icon: "sparkles", tone: "tone-violet" },
    "codex-reset": { icon: "rotate", tone: "tone-coral" },
    "stock-close": { icon: "chart", tone: "tone-amber" },
  };

  function templateVisual(templateId) {
    return TEMPLATE_VISUALS[templateId] || { icon: "radar", tone: "" };
  }

  function sourceVisual(source) {
    if (TEMPLATE_VISUALS[source.id]) return TEMPLATE_VISUALS[source.id];
    for (const [prefix, visual] of Object.entries(TEMPLATE_VISUALS)) {
      if (source.id.startsWith(prefix)) return visual;
    }
    return { icon: "radar", tone: "" };
  }

  const CHANNEL_VISUALS = {
    ntfy: { icon: "bell", tone: "tone-coral" },
    bark: { icon: "bell", tone: "tone-amber" },
    telegram: { icon: "send", tone: "tone-sky" },
    wecom: { icon: "chat", tone: "" },
    feishu: { icon: "chat", tone: "tone-sky" },
    dingtalk: { icon: "chat", tone: "tone-violet" },
    webhook: { icon: "link", tone: "tone-violet" },
  };

  function channelVisual(type) {
    return CHANNEL_VISUALS[type] || { icon: "send", tone: "" };
  }

  function hostOf(url) {
    try {
      return new URL(url).host;
    } catch (error) {
      return String(url || "—");
    }
  }

  function maskTail(value) {
    const text = String(value || "");
    if (!text) return "—";
    return text.length <= 4 ? "••••" : `••••${text.slice(-4)}`;
  }

  function channelSummary(channel) {
    const c = channel.config || {};
    switch (channel.type) {
      case "ntfy":
        return `${hostOf(c.serverUrl || "https://ntfy.sh")} · topic: ${c.topic || "—"}${c.token ? " · 带鉴权" : ""}`;
      case "bark":
        return `${hostOf(c.serverUrl || "https://api.day.app")} · 设备 ${maskTail(c.key)}`;
      case "telegram":
        return `Telegram Bot · chat ${c.chatId || "—"}`;
      case "wecom":
      case "feishu":
      case "dingtalk":
        return `${hostOf(c.webhook)}${channel.type === "dingtalk" && c.secret ? " · 已加签" : ""}`;
      case "webhook":
        return `${hostOf(c.url)} · 通用 JSON Webhook`;
      default:
        return channel.type;
    }
  }

  function pageHead(eyebrow, title, lede, actions = "") {
    return `<header class="page-head">
      <div>
        <p class="eyebrow">${esc(eyebrow)}</p>
        <h1>${title}</h1>
        <p class="lede">${lede}</p>
      </div>
      ${actions ? `<div class="page-actions">${actions}</div>` : ""}
    </header>`;
  }

  function navLink(key, label, iconName, compact = false) {
    const active = S.route === key;
    const count = key === "inbox" && S.data && S.data.unreadCount > 0
      ? `<span class="nav-count">${S.data.unreadCount > 99 ? "99+" : S.data.unreadCount}</span>`
      : "";
    return `<a class="nav-link ${active ? "active" : ""}" href="#/${key}" ${active ? 'aria-current="page"' : ""} title="${esc(label)}">
      ${icon(iconName, compact ? 20 : 18)}
      <span class="nav-label">${esc(label)}</span>
      ${count}
    </a>`;
  }

  function renderSidebar() {
    return `<aside class="sidebar">
      <a class="brand" href="#/inbox" aria-label="知更首页">${brandHTML()}</a>
      <nav class="side-nav" aria-label="主导航">
        ${navLink("inbox", ROUTES.inbox, "inbox")}
        ${navLink("sources", ROUTES.sources, "radar")}
        ${navLink("channels", ROUTES.channels, "send")}
        ${navLink("settings", ROUTES.settings, "settings")}
      </nav>
      <div class="sidebar-note">
        <span class="note-icon">${icon("lock", 15)}</span>
        <strong>数据留在你的设备</strong>
        <p>脚本在你自己的服务上运行。通知只通过你配置的渠道送达。</p>
      </div>
    </aside>`;
  }

  function renderMobileBar() {
    return `<header class="mobile-bar">
      <a class="brand" href="#/inbox" aria-label="知更首页">${brandHTML()}</a>
      <span class="local-pill"><span class="status-dot"></span>本地运行</span>
    </header>`;
  }

  function renderBottomNav() {
    return `<nav class="bottom-nav" aria-label="主导航">
      ${navLink("inbox", ROUTES.inbox, "inbox", true)}
      ${navLink("sources", ROUTES.sources, "radar", true)}
      ${navLink("channels", ROUTES.channels, "send", true)}
      ${navLink("settings", ROUTES.settings, "settings", true)}
    </nav>`;
  }

  function renderNotice(notification) {
    const unread = !notification.read;
    const priorityLabel = notification.priority === "urgent"
      ? '<span class="priority-label">紧急</span>'
      : notification.priority === "high"
        ? '<span class="priority-label">重要</span>'
        : "";
    let deliveryHTML = "";
    const deliveries = notification.deliveries || [];
    if (deliveries.length) {
      const failed = deliveries.filter((item) => !item.ok);
      if (failed.length) {
        const detail = failed.map((item) => `${item.name || item.type}: ${item.error || "失败"}`).join("\n");
        deliveryHTML = `<span class="delivery-note failed" title="${esc(detail)}">${icon("alert", 12)} ${failed.length} 个渠道推送失败</span>`;
      } else {
        deliveryHTML = `<span class="delivery-note ok">${icon("check", 12)} 已推送 ${deliveries.length} 个渠道</span>`;
      }
    }
    return `<article class="notice ${unread ? "unread" : ""} priority-${esc(notification.priority)}">
      <div class="notice-main">
        <div class="notice-meta">
          <span class="source-pill">${esc(notification.sourceName)}</span>
          <span class="time-text">${esc(timeAgo(notification.createdAt))}</span>
          ${priorityLabel}
          ${deliveryHTML}
        </div>
        <h3>${esc(notification.title)}</h3>
        ${notification.body ? `<p class="notice-body">${esc(notification.body)}</p>` : ""}
        <div class="notice-foot">
          ${notification.url ? `<a class="inline-link" href="${esc(notification.url)}" target="_blank" rel="noopener noreferrer" data-action="open-notification" data-id="${esc(notification.id)}">查看来源 ${icon("external", 14)}</a>` : ""}
          <button type="button" class="text-btn muted" data-action="toggle-read" data-id="${esc(notification.id)}" data-read="${notification.read ? "false" : "true"}">${unread ? "标为已读" : "标为未读"}</button>
        </div>
      </div>
    </article>`;
  }

  function renderEmptyInbox({ hasSources, total }) {
    if (S.filter === "unread" && total > 0) {
      return `<div class="empty-card">
        <div class="empty-art">${icon("check", 38)}</div>
        <h3>没有未读通知</h3>
        <p>新的消息到达时会出现在这里。可以切回全部，回看之前的通知。</p>
        <div class="empty-actions"><button type="button" class="btn btn-secondary" data-action="filter-notices" data-filter="all">查看全部</button></div>
      </div>`;
    }
    if (!hasSources) {
      return `<div class="empty-card">
        <div class="empty-art">${icon("inbox", 38)}</div>
        <h3>这里会很安静</h3>
        <p>还没有正在运行的监控。可以先从模板开始，或者直接告诉 AI 你想盯住什么。</p>
        <div class="empty-actions">
          <a class="btn btn-primary" href="#/sources">看看模板 ${icon("chevron-right", 15)}</a>
          <button type="button" class="btn btn-secondary" data-action="open-ai">${icon("sparkles", 16)} 让 AI 写一个</button>
        </div>
      </div>`;
    }
    return `<div class="empty-card">
      <div class="empty-art">${icon("radar", 38)}</div>
      <h3>监控在等第一条通知</h3>
      <p>首次检查之后，值得你知道的变化会出现在这里。也可以到监控页手动检查一次。</p>
      <div class="empty-actions"><a class="btn btn-secondary" href="#/sources">去检查监控</a></div>
    </div>`;
  }

  function renderInbox() {
    const data = S.data;
    const notifications = data.notifications;
    const activeSources = data.sources.filter((source) => source.enabled);
    const nextSource = activeSources
      .filter((source) => source.nextRunAt)
      .sort((left, right) => new Date(left.nextRunAt) - new Date(right.nextRunAt))[0];
    const visible = S.filter === "unread" ? notifications.filter((item) => !item.read) : notifications;
    const unread = data.unreadCount;
    const heroTitle = activeSources.length === 0
      ? "安静，但还没开始。"
      : nextSource
        ? "系统安静地替你盯着。"
        : "监控都在待命。";
    const heroText = activeSources.length === 0
      ? "添加第一个监控，之后这里只出现真正值得你分心的事。"
      : nextSource
        ? `${esc(nextSource.name)} 将在 ${esc(timeUntil(nextSource.nextRunAt))}进行下一次检查。`
        : "所有监控都已暂停。需要时到“监控”页重新开启。";
    const feed = visible.length
      ? visible.map(renderNotice).join("")
      : renderEmptyInbox({ hasSources: data.sources.length > 0, total: notifications.length });
    return `${pageHead(
      "收件箱 · INBOX",
      "只让重要的事，来找你。",
      "系统在后台按计划检查，只把值得你分心的事放进这里。",
      `<button type="button" class="btn btn-primary" data-action="open-ai">${icon("sparkles", 17)} 让 AI 写一个</button>
       <a class="btn btn-secondary" href="#/sources">${icon("radar", 17)} 管理监控</a>`
    )}
    <section class="hero">
      <div class="hero-copy">
        <p class="eyebrow">NOW / 此刻</p>
        <h2>${esc(heroTitle)}</h2>
        <p class="hero-text">${heroText}</p>
        <div class="hero-stats">
          <div class="hero-stat"><span class="num">${activeSources.length}</span><span class="label">运行中的监控</span></div>
          <div class="hero-stat"><span class="num">${unread}</span><span class="label">未读通知</span></div>
          <div class="hero-stat"><span class="num small-text">${nextSource ? esc(timeUntil(nextSource.nextRunAt)) : "—"}</span><span class="label">下次检查</span></div>
        </div>
      </div>
      ${radarHTML()}
    </section>
    <div class="feed-toolbar">
      <div class="segmented" role="tablist" aria-label="通知筛选">
        <button type="button" class="${S.filter === "all" ? "active" : ""}" data-action="filter-notices" data-filter="all">全部 ${notifications.length}</button>
        <button type="button" class="${S.filter === "unread" ? "active" : ""}" data-action="filter-notices" data-filter="unread">未读 ${unread}</button>
      </div>
      ${unread
        ? `<button type="button" class="text-btn" data-action="mark-all-read">${icon("check", 14)} 全部标为已读</button>`
        : `<span class="toolbar-hint">${notifications.length ? "都看过了。" : ""}</span>`}
    </div>
    <div class="notice-list">${feed}</div>`;
  }

  function renderTemplateCard(template) {
    const visual = templateVisual(template.id);
    return `<article class="template-card">
      <div class="template-top">
        <div class="icon-tile ${visual.tone}">${icon(visual.icon, 21)}</div>
        <span class="pill">${esc(template.scheduleLabel)}</span>
      </div>
      <div>
        <h3>${esc(template.name)}</h3>
        <p>${esc(template.description)}</p>
      </div>
      <div class="template-actions">
        <button type="button" class="btn ${template.installed ? "btn-secondary" : "btn-primary"} btn-small" data-action="install-template" data-id="${esc(template.id)}" ${template.installed ? "disabled" : ""}>
          ${template.installed ? `${icon("check", 14)} 已添加` : `${icon("plus", 14)} 添加并运行`}
        </button>
        <a class="icon-btn small" href="/api/templates/${encodeURIComponent(template.id)}/download" title="下载 ZIP 脚本包" aria-label="下载 ${esc(template.name)} 的 ZIP 脚本包">${icon("download", 16)}</a>
      </div>
    </article>`;
  }

  function renderSourceCard(source) {
    const visual = sourceVisual(source);
    const status = sourceStatus(source);
    const running = isRunningSource(source.id);
    const channelText = !S.data.channels.length
      ? "仅站内"
      : source.channelIds.length
        ? `${source.channelIds.length} 个渠道`
        : "全部渠道";
    const nextText = !source.enabled ? "已暂停" : running ? "检查中" : source.nextRunAt ? timeUntil(source.nextRunAt) : "—";
    return `<article class="source-card ${source.enabled ? "" : "paused"}">
      <div class="icon-tile ${visual.tone}">${icon(visual.icon, 21)}</div>
      <div class="source-main">
        <div class="source-topline">
          <button type="button" class="source-title" data-action="open-source" data-id="${esc(source.id)}">${esc(source.name)}</button>
          <span class="status-badge ${status.cls}"><span class="status-dot"></span>${status.label}</span>
        </div>
        <p class="source-desc">${esc(source.description || "由脚本包提供的监控。")}</p>
        <div class="source-meta">
          <span class="pill">${icon("clock", 12)} ${esc(source.scheduleLabel)}</span>
          <span class="pill">下次 ${esc(nextText)}</span>
          <span class="pill">${icon("send", 12)} ${esc(channelText)}</span>
          <span class="pill mono">${esc(source.runtime === "node" ? "node" : "python")}</span>
        </div>
        ${sourceLastLine(source)}
      </div>
      <div class="source-side">
        <button type="button" class="switch" role="switch" aria-checked="${source.enabled ? "true" : "false"}" aria-label="${source.enabled ? "暂停" : "启用"} ${esc(source.name)}" data-action="toggle-source" data-id="${esc(source.id)}"></button>
        <button type="button" class="btn btn-secondary btn-small" data-action="run-source" data-id="${esc(source.id)}" ${running ? "disabled" : ""}>
          ${running ? `<span class="spinner"></span> 检查中` : `${icon("play", 14)} 立即检查`}
        </button>
        <button type="button" class="btn btn-ghost btn-small" data-action="open-source" data-id="${esc(source.id)}">设置 ${icon("chevron-right", 14)}</button>
      </div>
    </article>`;
  }

  function renderSources() {
    const sources = S.data.sources;
    const templates = S.data.templates || [];
    return `${pageHead(
      "监控 · MONITORS",
      "正在替你盯着的事。",
      "每个监控都是一个可导入的脚本包。可以由 AI 写，也可以导入别人写好的 ZIP；检查结果只在这里出现时才值得打扰你。",
      `<button type="button" class="btn btn-secondary" data-action="open-import">${icon("upload", 16)} 导入 ZIP</button>
       <button type="button" class="btn btn-primary" data-action="open-ai">${icon("sparkles", 16)} 让 AI 写一个</button>`
    )}
    <section class="section">
      <div class="section-head"><h2>我的监控</h2><span class="section-note">${sources.length} 个</span></div>
      ${sources.length
        ? `<div class="source-list">${sources.map(renderSourceCard).join("")}</div>`
        : `<div class="empty-card">
            <div class="empty-art">${icon("radar", 38)}</div>
            <h3>还没有自己的监控</h3>
            <p>从下面的模板添加一个，或者让 AI 根据你的需求生成脚本包。添加后会立即做第一次检查。</p>
            <div class="empty-actions">
              <button type="button" class="btn btn-primary" data-action="open-ai">${icon("sparkles", 16)} 让 AI 写一个</button>
              <button type="button" class="btn btn-secondary" data-action="open-import">${icon("upload", 16)} 导入 ZIP</button>
            </div>
          </div>`}
    </section>
    ${templates.length
      ? `<section class="section">
          <div class="section-head"><h2>模板库</h2><span class="section-note">开箱即用，也可以下载 ZIP 后修改</span></div>
          <div class="template-grid">${templates.map(renderTemplateCard).join("")}</div>
        </section>`
      : ""}`;
  }

  function renderChannelCard(channel) {
    const visual = channelVisual(channel.type);
    return `<article class="channel-card ${channel.enabled ? "" : "disabled"}">
      <div class="channel-head">
        <div class="channel-ident">
          <div class="icon-tile small ${visual.tone}">${icon(visual.icon, 17)}</div>
          <div>
            <h3>${esc(channel.name)}</h3>
            <p>${esc(channel.label)}</p>
          </div>
        </div>
        <button type="button" class="switch" role="switch" aria-checked="${channel.enabled ? "true" : "false"}" aria-label="${channel.enabled ? "停用" : "启用"} ${esc(channel.name)}" data-action="toggle-channel" data-id="${esc(channel.id)}"></button>
      </div>
      <p class="channel-summary">${esc(channelSummary(channel))}</p>
      <div class="channel-actions">
        <button type="button" class="btn btn-secondary btn-small" data-action="test-channel" data-id="${esc(channel.id)}">${icon("zap", 14)} 发送测试</button>
        <button type="button" class="btn btn-ghost btn-small" data-action="edit-channel" data-id="${esc(channel.id)}">编辑</button>
        <button type="button" class="text-btn danger push-right" data-action="delete-channel" data-id="${esc(channel.id)}">${icon("trash", 14)} 删除</button>
      </div>
    </article>`;
  }

  function renderChannels() {
    const channels = S.data.channels;
    return `${pageHead(
      "推送 · DELIVERY",
      "让通知抵达你的手机。",
      "站内收件箱始终可用。如果想在手机上收到真正的推送，添加一个外部渠道；一个通知可以同时送往多个渠道。",
      `<button type="button" class="btn btn-primary" data-action="open-channel">${icon("plus", 16)} 添加推送渠道</button>`
    )}
    <div class="info-banner">
      ${icon("info", 18)}
      <div>推荐从 <strong>ntfy</strong> 开始：在手机安装 ntfy App，创建一个难猜的 topic，然后在知更里填入相同 topic。也可以使用 Bark、Telegram、企业微信、飞书、钉钉或通用 Webhook。</div>
    </div>
    <section class="section">
      <div class="section-head"><h2>已配置的渠道</h2><span class="section-note">${channels.length} 个</span></div>
      ${channels.length
        ? `<div class="channel-grid">${channels.map(renderChannelCard).join("")}</div>`
        : `<div class="empty-card">
            <div class="empty-art">${icon("send", 38)}</div>
            <h3>还没有外部推送渠道</h3>
            <p>通知目前只会出现在站内收件箱。添加一个渠道后，新通知会自动送往全部已启用渠道，除非你在单个监控里单独选择。</p>
            <div class="empty-actions"><button type="button" class="btn btn-primary" data-action="open-channel">${icon("plus", 16)} 添加第一个渠道</button></div>
          </div>`}
    </section>`;
  }

  function browserAlertState() {
    const supported = typeof window !== "undefined" && "Notification" in window && window.isSecureContext;
    const permission = supported ? Notification.permission : "unsupported";
    let preference = false;
    try {
      preference = window.localStorage.getItem(BROWSER_ALERT_KEY) === "1";
    } catch (error) {
      preference = false;
    }
    return { supported, permission, preference, enabled: supported && permission === "granted" && preference };
  }

  function renderBrowserPanel() {
    const state = browserAlertState();
    let body = "";
    if (!state.supported) {
      body = `<div class="info-banner warm">${icon("info", 18)}<div>当前页面不是 HTTPS 或 localhost，浏览器不允许网页发送系统通知。通过局域网 HTTP 访问时，请使用“推送渠道”把通知发到手机。</div></div>`;
    } else if (state.permission === "denied") {
      body = `<div class="info-banner danger">${icon("alert", 18)}<div>浏览器已经拒绝了通知权限。请在浏览器地址栏的站点设置里重新允许通知。</div></div>`;
    } else if (state.enabled) {
      body = `<div class="browser-status">
        <span class="stat-chip ok">${icon("check", 13)} 已开启</span>
        <button type="button" class="btn btn-secondary btn-small" data-action="test-browser-alert">${icon("bell", 14)} 发送测试提醒</button>
        <button type="button" class="btn btn-ghost btn-small" data-action="disable-browser-alert">关闭</button>
      </div>`;
    } else {
      body = `<div class="browser-status">
        <span class="stat-chip">${state.permission === "granted" ? "已授权，尚未开启" : "未开启"}</span>
        <button type="button" class="btn btn-secondary btn-small" data-action="enable-browser-alert">${icon("bell", 14)} 开启浏览器提醒</button>
      </div>`;
    }
    return `<section class="panel" id="browser-alerts-panel">
      <div class="panel-head">
        <div>
          <h2>浏览器提醒</h2>
          <p>在电脑上保持知更页面打开时，用系统通知提醒你新的消息。</p>
        </div>
        <div class="panel-icon">${icon("bell", 19)}</div>
      </div>
      ${body}
      <p class="field-help" style="margin-top: 12px">浏览器提醒依赖页面轮询，关闭页面后不会后台检查；真正的后台推送请使用外部渠道。PWA 安装和系统通知需要 HTTPS 或 localhost。</p>
    </section>`;
  }

  function renderSettings() {
    const data = S.data;
    const ai = data.ai;
    const timezoneChoices = [...(data.meta.timezones || [])];
    if (!timezoneChoices.some((item) => item.value === data.timezone)) {
      timezoneChoices.push({ value: data.timezone, label: data.timezone });
    }
    const aiStatus = ai.configured
      ? `<span class="stat-chip ok">${icon("check", 13)} 已配置</span>`
      : `<span class="stat-chip warn">未配置 API Key</span>`;
    const keyPlaceholder = ai.usingEnvKey
      ? "由环境变量 ZHIGENG_AI_API_KEY 提供"
      : ai.apiKeySet
        ? "已保存，留空则保持不变"
        : "sk-...";
    return `${pageHead(
      "设置 · SETTINGS",
      "调校你的通知系统。",
      "AI 只负责写检查脚本；访问令牌、数据和推送凭据都保存在你自己的服务里。",
      ""
    )}
    <div class="settings-stack">
      <form class="panel" id="ai-settings-card" data-form="ai-settings" autocomplete="off">
        <div class="panel-head">
          <div>
            <h2>AI 脚本引擎</h2>
            <p>接入任意 OpenAI 兼容的 Chat Completions API。API Key 只保存在服务端，不会发回浏览器。</p>
          </div>
          <div class="panel-icon">${icon("sparkles", 19)}</div>
        </div>
        <div class="form-grid">
          <div class="field span-2">
            <label for="ai-base">API Base URL</label>
            <input id="ai-base" class="input" type="text" value="${esc(ai.baseUrl)}" placeholder="https://api.deepseek.com/v1" spellcheck="false" autocomplete="off" />
            <p class="field-help">填写到版本前缀即可，例如 <code>https://api.openai.com/v1</code> 或 <code>https://api.deepseek.com/v1</code>。</p>
          </div>
          <div class="field">
            <label for="ai-model">模型</label>
            <input id="ai-model" class="input" type="text" value="${esc(ai.model)}" placeholder="deepseek-chat" spellcheck="false" autocomplete="off" />
          </div>
          <div class="field">
            <label for="ai-key">API Key <span class="optional">${ai.apiKeySet ? "（已保存）" : ""}</span></label>
            <input id="ai-key" class="input" type="password" value="" placeholder="${esc(keyPlaceholder)}" autocomplete="new-password" />
          </div>
        </div>
        <div class="provider-hint">
          <span>DeepSeek：<code>https://api.deepseek.com/v1</code> / <code>deepseek-chat</code></span>
          <span>OpenAI：<code>https://api.openai.com/v1</code> / <code>gpt-4o-mini</code></span>
        </div>
        <div class="form-actions">
          <button class="btn btn-primary" type="submit">${icon("check", 16)} 保存 AI 设置</button>
          <button class="btn btn-secondary" type="button" data-action="test-ai">${icon("zap", 15)} 测试连接</button>
          <span class="push-right">${aiStatus}</span>
        </div>
        ${ai.usingEnvKey ? `<p class="field-help" style="margin-top: 10px">当前 API Key 来自环境变量 <code>ZHIGENG_AI_API_KEY</code>，界面里无法修改。关闭服务后更新环境变量即可。</p>` : ""}
        ${ai.apiKeySet && !ai.usingEnvKey ? `<div class="form-actions"><button type="button" class="text-btn danger" data-action="clear-ai-key">${icon("trash", 14)} 清除已保存的 Key</button></div>` : ""}
        <div class="details">
          <details>
            <summary>AI 生成脚本时会发生什么？</summary>
            <div class="text-block" style="margin-top: 10px">
              <p>在“监控”页点击“让 AI 写一个”，描述你想盯住的事和检查频率。知更会把脚本协议一起发给模型，生成一个包含 <code>notify.json</code> 与入口脚本的预览。你检查并修改代码后点击“安装并启用”，脚本才会真正运行。</p>
              <p>AI 生成的包和从网上下载的包一样，都是可执行代码。只安装你信任的脚本。没有 API Key 时，仍然可以使用模板库和 ZIP 导入。</p>
            </div>
          </details>
        </div>
      </form>

      <form class="panel" data-form="general-settings">
        <div class="panel-head">
          <div>
            <h2>时间与时区</h2>
            <p>监控的 cron 表达式按这个时区解释，例如“工作日 15:10”指的是此地的下午 15:10。</p>
          </div>
          <div class="panel-icon">${icon("clock", 19)}</div>
        </div>
        <div class="form-grid">
          <div class="field">
            <label for="timezone-select">服务器时区</label>
            <select id="timezone-select" class="select" name="timezone">
              ${timezoneChoices.map((item) => `<option value="${esc(item.value)}" ${item.value === data.timezone ? "selected" : ""}>${esc(item.label)}</option>`).join("")}
            </select>
            <p class="field-help">当前：${esc(data.timezone)}。修改后会重新计算所有监控的下次运行时间。</p>
          </div>
        </div>
        <div class="form-actions"><button class="btn btn-primary btn-small" type="submit">${icon("check", 15)} 保存时区</button></div>
      </form>

      ${renderBrowserPanel()}

      <section class="panel">
        <div class="panel-head">
          <div>
            <h2>安全与数据</h2>
            <p>知更默认只监听本机。要从手机浏览器访问，需要显式监听局域网地址，并继续使用登录令牌。</p>
          </div>
          <div class="panel-icon">${icon("lock", 19)}</div>
        </div>
        <div class="text-block">
          <p><strong>脚本不是沙箱。</strong>监控脚本以运行知更服务的用户权限执行，可以访问网络和本机文件。请只运行你信任或亲自检查过的脚本；更稳妥的部署方式是为它使用专用账户、容器或独立设备。</p>
          <p><strong>数据位置。</strong>数据保存在服务端的数据目录：SQLite 数据库、导入的脚本包和 <code>access-token.txt</code>。通知渠道的令牌也保存在本地数据库中，备份时请妥善保管。</p>
          <p><strong>可编程接口。</strong>所有 API 都接受 <code>Authorization: Bearer &lt;访问令牌&gt;</code>。手机访问示例：<code>python -m zhigeng --host 0.0.0.0</code>。</p>
        </div>
        <div class="form-actions">
          <button type="button" class="btn btn-secondary btn-small" data-action="show-protocol">${icon("info", 15)} 查看脚本包协议</button>
          ${S.session && S.session.authRequired ? `<button type="button" class="btn btn-ghost btn-small push-right" data-action="logout">退出登录</button>` : ""}
        </div>
        <p class="field-help" style="margin-top: 16px">知更 ${esc(data.version)} · 本地优先的通知聚合器</p>
      </section>
    </div>`;
  }

  // ---------------------------------------------------------------- navigation
  function routeFromHash() {
    const match = window.location.hash.match(/^#\/([a-z]+)/);
    return match && ROUTES[match[1]] ? match[1] : "inbox";
  }

  function navigate(route) {
    if (!ROUTES[route]) route = "inbox";
    if (S.modal) closeModal();
    S.route = route;
    const hash = `#/${route}`;
    if (window.location.hash !== hash) {
      window.location.hash = hash;
    }
    renderPage({ preserveScroll: false });
  }

  function handleRouteChange() {
    const next = routeFromHash();
    if (next === S.route) return;
    if (S.modal) closeModal();
    S.route = next;
    if (S.data) renderPage({ preserveScroll: false });
  }

  function renderPage({ preserveScroll = true } = {}) {
    if (!S.data) return;
    const root = $("#app");
    if (!root) return;
    const scrollTop = window.scrollY;
    root.innerHTML = `<div class="app-shell">
      ${renderSidebar()}
      <div class="main-shell">
        ${renderMobileBar()}
        <main class="page" id="page">${renderRoute()}</main>
      </div>
      ${renderBottomNav()}
    </div>`;
    document.title = `${ROUTES[S.route] || "收件箱"} · 知更`;
    window.requestAnimationFrame(() => {
      window.scrollTo(0, preserveScroll ? scrollTop : 0);
    });
  }

  function renderRoute() {
    switch (S.route) {
      case "sources":
        return renderSources();
      case "channels":
        return renderChannels();
      case "settings":
        return renderSettings();
      case "inbox":
      default:
        return renderInbox();
    }
  }

  function renderFatal(message) {
    const root = $("#app");
    if (!root) return;
    document.title = "无法连接 · 知更";
    root.innerHTML = `<div class="boot-screen">
      <div class="boot-mark">知</div>
      <p>${esc(message || "无法连接到知更服务。")}</p>
      <button type="button" class="btn btn-primary" data-action="reload-page">重试</button>
    </div>`;
  }

  // ------------------------------------------------------------------- login
  function renderLogin() {
    const root = $("#app");
    if (!root) return;
    document.title = "登录 · 知更";
    root.innerHTML = `<div class="login-page">
      <section class="login-art">
        <div class="brand">${brandHTML()}</div>
        <div class="login-quote">
          <p class="eyebrow">ZHIGENG / 只让重要的事来找你</p>
          <h1>少一点打扰，<br />多一点确定。</h1>
          <p>把你在意的事交给知更。它按计划检查，只在真的需要你知道时才出现。</p>
        </div>
        <div class="login-foot">${icon("lock", 14)} 在本地运行 · 由你自己的脚本和渠道驱动</div>
        ${radarHTML("login-radar")}
      </section>
      <section class="login-panel">
        <div class="login-form-wrap">
          <p class="eyebrow">登录 / SIGN IN</p>
          <h2>欢迎回来。</h2>
          <p>输入终端里显示的访问令牌，进入你的通知中心。</p>
          <form class="login-form" data-form="login" autocomplete="off">
            <div class="field">
              <label for="login-token">访问令牌</label>
              <input id="login-token" class="input" name="token" type="password" autocomplete="current-password" spellcheck="false" required />
            </div>
            <div id="login-error" class="info-banner danger ${S.loginMessage ? "" : "hidden"}">${icon("alert", 16)}<div>${esc(S.loginMessage || "")}</div></div>
            <button class="btn btn-primary btn-block" type="submit">进入知更 ${icon("chevron-right", 16)}</button>
          </form>
          <div class="login-hint">${icon("info", 16)}<div>令牌在启动服务时的终端里显示，也保存在数据目录的 <code>access-token.txt</code> 中。手机访问请用 <code>--host 0.0.0.0</code> 启动服务。</div></div>
        </div>
      </section>
    </div>`;
    window.requestAnimationFrame(() => {
      const input = $("#login-token");
      if (input) input.focus();
    });
  }

  async function submitLogin(form) {
    const input = form.querySelector("#login-token");
    const button = form.querySelector('button[type="submit"]');
    const errorBox = $("#login-error");
    const token = (input?.value || "").trim();
    if (!token) {
      if (errorBox) {
        errorBox.innerHTML = `${icon("alert", 16)}<div>请输入访问令牌。</div>`;
        errorBox.classList.remove("hidden");
      }
      return;
    }
    if (button) button.disabled = true;
    try {
      await api("/api/login", { method: "POST", body: { token } });
    } catch (error) {
      if (errorBox) {
        errorBox.innerHTML = `${icon("alert", 16)}<div>${esc(error.message || "登录失败")}</div>`;
        errorBox.classList.remove("hidden");
      }
      if (button) button.disabled = false;
      return;
    }
    try {
      S.session = await api("/api/session");
      S.loginMessage = "";
      await refreshState({ initial: true, processAlerts: false, render: false });
      S.route = routeFromHash();
      startPolling();
      renderPage({ preserveScroll: false });
    } catch (error) {
      renderFatal(error.message || "登录后加载数据失败。");
    }
  }

  function handleUnauthorized() {
    if (S.session && S.session.authRequired === false) return;
    S.session = { ...(S.session || {}), authRequired: true, authenticated: false };
    S.data = null;
    S.loginMessage = "登录已过期，请重新输入访问令牌。";
    stopPolling();
    if (S.modal) closeModal();
    if (!S.session || S.session.authenticated === false) renderLogin();
  }

  async function logout() {
    await api("/api/logout", { method: "POST" });
    S.session = { ...(S.session || {}), authenticated: false };
    S.data = null;
    stopPolling();
    if (S.modal) closeModal();
    S.loginMessage = "";
    renderLogin();
  }

  // ---------------------------------------------------------- modal machinery
  function setModal(modal) {
    S.modal = { ...modal, token: ++S.modalSeq };
    renderModal();
  }

  function closeModal() {
    if (!S.modal) return;
    S.modal = null;
    renderModal();
  }

  function modalLocked(modal) {
    return Boolean(modal && modal.busy);
  }

  function renderModal({ preserveScroll = false } = {}) {
    const root = $("#modal-root");
    if (!root) return;
    if (!S.modal) {
      root.innerHTML = "";
      document.body.classList.remove("modal-open");
      return;
    }
    const oldBody = root.querySelector(".modal-body");
    const oldScroll = oldBody ? oldBody.scrollTop : 0;
    const wasOpen = document.body.classList.contains("modal-open");
    const content = modalContent(S.modal);
    const locked = modalLocked(S.modal) || content.locked;
    root.innerHTML = `<div class="modal-backdrop">
      <section class="modal ${content.wide ? "wide" : ""}" role="dialog" aria-modal="true" aria-labelledby="modal-title" tabindex="-1">
        <header class="modal-head">
          <div>
            <h2 id="modal-title">${content.title}</h2>
            ${content.subtitle ? `<p>${content.subtitle}</p>` : ""}
          </div>
          <button type="button" class="icon-btn" data-action="close-modal" aria-label="关闭" ${locked ? "disabled" : ""}>${icon("x", 20)}</button>
        </header>
        <div class="modal-body">${content.body}</div>
        ${content.footer ? `<footer class="modal-foot">${content.footer}</footer>` : ""}
      </section>
    </div>`;
    document.body.classList.add("modal-open");
    if (preserveScroll) {
      const newBody = root.querySelector(".modal-body");
      if (newBody) newBody.scrollTop = oldScroll;
    }
    if (!wasOpen) {
      window.requestAnimationFrame(() => {
        const modal = root.querySelector(".modal");
        if (modal) modal.focus({ preventScroll: true });
      });
    }
    bindImportDropzone();
  }

  function modalContent(modal) {
    switch (modal.kind) {
      case "ai":
        return aiModalContent(modal);
      case "import":
        return importModalContent(modal);
      case "source":
        return sourceModalContent(modal);
      case "channel":
        return channelModalContent(modal);
      case "confirm":
        return confirmModalContent(modal);
      case "protocol":
        return protocolModalContent();
      default:
        return { title: "知更", body: "", footer: "" };
    }
  }

  function banner(message, type = "danger") {
    const iconName = type === "danger" ? "alert" : type === "warm" ? "alert" : "info";
    return `<div class="info-banner ${type}">${icon(iconName, 18)}<div>${esc(message)}</div></div>`;
  }

  // --------------------------------------------------------------- AI modal
  const AI_EXAMPLES = [
    {
      label: "GitHub 新版本",
      prompt: "监控 GitHub 仓库 openai/openai-python 的 Releases：出现新的正式版本时通知我，附上版本号和链接。",
      schedule: "0 */6 * * *",
    },
    {
      label: "A 股收盘价",
      prompt: "每个工作日收盘后，告诉我贵州茅台（600519）的收盘价、涨跌幅和成交额。",
      schedule: "10 15 * * 1-5",
    },
    {
      label: "OpenAI 状态",
      prompt: "关注 OpenAI 状态页 https://status.openai.com/ ，出现服务故障或恢复时通知我，附上异常组件。",
      schedule: "*/15 * * * *",
    },
    {
      label: "Hacker News 新文章",
      prompt: "监控 Hacker News 首页，出现关于 AI 的新文章时通知我，附上标题和链接。",
      schedule: "0 */2 * * *",
    },
    {
      label: "GitHub 新 Issue",
      prompt: "监控 GitHub 仓库 openai/openai-python 的新 Issue，标题里包含 bug 时通知我，附上链接。",
      schedule: "*/30 * * * *",
    },
  ];

  function openAiModal() {
    setModal({
      kind: "ai",
      phase: "prompt",
      prompt: "",
      schedule: "*/15 * * * *",
      error: "",
      draft: null,
      activeFile: null,
      busy: false,
    });
  }

  function aiPromptContent(modal) {
    const presets = S.data.meta.cronPresets || [];
    const isPreset = presets.some((item) => item.cron === modal.schedule);
    const notConfigured = !S.data.ai.configured;
    const options = presets
      .map((item) => `<option value="${esc(item.cron)}" ${item.cron === modal.schedule ? "selected" : ""}>${esc(item.label)}</option>`)
      .join("");
    const body = `<form id="ai-generate-form" data-form="ai-generate" autocomplete="off">
      <div class="field">
        <label for="ai-prompt">你想让知更替你盯住什么？</label>
        <textarea id="ai-prompt" class="textarea" rows="5" placeholder="例如：每个工作日收盘后，告诉我贵州茅台（600519）的收盘价和涨跌幅。">${esc(modal.prompt)}</textarea>
        <p class="field-help">越具体越好：什么来源、什么条件才通知、希望多久检查一次。AI 会生成可导入的脚本包。</p>
      </div>
      <div class="prompt-examples">
        ${AI_EXAMPLES.map((example, index) => `<button type="button" class="example-chip" data-action="ai-example" data-example="${index}">${esc(example.label)}</button>`).join("")}
      </div>
      <div class="form-grid" style="margin-top: 16px">
        <div class="field">
          <label for="ai-schedule">检查频率</label>
          <select id="ai-schedule" class="select">
            ${options}
            <option value="__custom" ${isPreset ? "" : "selected"}>自定义 cron…</option>
          </select>
          <div class="cron-custom ${isPreset ? "" : "visible"}" id="ai-cron-custom-wrap">
            <input id="ai-cron-custom" class="input mono" type="text" value="${isPreset ? "" : esc(modal.schedule)}" placeholder="分 时 日 月 周，例如 */30 * * * *" spellcheck="false" autocomplete="off" />
          </div>
          <p class="field-help">按服务器时区（${esc(S.data.timezone)}）解释。生成时 AI 必须使用这个频率，之后仍可以在监控设置里修改。</p>
        </div>
      </div>
      ${notConfigured ? `<div style="margin-top: 16px">${banner("还没有配置 AI API。你可以先到设置里填写 Base URL、模型和 API Key；也可以关闭这里，使用模板库或 ZIP 导入。", "warm")}<div class="form-actions"><button type="button" class="btn btn-secondary btn-small" data-action="ai-goto-settings">${icon("settings", 15)} 去配置 AI</button></div></div>` : ""}
      ${modal.error ? `<div style="margin-top: 16px">${banner(modal.error, "danger")}</div>` : ""}
    </form>`;
    return {
      title: "让 AI 写一个监控",
      subtitle: "描述你想关注的事。生成后先检查代码，安装并启用前不会执行。",
      body,
      footer: `<span class="field-help" style="margin-right: auto">${esc(S.data.ai.model || "")}</span>
        <button type="button" class="btn btn-ghost" data-action="close-modal">取消</button>
        <button type="submit" form="ai-generate-form" class="btn btn-primary" ${notConfigured ? "disabled" : ""}>${icon("sparkles", 16)} 生成脚本</button>`,
      wide: true,
    };
  }

  function aiPreviewContent(modal) {
    const draft = modal.draft;
    const files = draft.files || {};
    const names = Object.keys(files);
    const active = names.includes(modal.activeFile) ? modal.activeFile : names[0];
    const manifest = draft.manifest || {};
    const scheduleLabel = draft.scheduleLabel || manifest.schedule || "";
    const body = `<div class="ai-preview-summary">${esc(draft.summary || manifest.description || "")}</div>
      <div class="modal-title-row">
        <span class="pill">${esc(manifest.name || "")}</span>
        <span class="pill mono">${esc(manifest.id || "")}</span>
        <span class="pill">${esc(manifest.runtime || "")}</span>
        <span class="pill">${icon("clock", 12)} ${esc(scheduleLabel)}</span>
      </div>
      ${modal.error ? `<div style="margin-top: 14px">${banner(modal.error, "danger")}</div>` : ""}
      <div style="margin-top: 14px">${banner("安装后，这段脚本会在本机以服务用户的权限运行，可以访问网络和你可读写的文件。请先检查代码，只安装你信任的内容。", "warm")}</div>
      <div class="field" style="margin-top: 14px">
        <div class="file-tabs">
          ${names.map((name) => `<button type="button" class="file-tab ${name === active ? "active" : ""}" data-action="ai-file-tab" data-file="${esc(name)}" ${modal.busy ? "disabled" : ""}>${esc(name)}</button>`).join("")}
        </div>
        <textarea id="ai-file-editor" class="textarea mono code-editor" spellcheck="false" wrap="off" ${modal.busy ? "readonly" : ""}>${esc(files[active] || "")}</textarea>
        <p class="field-help">文件：${esc(active)}。可以直接在这里修改后再安装。</p>
      </div>`;
    return {
      title: "检查这包脚本",
      subtitle: "这是 AI 写好的完整包。确认逻辑和访问的站点没问题后，再安装并启用。",
      body,
      footer: `<button type="button" class="btn btn-ghost" data-action="ai-back" ${modal.busy ? "disabled" : ""}>${icon("rotate", 15)} 重新生成</button>
        <span class="push-right"></span>
        <button type="button" class="btn btn-ghost" data-action="close-modal" ${modal.busy ? "disabled" : ""}>取消</button>
        <button type="button" class="btn btn-primary" data-action="ai-install" ${modal.busy ? "disabled" : ""}>${modal.busy ? "安装中…" : `${icon("check", 16)} 安装并启用`}</button>`,
      wide: true,
      locked: modal.busy,
    };
  }

  function aiModalContent(modal) {
    if (modal.phase === "generating") {
      return {
        title: "AI 正在写脚本",
        subtitle: "模型正在根据需求生成清单和入口脚本。",
        body: `<div class="generating-box">
          <span class="spinner"></span>
          <h3>正在把你的需求变成检查脚本</h3>
          <p>通常需要 10–40 秒。结果会先停在预览里，不会自动运行。你可以关闭这个窗口，生成不会影响现有监控。</p>
        </div>`,
        footer: "",
        wide: true,
      };
    }
    if (modal.phase === "preview" && modal.draft) return aiPreviewContent(modal);
    return aiPromptContent(modal);
  }

  function applyAiExample(index) {
    const example = AI_EXAMPLES[Number(index)];
    if (!example || !S.modal) return;
    const promptInput = $("#ai-prompt");
    const scheduleSelect = $("#ai-schedule");
    const customWrap = $("#ai-cron-custom-wrap");
    const customInput = $("#ai-cron-custom");
    if (promptInput) promptInput.value = example.prompt;
    if (scheduleSelect) {
      const hasOption = Array.from(scheduleSelect.options).some((option) => option.value === example.schedule);
      scheduleSelect.value = hasOption ? example.schedule : "__custom";
      if (!hasOption && customInput) customInput.value = example.schedule;
      if (customWrap) customWrap.classList.toggle("visible", scheduleSelect.value === "__custom");
    }
    S.modal.prompt = example.prompt;
    S.modal.schedule = example.schedule;
    if (promptInput) promptInput.focus();
  }

  function modalStillOpen(token) {
    return Boolean(S.modal && S.modal.token === token);
  }

  async function submitAiGenerate(form) {
    const modal = S.modal;
    if (!modal || modal.kind !== "ai") return;
    const prompt = (form.querySelector("#ai-prompt")?.value || "").trim();
    const select = form.querySelector("#ai-schedule")?.value || "";
    const customInput = form.querySelector("#ai-cron-custom");
    const custom = (customInput?.value || "").trim();
    const schedule = select === "__custom" ? custom : select;
    if (!prompt) {
      toast("请先描述你想监控什么。", "warn");
      return;
    }
    if (!schedule) {
      toast("请填写检查频率的 cron 表达式。", "warn");
      return;
    }
    modal.prompt = prompt;
    modal.schedule = schedule;
    modal.error = "";
    modal.phase = "generating";
    renderModal();
    const token = modal.token;
    try {
      const result = await api("/api/ai/generate", {
        method: "POST",
        body: { prompt, schedule },
      });
      if (!modalStillOpen(token)) return;
      const current = S.modal;
      current.phase = "preview";
      current.draft = result;
      const files = result.files || {};
      const entry = result.manifest?.entry;
      current.activeFile = entry && Object.prototype.hasOwnProperty.call(files, entry)
        ? entry
        : Object.keys(files)[0] || null;
      current.error = "";
      renderModal();
    } catch (error) {
      if (!modalStillOpen(token)) return;
      const current = S.modal;
      current.phase = "prompt";
      current.error = error.message || "AI 生成失败。";
      renderModal();
    }
  }

  function saveCurrentAiEditor() {
    const modal = S.modal;
    if (!modal || modal.kind !== "ai" || modal.phase !== "preview" || !modal.draft) return;
    const editor = $("#ai-file-editor");
    if (editor && modal.activeFile) {
      modal.draft.files[modal.activeFile] = editor.value;
    }
  }

  function switchAiFile(name) {
    const modal = S.modal;
    if (!modal || modal.kind !== "ai" || modal.phase !== "preview" || !modal.draft || modal.busy) return;
    if (!Object.prototype.hasOwnProperty.call(modal.draft.files, name)) return;
    saveCurrentAiEditor();
    modal.activeFile = name;
    modal.error = "";
    renderModal({ preserveScroll: true });
  }

  function backToAiPrompt() {
    const modal = S.modal;
    if (!modal || modal.kind !== "ai" || modal.busy) return;
    modal.phase = "prompt";
    modal.draft = null;
    modal.activeFile = null;
    modal.error = "";
    renderModal();
  }

  async function installAiDraft() {
    const modal = S.modal;
    if (!modal || modal.kind !== "ai" || modal.phase !== "preview" || !modal.draft || modal.busy) return;
    saveCurrentAiEditor();
    const files = modal.draft.files;
    try {
      const parsed = JSON.parse(files["notify.json"] || "");
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error("not an object");
    } catch (error) {
      modal.error = "notify.json 不是合法的 JSON 对象，请修正后再安装。";
      renderModal({ preserveScroll: true });
      return;
    }
    modal.busy = true;
    modal.error = "";
    renderModal({ preserveScroll: true });
    const token = modal.token;
    try {
      const result = await api("/api/sources", { method: "POST", body: { files } });
      if (!modalStillOpen(token)) return;
      const sourceId = result.source.id;
      closeModal();
      await refreshState({ processAlerts: false, render: false });
      navigate("sources");
      toast("脚本已安装，正在做第一次检查…", "success");
      runSource(sourceId);
    } catch (error) {
      if (!modalStillOpen(token)) return;
      const current = S.modal;
      current.busy = false;
      current.error = error.message || "安装失败。";
      renderModal({ preserveScroll: true });
    }
  }

  // ------------------------------------------------------------- import modal
  function openImportModal() {
    setModal({ kind: "import", file: null, error: "", busy: false });
  }

  function importModalContent(modal) {
    const body = `<form id="import-form" data-form="import-form">
      <label class="dropzone" id="import-dropzone" for="import-file">
        ${icon("upload", 28)}
        <strong>点击选择 ZIP，或把文件拖到这里</strong>
        <span>最大 5 MB · 根目录需要 notify.json 和入口脚本</span>
      </label>
      <input id="import-file" type="file" accept=".zip,application/zip" class="sr-only" />
      ${modal.file ? `<div class="file-selected">${icon("check", 14)} ${esc(modal.file.name)} · ${esc(fmtBytes(modal.file.size))}</div>` : ""}
      <div style="margin-top: 16px">${banner("导入的包会以当前用户权限在本机执行，可以访问网络和本机文件。请只导入你信任的脚本；AI 生成的包也请先在预览里检查。", "warm")}</div>
      <p class="field-help" style="margin-top: 14px">不知道包长什么样？可以先下载模板库里的示例 ZIP 查看结构：<a class="inline-link" href="/api/templates/github-status/download">GitHub 状态示例</a></p>
      ${modal.error ? `<div style="margin-top: 14px">${banner(modal.error, "danger")}</div>` : ""}
    </form>`;
    return {
      title: "导入脚本包",
      subtitle: "支持 AI 对话里得到的 ZIP，也支持手动编写的监控包。",
      body,
      footer: `<button type="button" class="btn btn-ghost" data-action="close-modal" ${modal.busy ? "disabled" : ""}>取消</button>
        <button type="submit" form="import-form" class="btn btn-primary" ${!modal.file || modal.busy ? "disabled" : ""}>${modal.busy ? "正在导入…" : `${icon("upload", 16)} 导入并运行`}</button>`,
      locked: modal.busy,
    };
  }

  function bindImportDropzone() {
    const dropzone = document.getElementById("import-dropzone");
    if (!dropzone) return;
    const setFile = (file) => {
      if (!file || !S.modal || S.modal.kind !== "import" || S.modal.busy) return;
      S.modal.file = file;
      S.modal.error = "";
      renderModal({ preserveScroll: true });
    };
    ["dragenter", "dragover"].forEach((name) => {
      dropzone.addEventListener(name, (event) => {
        event.preventDefault();
        dropzone.classList.add("dragging");
      });
    });
    ["dragleave", "dragend"].forEach((name) => {
      dropzone.addEventListener(name, () => dropzone.classList.remove("dragging"));
    });
    dropzone.addEventListener("drop", (event) => {
      event.preventDefault();
      dropzone.classList.remove("dragging");
      const file = event.dataTransfer?.files?.[0];
      setFile(file);
    });
  }

  async function submitImport() {
    const modal = S.modal;
    if (!modal || modal.kind !== "import" || modal.busy) return;
    if (!modal.file) {
      toast("请先选择一个 ZIP 文件。", "warn");
      return;
    }
    modal.busy = true;
    modal.error = "";
    renderModal({ preserveScroll: true });
    const token = modal.token;
    try {
      const result = await api("/api/sources/import", { method: "POST", body: modal.file });
      if (!modalStillOpen(token)) return;
      const sourceId = result.source.id;
      closeModal();
      await refreshState({ processAlerts: false, render: false });
      navigate("sources");
      toast("脚本包已导入，正在做第一次检查…", "success");
      runSource(sourceId);
    } catch (error) {
      if (!modalStillOpen(token)) return;
      const current = S.modal;
      current.busy = false;
      current.error = error.message || "导入失败。";
      renderModal({ preserveScroll: true });
    }
  }

  // ------------------------------------------------------------- source modal
  function prettyJson(value) {
    try {
      return JSON.stringify(value ?? {}, null, 2);
    } catch (error) {
      return "{}";
    }
  }

  function runStatusClass(status) {
    if (status === "success") return "ok";
    if (status === "running") return "running";
    if (status === "error" || status === "timeout") return "error";
    return "idle";
  }

  function runStatusLabel(status) {
    switch (status) {
      case "success":
        return "成功";
      case "error":
        return "失败";
      case "timeout":
        return "超时";
      case "running":
        return "检查中";
      default:
        return status || "未知";
    }
  }

  function renderRunRow(run) {
    const triggerLabel = run.trigger === "schedule" ? "定时" : run.trigger === "manual" ? "手动" : run.trigger;
    const logs = [];
    if (run.stderr) logs.push(`<pre>${esc(run.stderr)}</pre>`);
    if (run.stdout) logs.push(`<pre>${esc(run.stdout)}</pre>`);
    return `<div class="run-row">
      <div class="run-row-head">
        <span class="status-badge ${runStatusClass(run.status)}"><span class="status-dot"></span>${esc(runStatusLabel(run.status))}</span>
        <span class="time-text">${esc(fmtTime(run.startedAt, true))}</span>
        <span class="pill">${esc(triggerLabel || "")}</span>
        <span class="time-text">${esc(fmtDuration(run.durationMs))}</span>
        ${run.notificationsSent ? `<span class="pill ok">发送 ${run.notificationsSent}</span>` : ""}
        ${run.notificationsSkipped ? `<span class="pill">跳过 ${run.notificationsSkipped}</span>` : ""}
      </div>
      ${run.summary ? `<p>${esc(run.summary)}</p>` : ""}
      ${run.error ? `<p class="run-error">${esc(run.error)}</p>` : ""}
      ${run.warnings ? `<p class="run-warn">${esc(run.warnings)}</p>` : ""}
      ${logs.length ? `<details class="run-logs"><summary>查看脚本日志</summary>${logs.join("")}</details>` : ""}
    </div>`;
  }

  function openSourceModal(id) {
    const source = currentSource(id);
    if (!source) {
      toast("这个监控已经不存在了。", "warn");
      return;
    }
    setModal({
      kind: "source",
      id,
      runs: null,
      runsLoading: true,
      runsError: "",
    });
    loadSourceRuns(id, S.modal.token);
  }

  function sourceRunsHTML(modal) {
    if (modal.runsLoading) {
      return `<div class="run-row"><span class="spinner"></span> 正在读取运行记录…</div>`;
    }
    if (modal.runsError) {
      return `<div>${banner(modal.runsError, "danger")}<div class="form-actions"><button type="button" class="btn btn-secondary btn-small" data-action="reload-source-runs">重试</button></div></div>`;
    }
    if (!modal.runs || modal.runs.length === 0) {
      return `<p class="field-help">还没有运行记录。点击“立即检查”跑一次。</p>`;
    }
    return modal.runs.map(renderRunRow).join("");
  }

  function updateSourceRunsDom(modal) {
    const container = document.getElementById("source-runs");
    if (container) container.innerHTML = sourceRunsHTML(modal);
  }

  async function loadSourceRuns(id, token) {
    try {
      const response = await api(`/api/sources/${encodeURIComponent(id)}/runs?limit=20`);
      if (!modalStillOpen(token) || S.modal.kind !== "source" || S.modal.id !== id) return;
      S.modal.runs = response.runs || [];
      S.modal.runsLoading = false;
      S.modal.runsError = "";
      updateSourceRunsDom(S.modal);
    } catch (error) {
      if (!modalStillOpen(token) || S.modal.kind !== "source" || S.modal.id !== id) return;
      S.modal.runsLoading = false;
      S.modal.runsError = error.message || "读取运行记录失败。";
      updateSourceRunsDom(S.modal);
    }
  }

  async function reloadSourceRuns() {
    const modal = S.modal;
    if (!modal || modal.kind !== "source") return;
    modal.runsLoading = true;
    modal.runsError = "";
    updateSourceRunsDom(modal);
    await loadSourceRuns(modal.id, modal.token);
  }

  function sourceModalContent(modal) {
    const source = currentSource(modal.id);
    if (!source) {
      return {
        title: "监控已不存在",
        subtitle: "它可能已经在另一个页面里被删除了。",
        body: `<div class="text-block"><p>关闭这个窗口并刷新页面即可。</p></div>`,
        footer: `<button type="button" class="btn btn-primary" data-action="close-modal">关闭</button>`,
      };
    }
    const manifest = source.manifest || {};
    const requiredSecrets = manifest.secrets || [];
    const secretChips = requiredSecrets.length
      ? `<div class="modal-title-row">${requiredSecrets.map((name) => {
          const set = source.secrets && Object.prototype.hasOwnProperty.call(source.secrets, name);
          return `<span class="pill ${set ? "ok" : "warn"} mono">${esc(name)}${set ? " ✓" : " 未填写"}</span>`;
        }).join("")}</div>`
      : "";
    const channelRows = S.data.channels.length
      ? `<div class="channel-options">${S.data.channels.map((channel) => `<label class="checkbox-row"><input type="checkbox" name="src-channels" value="${esc(channel.id)}" ${source.channelIds.includes(channel.id) ? "checked" : ""} /><span><strong>${esc(channel.name)}</strong> <span class="field-help">${esc(channel.label)}${channel.enabled ? "" : " · 已停用"}</span></span></label>`).join("")}</div>`
      : `<p class="field-help">还没有配置外部推送渠道，通知会先进入站内收件箱。</p>`;
    const runsHTML = sourceRunsHTML(modal);
    const status = sourceStatus(source);
    const running = isRunningSource(source.id);
    const body = `<div class="modal-title-row">
        <span class="status-badge ${status.cls}"><span class="status-dot"></span>${status.label}</span>
        <span class="pill mono">${esc(source.id)}</span>
        <span class="pill">${esc(source.runtime)}</span>
        <span class="pill">${esc(source.version)}</span>
        <span class="pill">${icon("clock", 12)} ${esc(source.scheduleLabel)}</span>
      </div>
      <form id="source-settings-form" data-form="source-settings" data-id="${esc(source.id)}" style="margin-top: 18px" autocomplete="off">
        <div class="source-form-grid">
          <div class="field">
            <label for="src-schedule">检查频率（cron）</label>
            <input id="src-schedule" class="input mono" type="text" value="${esc(source.schedule)}" spellcheck="false" />
            <p class="field-help">五段：分 时 日 月 周，按服务器时区（${esc(S.data.timezone)}）解释。例如 <code>*/15 * * * *</code>、<code>10 15 * * 1-5</code>。</p>
          </div>
          <div class="field">
            <label for="src-dedupe">重复通知抑制（分钟）</label>
            <input id="src-dedupe" class="input" type="number" min="0" max="43200" value="${Number(source.dedupeWindowMin)}" />
            <p class="field-help">相同 dedupeKey 在此时段内不会重复发送；0 表示不抑制。</p>
          </div>
          <div class="field span-2">
            <label for="src-config">运行配置 config</label>
            <textarea id="src-config" class="textarea mono" rows="5" spellcheck="false">${esc(prettyJson(source.config))}</textarea>
            <p class="field-help">JSON 对象，脚本通过 <code>ctx["config"]</code> 读取。可以把股票代码、仓库或阈值放在这里，不必改代码。</p>
          </div>
          <div class="field span-2">
            <label for="src-secrets">密钥 secrets</label>
            <textarea id="src-secrets" class="textarea mono" rows="3" spellcheck="false">${esc(prettyJson(source.secrets))}</textarea>
            <p class="field-help">JSON 对象，脚本通过 <code>ctx["secrets"]</code> 读取，只会传给这个脚本。</p>
            ${secretChips}
          </div>
          <div class="field span-2">
            <span class="field-label">发送到哪些外部渠道</span>
            ${channelRows}
            <p class="field-help">全部不勾选 = 发送到所有已启用的外部渠道；站内收件箱始终会收到。</p>
          </div>
          <div class="field span-2">
            <label class="checkbox-row"><input type="checkbox" id="src-enabled" ${source.enabled ? "checked" : ""} /><span>启用定时检查（取消后仍然可以手动检查）</span></label>
          </div>
        </div>
      </form>
      <div class="modal-section">
        <h3>运行记录</h3>
        <div class="run-history scrollable" id="source-runs">${runsHTML}</div>
      </div>`;
    return {
      title: esc(source.name),
      subtitle: esc(source.description || "监控设置与运行记录"),
      body,
      footer: `<button type="button" class="btn btn-danger btn-small" data-action="delete-source" data-id="${esc(source.id)}">${icon("trash", 14)} 删除</button>
        <a class="btn btn-ghost btn-small" href="/api/sources/${encodeURIComponent(source.id)}/package" download>${icon("download", 14)} 下载包</a>
        <span class="push-right"></span>
        <button type="button" class="btn btn-ghost" data-action="close-modal">关闭</button>
        <button type="button" class="btn btn-secondary btn-small" data-action="run-source-from-modal" data-id="${esc(source.id)}" ${running ? "disabled" : ""}>${running ? "检查中…" : `${icon("play", 14)} 立即检查`}</button>
        <button type="submit" form="source-settings-form" class="btn btn-primary btn-small">保存设置</button>`,
      wide: true,
    };
  }

  function parseJsonObject(text, label) {
    let value;
    try {
      value = JSON.parse(text || "{}");
    } catch (error) {
      throw new Error(`${label} 不是合法 JSON：${error.message}`);
    }
    if (!value || typeof value !== "object" || Array.isArray(value)) {
      throw new Error(`${label} 必须是 JSON 对象。`);
    }
    return value;
  }

  async function submitSourceSettings(form) {
    const id = form.dataset.id;
    let config;
    let secrets;
    try {
      config = parseJsonObject(form.querySelector("#src-config")?.value || "{}", "运行配置");
      secrets = parseJsonObject(form.querySelector("#src-secrets")?.value || "{}", "密钥");
    } catch (error) {
      toast(error.message, "error", 6000);
      return;
    }
    const schedule = (form.querySelector("#src-schedule")?.value || "").trim();
    const dedupeWindowMin = Number(form.querySelector("#src-dedupe")?.value);
    if (!Number.isInteger(dedupeWindowMin) || dedupeWindowMin < 0 || dedupeWindowMin > 43200) {
      toast("重复通知抑制时间必须是 0–43200 之间的整数分钟。", "error", 6000);
      return;
    }
    const channelIds = $$('input[name="src-channels"]:checked', form).map((input) => input.value);
    const enabled = Boolean(form.querySelector("#src-enabled")?.checked);
    const button = form.querySelector('button[type="submit"]');
    try {
      await api(`/api/sources/${encodeURIComponent(id)}`, {
        method: "PATCH",
        body: { schedule, config, secrets, channelIds, dedupeWindowMin, enabled },
      });
    } catch (error) {
      if (error.status !== 401) toast(error.message || "保存失败。", "error", 6500);
      return;
    }
    closeModal();
    await refreshState({ processAlerts: false, render: false });
    renderPage({ preserveScroll: true });
    toast("监控设置已保存。", "success");
  }

  // ------------------------------------------------------------ channel modal
  function openChannelModal() {
    setModal({ kind: "channel", mode: "create", type: null, id: null, error: "", busy: false });
  }

  function editChannel(id) {
    const channel = currentChannel(id);
    if (!channel) {
      toast("这个推送渠道已经不存在了。", "warn");
      return;
    }
    setModal({ kind: "channel", mode: "edit", type: channel.type, id, error: "", busy: false });
  }

  function channelFieldHTML(field, config) {
    const raw = Object.prototype.hasOwnProperty.call(config, field.key) ? config[field.key] : field.default;
    const value = field.type === "json"
      ? (typeof raw === "string" ? raw : prettyJson(raw || {}))
      : String(raw ?? "");
    const id = `channel-cfg-${field.key}`;
    const required = field.required ? " *" : "";
    let input;
    if (field.type === "json") {
      input = `<textarea id="${id}" class="textarea mono" rows="3" spellcheck="false" placeholder="${esc(field.placeholder || "")}">${esc(value)}</textarea>`;
    } else {
      input = `<input id="${id}" class="input" type="${field.type === "password" ? "password" : "text"}" value="${esc(value)}" placeholder="${esc(field.placeholder || "")}" spellcheck="false" autocomplete="off" />`;
    }
    return `<div class="field">
      <label for="${id}">${esc(field.label)}${required}</label>
      ${input}
      ${field.help ? `<p class="field-help">${esc(field.help)}</p>` : ""}
    </div>`;
  }

  function channelModalContent(modal) {
    const channelTypes = S.data.meta.channelTypes || [];
    if (!modal.type) {
      return {
        title: "添加推送渠道",
        subtitle: "选择一种方式把通知送到你的手机或群聊。",
        body: `<div class="channel-type-grid">
          ${channelTypes.map((item) => {
            const visual = channelVisual(item.type);
            return `<button type="button" class="channel-type-card" data-action="choose-channel-type" data-type="${esc(item.type)}">
              <div class="icon-tile small ${visual.tone}">${icon(visual.icon, 17)}</div>
              <div><strong>${esc(item.label)}</strong><span>${esc(item.description)}</span></div>
            </button>`;
          }).join("")}
        </div>`,
        footer: `<button type="button" class="btn btn-ghost" data-action="close-modal">取消</button>`,
      };
    }
    const meta = channelTypes.find((item) => item.type === modal.type);
    if (!meta) {
      return {
        title: "不支持的渠道",
        body: banner("这个渠道类型已经不可用。", "danger"),
        footer: `<button type="button" class="btn btn-ghost" data-action="channel-back">返回</button>`,
      };
    }
    const existing = modal.mode === "edit" && modal.id ? currentChannel(modal.id) : null;
    const config = existing ? existing.config || {} : {};
    const visual = channelVisual(meta.type);
    const body = `<form id="channel-form" data-form="channel-form" autocomplete="off">
      <div class="channel-type-head">
        <div class="icon-tile small ${visual.tone}">${icon(visual.icon, 17)}</div>
        <div><strong>${esc(meta.label)}</strong><span>${esc(meta.description)}</span></div>
        ${modal.mode === "create" ? `<button type="button" class="text-back push-right" data-action="channel-back">更换类型</button>` : ""}
      </div>
      <div class="source-form-grid">
        <div class="field span-2">
          <label for="channel-name">渠道名称</label>
          <input id="channel-name" class="input" type="text" value="${esc(existing ? existing.name : meta.label)}" placeholder="${esc(meta.label)}" />
        </div>
        ${meta.fields.map((field) => channelFieldHTML(field, config)).join("")}
      </div>
      ${modal.error ? `<div style="margin-top:14px">${banner(modal.error, "danger")}</div>` : ""}
    </form>`;
    return {
      title: modal.mode === "edit" ? "编辑推送渠道" : "添加推送渠道",
      subtitle: `${meta.label} · ${meta.description}`,
      body,
      footer: `<button type="button" class="btn btn-ghost" data-action="close-modal" ${modal.busy ? "disabled" : ""}>取消</button>
        <button type="submit" form="channel-form" class="btn btn-primary" ${modal.busy ? "disabled" : ""}>${modal.busy ? "保存中…" : `${icon("check", 16)} 保存并测试`}</button>`,
      locked: modal.busy,
    };
  }

  async function submitChannel(form) {
    const modal = S.modal;
    if (!modal || modal.kind !== "channel" || !modal.type || modal.busy) return;
    const meta = (S.data.meta.channelTypes || []).find((item) => item.type === modal.type);
    if (!meta) return;
    const name = (form.querySelector("#channel-name")?.value || "").trim();
    const config = {};
    for (const field of meta.fields) {
      const input = document.getElementById(`channel-cfg-${field.key}`);
      if (input) config[field.key] = input.value;
    }
    modal.busy = true;
    modal.error = "";
    renderModal({ preserveScroll: true });
    const token = modal.token;
    let channel;
    try {
      const response = modal.mode === "edit"
        ? await api(`/api/channels/${encodeURIComponent(modal.id)}`, { method: "PATCH", body: { name, config } })
        : await api("/api/channels", { method: "POST", body: { type: modal.type, name, config } });
      channel = response.channel;
    } catch (error) {
      if (modalStillOpen(token)) {
        const current = S.modal;
        current.busy = false;
        current.error = error.message || "保存失败。";
        renderModal({ preserveScroll: true });
      }
      return;
    }
    await refreshState({ processAlerts: false, render: false });
    if (modalStillOpen(token)) closeModal();
    renderPage({ preserveScroll: true });
    toast(modal.mode === "edit" ? "渠道已更新，正在发送测试消息…" : "渠道已添加，正在发送测试消息…", "success");
    try {
      const test = await api(`/api/channels/${encodeURIComponent(channel.id)}/test`, { method: "POST" });
      if (test.result.ok) toast("测试消息已发送，请查看你的设备。", "success");
      else toast(`测试失败：${test.result.error || "未知错误"}`, "error", 7000);
    } catch (error) {
      if (error.status !== 401) toast(`测试失败：${error.message || "未知错误"}`, "error", 7000);
    }
  }

  // ----------------------------------------------------------- confirm modal
  function openConfirm({ title, message, confirmLabel = "确认", action, id = null, danger = false }) {
    setModal({
      kind: "confirm",
      title,
      message,
      confirmLabel,
      action,
      id,
      danger,
      busy: false,
    });
  }

  function confirmModalContent(modal) {
    return {
      title: esc(modal.title),
      subtitle: "",
      body: `<div class="text-block"><p>${esc(modal.message)}</p></div>`,
      footer: `<button type="button" class="btn btn-ghost" data-action="close-modal" ${modal.busy ? "disabled" : ""}>取消</button>
        <button type="button" class="btn ${modal.danger ? "btn-danger" : "btn-primary"}" data-action="confirm-action" ${modal.busy ? "disabled" : ""}>${modal.busy ? "处理中…" : esc(modal.confirmLabel)}</button>`,
      locked: modal.busy,
    };
  }

  async function confirmAction() {
    const modal = S.modal;
    if (!modal || modal.kind !== "confirm" || modal.busy) return;
    modal.busy = true;
    renderModal({ preserveScroll: true });
    const token = modal.token;
    try {
      if (modal.action === "delete-source") {
        await api(`/api/sources/${encodeURIComponent(modal.id)}`, { method: "DELETE" });
        if (modalStillOpen(token)) closeModal();
        await refreshState({ processAlerts: false, render: false });
        renderPage({ preserveScroll: true });
        toast("监控已删除。", "success");
      } else if (modal.action === "delete-channel") {
        await api(`/api/channels/${encodeURIComponent(modal.id)}`, { method: "DELETE" });
        if (modalStillOpen(token)) closeModal();
        await refreshState({ processAlerts: false, render: false });
        renderPage({ preserveScroll: true });
        toast("推送渠道已删除。", "success");
      } else if (modal.action === "clear-ai-key") {
        await api("/api/settings/ai", { method: "PUT", body: { clearApiKey: true } });
        if (modalStillOpen(token)) closeModal();
        await refreshState({ processAlerts: false, render: false });
        renderPage({ preserveScroll: true });
        toast("已清除保存在服务端的 API Key。", "success");
      } else {
        if (modalStillOpen(token)) closeModal();
      }
    } catch (error) {
      if (modalStillOpen(token)) {
        const current = S.modal;
        current.busy = false;
        renderModal({ preserveScroll: true });
      }
      if (error.status !== 401) toast(error.message || "操作失败。", "error", 6500);
    }
  }

  // ---------------------------------------------------------- protocol modal
  const PROTOCOL_TEXT = `包结构
  notify.json    清单
  check.py       入口脚本（或 check.js）

notify.json 示例
{
  "id": "my-monitor",
  "name": "我的监控",
  "version": "1.0.0",
  "description": "一句话说明",
  "runtime": "python",
  "entry": "check.py",
  "schedule": "*/30 * * * *",
  "timeoutSec": 30,
  "config": {"symbol": "600519"},
  "secrets": ["MY_TOKEN"],
  "dedupeWindowMin": 720
}

运行器通过环境变量 SIGNAL_CONTEXT 传入 JSON
{
  "source": {"id": "my-monitor", "name": "我的监控"},
  "config": {...},
  "secrets": {...},
  "state": {...},
  "now": "2026-12-15T17:00:00+08:00",
  "lastRunAt": "..."
}

脚本向 stdout 输出一个 JSON 对象
{
  "notifications": [
    {
      "title": "标题",
      "body": "正文",
      "url": "https://...",
      "priority": "normal",
      "tags": ["..."],
      "dedupeKey": "event-key"
    }
  ],
  "state": {...},
  "summary": "本次检查的一句话结果"
}

priority：low / normal / high / urgent
cron：五段式（分 时 日 月 周），按服务器时区解释。
变化型监控应把已通知的事件保存在 state 中，避免每轮重复；
定期报告应在 dedupeKey 中加入日期或小时。`;

  function protocolModalContent() {
    return {
      title: "脚本包协议",
      subtitle: "一个 ZIP，根目录包含 notify.json 和入口脚本。",
      body: `<div class="text-block" style="margin-bottom: 14px">
          <p>你可以让任意 AI 按这个协议写脚本，再从这里导入；也可以让知更里的 AI 引擎直接生成。Python 使用 3.11+ 标准库，Node 只使用内置模块。</p>
        </div>
        <pre class="doc-pre">${esc(PROTOCOL_TEXT)}</pre>
        <p class="field-help" style="margin-top: 12px">完整说明和 AI 提示词见项目 README。脚本会在本机执行，应用不是沙箱。</p>`,
      footer: `<button type="button" class="btn btn-primary" data-action="close-modal">关闭</button>`,
      wide: true,
    };
  }

  // ------------------------------------------------------------- data actions
  async function refreshState({ initial = false, processAlerts = false, render = true, preserveScroll = true } = {}) {
    const data = await api("/api/state");
    let incoming = [];
    if (!initial && S.alertsPrimed) {
      incoming = data.notifications.filter((item) => !item.read && !S.knownIds.has(item.id));
    }
    S.data = data;
    S.knownIds = new Set(data.notifications.map((item) => item.id));
    S.alertsPrimed = true;
    if (processAlerts && incoming.length) notifyBrowserNew(incoming);
    if (render) renderPage({ preserveScroll });
    return data;
  }

  function startPolling() {
    stopPolling();
    S.pollTimer = window.setInterval(pollOnce, 15000);
  }

  function stopPolling() {
    if (S.pollTimer) {
      window.clearInterval(S.pollTimer);
      S.pollTimer = null;
    }
  }

  async function pollOnce() {
    if (!S.session || !S.session.authenticated || !S.data) return;
    try {
      await refreshState({ processAlerts: true, render: false });
      const active = document.activeElement;
      const editing = Boolean(
        S.modal ||
          S.route === "settings" ||
          (active && active.closest && active.closest("#app") && ["INPUT", "TEXTAREA", "SELECT"].includes(active.tagName))
      );
      if (!editing) renderPage({ preserveScroll: true });
    } catch (error) {
      if (error && error.status === 401) return;
      console.warn("轮询失败", error);
    }
  }

  async function toggleSource(id) {
    const source = currentSource(id);
    if (!source) return;
    const nextEnabled = !source.enabled;
    await api(`/api/sources/${encodeURIComponent(id)}`, { method: "PATCH", body: { enabled: nextEnabled } });
    await refreshState({ processAlerts: false });
    toast(nextEnabled ? "已恢复定时检查。" : "已暂停定时检查。", "success");
  }

  async function runSource(id) {
    if (S.localRunning.has(id)) return;
    const source = currentSource(id);
    S.localRunning.add(id);
    renderPage({ preserveScroll: true });
    try {
      const response = await api(`/api/sources/${encodeURIComponent(id)}/run`, { method: "POST" });
      const run = response.run;
      await refreshState({ processAlerts: false, render: false });
      if (run.status === "success") {
        if (run.notificationsSent > 0) {
          const skipped = run.notificationsSkipped ? `，跳过 ${run.notificationsSkipped} 条重复` : "";
          toast(`检查完成：发送了 ${run.notificationsSent} 条通知${skipped}。`, "success", 5000);
        } else if (run.notificationsSkipped > 0) {
          toast(`检查完成：跳过 ${run.notificationsSkipped} 条重复通知。`, "info");
        } else {
          toast("检查完成，没有新变化。", "info");
        }
        if (run.warnings) toast(`外部推送有失败：${run.warnings}`, "warn", 6500);
      } else {
        toast(`检查失败：${run.error || "未知错误"}`, "error", 7000);
      }
    } catch (error) {
      if (error.status === 409) toast("这个监控正在检查中，请稍候。", "warn");
      else if (error.status !== 401) toast(error.message || "检查失败。", "error", 6500);
    } finally {
      S.localRunning.delete(id);
      renderPage({ preserveScroll: true });
      if (S.modal && S.modal.kind === "source" && S.modal.id === id) {
        loadSourceRuns(id, S.modal.token);
      }
    }
  }

  function markNotificationFromLink(id) {
    const notification = (S.data?.notifications || []).find((item) => item.id === id);
    if (!notification || notification.read) return;
    api(`/api/notifications/${encodeURIComponent(id)}/read`, { method: "POST", body: { read: true } })
      .then(() => refreshState({ processAlerts: false }))
      .catch(() => {});
  }

  async function toggleRead(id, read) {
    await api(`/api/notifications/${encodeURIComponent(id)}/read`, { method: "POST", body: { read } });
    await refreshState({ processAlerts: false });
  }

  async function markAllRead() {
    await api("/api/notifications/read-all", { method: "POST" });
    await refreshState({ processAlerts: false });
    toast("全部标为已读。", "success");
  }

  async function toggleChannel(id) {
    const channel = currentChannel(id);
    if (!channel) return;
    await api(`/api/channels/${encodeURIComponent(id)}`, { method: "PATCH", body: { enabled: !channel.enabled } });
    await refreshState({ processAlerts: false });
    toast(channel.enabled ? "渠道已停用。" : "渠道已启用。", "success");
  }

  async function testChannel(id) {
    const response = await api(`/api/channels/${encodeURIComponent(id)}/test`, { method: "POST" });
    if (response.result.ok) toast("测试消息已发送，请查看你的设备。", "success");
    else toast(`发送失败：${response.result.error || "未知错误"}`, "error", 7000);
  }

  async function installTemplate(id) {
    const response = await api(`/api/templates/${encodeURIComponent(id)}/install`, { method: "POST" });
    await refreshState({ processAlerts: false, render: false });
    navigate("sources");
    toast("模板已添加，正在做第一次检查…", "success");
    runSource(response.source.id);
  }

  async function logoutAction() {
    await logout();
  }

  // ---------------------------------------------------------- AI / settings
  async function saveAiSettings(form) {
    const baseUrl = (form.querySelector("#ai-base")?.value || "").trim();
    const model = (form.querySelector("#ai-model")?.value || "").trim();
    const apiKey = (form.querySelector("#ai-key")?.value || "").trim();
    await api("/api/settings/ai", { method: "PUT", body: { baseUrl, model, apiKey } });
    await refreshState({ processAlerts: false });
    toast("AI 设置已保存。", "success");
  }

  async function testAi() {
    const response = await api("/api/ai/test", { method: "POST" });
    toast(response.ok ? `连接成功：${response.message || "模型已响应"}` : "连接失败。", response.ok ? "success" : "error", 6000);
  }

  async function saveGeneral(form) {
    const timezone = form.querySelector("#timezone-select")?.value || "";
    await api("/api/settings/general", { method: "PUT", body: { timezone } });
    await refreshState({ processAlerts: false });
    toast("时区已保存，所有监控的下次运行时间已重新计算。", "success");
  }

  // --------------------------------------------------------------- browser UI
  async function registerServiceWorker() {
    if (!("serviceWorker" in navigator) || !window.isSecureContext) return;
    try {
      await navigator.serviceWorker.register("/sw.js");
    } catch (error) {
      console.warn("Service worker 注册失败", error);
    }
  }

  async function showBrowserNotification(item) {
    if (!("Notification" in window) || Notification.permission !== "granted") return;
    const title = item.title || "知更通知";
    const options = {
      body: item.body || title,
      icon: "/icons/icon-192.png",
      badge: "/icons/favicon-32.png",
      tag: item.id || "zhigeng",
      data: { id: item.id || "", url: item.url || "" },
    };
    try {
      if ("serviceWorker" in navigator) {
        const registration = await navigator.serviceWorker.getRegistration();
        if (registration) {
          await registration.showNotification(title, options);
          return;
        }
      }
      const notification = new Notification(title, options);
      notification.onclick = () => {
        window.focus();
        notification.close();
      };
    } catch (error) {
      console.warn("浏览器通知发送失败", error);
    }
  }

  function notifyBrowserNew(items) {
    const state = browserAlertState();
    if (!state.enabled) return;
    const lookingAtInbox = S.route === "inbox" && document.visibilityState === "visible" && document.hasFocus();
    if (lookingAtInbox) return;
    items.slice(0, 3).forEach((item) => showBrowserNotification(item));
  }

  function refreshBrowserPanel() {
    const panel = document.getElementById("browser-alerts-panel");
    if (panel) panel.outerHTML = renderBrowserPanel();
  }

  async function enableBrowserAlerts() {
    const state = browserAlertState();
    if (!state.supported) {
      toast("当前页面不是 HTTPS 或 localhost，浏览器不允许网页发送系统通知。", "warn", 6000);
      return;
    }
    let permission = state.permission;
    if (permission !== "granted") {
      permission = await Notification.requestPermission();
    }
    if (permission !== "granted") {
      toast("没有获得通知权限。可以在浏览器的站点设置里重新允许。", "error", 6000);
      refreshBrowserPanel();
      return;
    }
    try {
      window.localStorage.setItem(BROWSER_ALERT_KEY, "1");
    } catch (error) {
      // ignore private-mode storage errors
    }
    await registerServiceWorker();
    refreshBrowserPanel();
    toast("浏览器提醒已开启。页面保持打开时生效。", "success");
  }

  function disableBrowserAlerts() {
    try {
      window.localStorage.removeItem(BROWSER_ALERT_KEY);
    } catch (error) {
      // ignore
    }
    refreshBrowserPanel();
    toast("浏览器提醒已关闭。外部推送不受影响。", "info");
  }

  async function testBrowserAlert() {
    const state = browserAlertState();
    if (!state.supported) {
      toast("当前页面不是 HTTPS 或 localhost，无法使用浏览器通知。", "warn", 6000);
      return;
    }
    if (Notification.permission !== "granted") {
      toast("请先开启浏览器提醒并允许通知权限。", "warn");
      return;
    }
    try {
      await showBrowserNotification({
        id: "test",
        title: "知更测试提醒",
        body: "如果你看到这条系统通知，说明浏览器提醒已经就绪。",
        url: "",
      });
      toast("测试提醒已发送。", "success");
    } catch (error) {
      toast("浏览器未能发送通知，请检查站点权限。", "error", 6000);
    }
  }

  // --------------------------------------------------------------- modal open
  function chooseChannelType(type) {
    const modal = S.modal;
    if (!modal || modal.kind !== "channel") return;
    modal.type = type;
    modal.error = "";
    renderModal({ preserveScroll: true });
  }

  function channelBack() {
    const modal = S.modal;
    if (!modal || modal.kind !== "channel" || modal.mode !== "create") return;
    modal.type = null;
    modal.error = "";
    renderModal();
  }

  function deleteSourcePrompt(id) {
    const source = currentSource(id);
    if (!source) return;
    openConfirm({
      title: "删除这个监控？",
      message: `“${source.name}”的脚本包、运行记录和通知都会被删除，无法恢复。如果它正在检查，需要等当前运行结束后再删除。`,
      confirmLabel: "删除监控",
      action: "delete-source",
      id,
      danger: true,
    });
  }

  function deleteChannelPrompt(id) {
    const channel = currentChannel(id);
    if (!channel) return;
    openConfirm({
      title: "删除这个推送渠道？",
      message: `“${channel.name}”会从后续通知中移除。只勾选了这个渠道的监控会改为发送到全部已启用渠道（包括站内收件箱）。`,
      confirmLabel: "删除渠道",
      action: "delete-channel",
      id,
      danger: true,
    });
  }

  // ------------------------------------------------------------------ events
  async function handleClick(event) {
    const target = event.target instanceof Element ? event.target.closest("[data-action]") : null;
    if (!target) return;
    const action = target.dataset.action;
    if (action === "open-notification") {
      markNotificationFromLink(target.dataset.id);
      return;
    }
    if (target.disabled) return;
    event.preventDefault();
    try {
      switch (action) {
        case "close-modal":
          closeModal();
          break;
        case "filter-notices":
          S.filter = target.dataset.filter === "unread" ? "unread" : "all";
          renderPage({ preserveScroll: true });
          break;
        case "mark-all-read":
          await markAllRead();
          break;
        case "toggle-read":
          await toggleRead(target.dataset.id, target.dataset.read === "true");
          break;
        case "toggle-source":
          await toggleSource(target.dataset.id);
          break;
        case "run-source":
          runSource(target.dataset.id);
          break;
        case "open-source":
          openSourceModal(target.dataset.id);
          break;
        case "install-template":
          await installTemplate(target.dataset.id);
          break;
        case "open-ai":
          openAiModal();
          break;
        case "open-import":
          openImportModal();
          break;
        case "open-channel":
          openChannelModal();
          break;
        case "choose-channel-type":
          chooseChannelType(target.dataset.type);
          break;
        case "channel-back":
          channelBack();
          break;
        case "edit-channel":
          editChannel(target.dataset.id);
          break;
        case "delete-channel":
          deleteChannelPrompt(target.dataset.id);
          break;
        case "delete-source":
          deleteSourcePrompt(target.dataset.id);
          break;
        case "toggle-channel":
          await toggleChannel(target.dataset.id);
          break;
        case "test-channel":
          await testChannel(target.dataset.id);
          break;
        case "test-ai":
          await testAi();
          break;
        case "clear-ai-key":
          openConfirm({
            title: "清除已保存的 API Key？",
            message: "清除后，AI 生成会使用环境变量里的 Key；如果也没有环境变量，就无法生成新的脚本。模板和已有监控不受影响。",
            confirmLabel: "清除 Key",
            action: "clear-ai-key",
            danger: true,
          });
          break;
        case "ai-example":
          applyAiExample(target.dataset.example);
          break;
        case "ai-file-tab":
          switchAiFile(target.dataset.file);
          break;
        case "ai-back":
          backToAiPrompt();
          break;
        case "ai-install":
          await installAiDraft();
          break;
        case "ai-goto-settings":
          closeModal();
          navigate("settings");
          window.setTimeout(() => {
            const panel = document.getElementById("ai-settings-card");
            if (panel) panel.scrollIntoView({ behavior: "smooth", block: "start" });
          }, 100);
          break;
        case "reload-source-runs":
          await reloadSourceRuns();
          break;
        case "run-source-from-modal": {
          const id = target.dataset.id;
          closeModal();
          runSource(id);
          break;
        }
        case "confirm-action":
          await confirmAction();
          break;
        case "enable-browser-alert":
          await enableBrowserAlerts();
          break;
        case "disable-browser-alert":
          disableBrowserAlerts();
          break;
        case "test-browser-alert":
          await testBrowserAlert();
          break;
        case "show-protocol":
          setModal({ kind: "protocol" });
          break;
        case "logout":
          await logoutAction();
          break;
        case "reload-page":
          window.location.reload();
          break;
        default:
          console.warn("未知操作", action);
      }
    } catch (error) {
      if (error && error.status !== 401) {
        toast(error.message || "操作失败。", "error", 6500);
      }
    }
  }

  async function handleSubmit(event) {
    const form = event.target instanceof Element ? event.target.closest("form[data-form]") : null;
    if (!form) return;
    event.preventDefault();
    const kind = form.dataset.form;
    try {
      switch (kind) {
        case "login":
          await submitLogin(form);
          break;
        case "ai-generate":
          await submitAiGenerate(form);
          break;
        case "import-form":
          await submitImport();
          break;
        case "source-settings":
          await submitSourceSettings(form);
          break;
        case "channel-form":
          await submitChannel(form);
          break;
        case "ai-settings":
          await saveAiSettings(form);
          break;
        case "general-settings":
          await saveGeneral(form);
          break;
        default:
          break;
      }
    } catch (error) {
      if (error && error.status !== 401) {
        toast(error.message || "操作失败。", "error", 6500);
      }
    }
  }

  function handleChange(event) {
    const target = event.target;
    if (!(target instanceof Element)) return;
    if (target.id === "import-file") {
      if (!S.modal || S.modal.kind !== "import" || S.modal.busy) return;
      const file = target.files && target.files[0];
      S.modal.file = file || null;
      S.modal.error = "";
      renderModal({ preserveScroll: true });
      return;
    }
    if (target.id === "ai-schedule") {
      const customWrap = document.getElementById("ai-cron-custom-wrap");
      const customInput = document.getElementById("ai-cron-custom");
      if (customWrap) customWrap.classList.toggle("visible", target.value === "__custom");
      if (target.value === "__custom") {
        if (customInput) customInput.focus();
      } else if (customInput) {
        customInput.value = "";
      }
    }
  }

  function handleKeydown(event) {
    if (S.modal) {
      if (event.key === "Escape") {
        if (!modalLocked(S.modal)) {
          event.preventDefault();
          closeModal();
        }
        return;
      }
      if (event.key === "Tab") {
        const modal = document.querySelector("#modal-root .modal");
        if (!modal) return;
        const focusable = $$(
          'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
          modal
        ).filter((element) => element.offsetParent !== null);
        if (!focusable.length) return;
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        const active = document.activeElement;
        if (event.shiftKey) {
          if (active === first || active === modal || !modal.contains(active)) {
            event.preventDefault();
            last.focus();
          }
        } else if (active === last) {
          event.preventDefault();
          first.focus();
        }
      }
      return;
    }
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
      const active = document.activeElement;
      if (active && active.id === "ai-prompt") {
        const form = document.getElementById("ai-generate-form");
        if (form && typeof form.requestSubmit === "function") {
          event.preventDefault();
          form.requestSubmit();
        }
      }
    }
  }

  function bindEvents() {
    document.addEventListener("click", handleClick);
    document.addEventListener("submit", handleSubmit);
    document.addEventListener("change", handleChange);
    document.addEventListener("keydown", handleKeydown);
    window.addEventListener("hashchange", handleRouteChange);
  }

  // -------------------------------------------------------------------- boot
  async function init() {
    bindEvents();
    S.route = routeFromHash();
    registerServiceWorker();
    let session;
    try {
      session = await api("/api/session");
    } catch (error) {
      renderFatal(error.message || "无法连接到知更服务。");
      return;
    }
    S.session = session;
    if (session.authRequired && !session.authenticated) {
      renderLogin();
      return;
    }
    try {
      await refreshState({ initial: true, processAlerts: false, render: false });
      startPolling();
      renderPage({ preserveScroll: false });
    } catch (error) {
      renderFatal(error.message || "加载数据失败。");
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
