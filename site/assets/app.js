(function () {
  const TEXT = {
    en: {
      status: { current: "Current", delayed: "Update delayed", expired: "Data expired", loading: "Loading" },
      coverage: "BNB Chain · {start} to {end} UTC · collection {collected}",
      cards: {
        windowTx: "Verified window · router transactions",
        windowSenders: "Verified window · transaction senders",
        hourTx: "Latest complete UTC hour · router transactions",
        hourSenders: "Latest complete UTC hour · transaction senders",
        chains: "Tracked chains",
        contracts: "Verified contracts"
      },
      hours: "{n} complete UTC hours",
      union: "Distinct addresses in the window",
      change: "vs previous hour",
      na: "N/A",
      chartNote: "Bars are router transactions in each complete UTC hour. The line is a 7-hour average when seven consecutive hours exist. The other line is distinct transaction senders that hour.",
      chartTx: "Router transactions",
      chartAvg: "7-hour average",
      chartSenders: "Transaction senders",
      missing: "Not collected",
      date: "UTC hour",
      events: "Events",
      growthDay: "Latest complete UTC hour versus the previous complete UTC hour: router transactions {tx}. This is a one-hour comparison, not a long-term trend.",
      competition: "V0.1 measures Bitget Wallet on BNB Chain only. Other wallet services are not ranked, because they have not been measured with the same method.",
      chainOne: "{name} is the only measured chain, from {start} to {end} UTC. Router transactions in range: {tx}. Distinct transaction senders in range: {senders}. Verified contracts in the headline: {verified}. A 100% chain share is not shown.",
      colContract: "Contract",
      colChain: "Chain",
      colAddress: "Address",
      colType: "Type",
      colVersion: "Version",
      colConfidence: "Confidence",
      colTx: "Router transactions",
      colEvents: "Events",
      colLinks: "Links",
      confidence: { high: "High", medium: "Medium", low: "Low" },
      excluded: "Not in headline",
      included: "In headline",
      copy: "Copy",
      copied: "Copied",
      explorer: "Explorer",
      evidence: "Evidence",
      health: {
        collected: "Last successful collection",
        built: "Last successful build",
        coverage: "Statistics window",
        asof: "Data through",
        chains: "Chains",
        wallets: "Wallet services",
        contracts: "Verified contracts",
        method: "Method version",
        attribution: "Attribution version",
        sources: "Sources",
        failure: "Latest recorded failure",
        none: "None recorded in this snapshot"
      },
      loadError: "The published data files could not be loaded.",
      downloads: "Downloads"
    },
    zh: {
      status: { current: "正常", delayed: "更新延迟", expired: "数据过期", loading: "加载中" },
      coverage: "BNB Chain · {start} 至 {end} UTC · 采集于 {collected}",
      cards: {
        windowTx: "已验证窗口 · 路由交易",
        windowSenders: "已验证窗口 · 交易发起地址",
        hourTx: "最近一个完整 UTC 小时 · 路由交易",
        hourSenders: "最近一个完整 UTC 小时 · 交易发起地址",
        chains: "已追踪公链",
        contracts: "已验证合约"
      },
      hours: "{n} 个完整 UTC 小时",
      union: "窗口内去重地址",
      change: "相对上一小时",
      na: "N/A",
      chartNote: "柱为每个完整 UTC 小时的路由交易。连续 7 个小时都存在时，线为 7 小时均值。另一条线是该小时的去重交易发起地址。",
      chartTx: "路由交易",
      chartAvg: "7 小时均值",
      chartSenders: "交易发起地址",
      missing: "未采集",
      date: "UTC 小时",
      events: "事件数",
      growthDay: "最近一个完整 UTC 小时相对上一个完整 UTC 小时：路由交易 {tx}。这是单小时对比，不是长期趋势。",
      competition: "V0.1 只测量 BNB Chain 上的 Bitget Wallet。其他钱包服务尚未用同一方法测量，因此不参与排名。",
      chainOne: "目前只测量 {name}，时间范围为 {start} 至 {end} UTC。区间内路由交易 {tx} 笔，去重交易发起地址 {senders} 个，计入核心指标的已验证合约 {verified} 个。单一公链不展示 100% 份额。",
      colContract: "合约",
      colChain: "公链",
      colAddress: "地址",
      colType: "类型",
      colVersion: "版本",
      colConfidence: "置信度",
      colTx: "路由交易",
      colEvents: "事件数",
      colLinks: "链接",
      confidence: { high: "高", medium: "中", low: "低" },
      excluded: "不计入核心指标",
      included: "计入核心指标",
      copy: "复制",
      copied: "已复制",
      explorer: "浏览器",
      evidence: "证据",
      health: {
        collected: "最近成功采集",
        built: "最近成功构建",
        coverage: "统计区间",
        asof: "数据截止",
        chains: "公链",
        wallets: "钱包服务",
        contracts: "已验证合约",
        method: "方法版本",
        attribution: "归因版本",
        sources: "数据源",
        failure: "最近一次失败记录",
        none: "本快照没有失败记录"
      },
      loadError: "无法加载已发布的数据文件。",
      downloads: "下载"
    }
  };

  const state = { lang: document.documentElement.dataset.lang || "en", data: null, range: "ALL", chart: null };

  function t() { return TEXT[state.lang]; }
  function fill(template, values) {
    return template.replace(/\{(\w+)\}/g, function (_, key) { return values[key] == null ? "" : values[key]; });
  }
  function num(value) {
    if (value == null) return "—";
    return new Intl.NumberFormat(state.lang === "zh" ? "zh-CN" : "en-US", { maximumFractionDigits: 0 }).format(value);
  }
  function pct(value) {
    if (value == null) return t().na;
    const formatted = new Intl.NumberFormat(state.lang === "zh" ? "zh-CN" : "en-US", {
      style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1, signDisplay: "exceptZero"
    }).format(value);
    return formatted;
  }
  function when(iso) {
    if (!iso) return "—";
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return iso;
    return new Intl.DateTimeFormat(state.lang === "zh" ? "zh-CN" : "en-GB", {
      timeZone: "UTC", year: "numeric", month: "short", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23"
    }).format(date) + " UTC";
  }
  function dayLabel(iso) {
    if (!iso) return "—";
    return iso.slice(0, 16).replace("T", " ");
  }
  function axisHour(label) {
    if (!label || label.length < 13) return label || "";
    return label.slice(5, 10) + " " + label.slice(11, 13) + ":00";
  }
  function staleness(iso) {
    const then = Date.parse(iso || "");
    if (!then) return "expired";
    const hours = (Date.now() - then) / 36e5;
    if (hours <= 18) return "current";
    if (hours <= 36) return "delayed";
    return "expired";
  }
  function short(address) {
    if (!address || address.length < 12) return address || "—";
    return address.slice(0, 6) + "…" + address.slice(-4);
  }
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function setLang(lang) {
    state.lang = lang === "zh" ? "zh" : "en";
    localStorage.setItem("wallet-observatory-lang", state.lang);
    document.documentElement.dataset.lang = state.lang;
    document.documentElement.lang = state.lang === "zh" ? "zh-CN" : "en";
    document.getElementById("lang-en").setAttribute("aria-pressed", String(state.lang === "en"));
    document.getElementById("lang-zh").setAttribute("aria-pressed", String(state.lang === "zh"));
    render();
  }

  async function load() {
    const files = ["overview.json", "daily_activity.json", "chain_distribution.json", "contract_activity.json", "data_health.json", "manifest.json"];
    const entries = await Promise.all(files.map(async function (name) {
      const response = await fetch("data/" + name, { cache: "no-cache" });
      if (!response.ok) throw new Error(name);
      return [name, await response.json()];
    }));
    state.data = Object.fromEntries(entries);
    const series = state.data["daily_activity.json"].series || [];
    state.range = series.length >= 12 ? "12" : "ALL";
    render();
  }

  function card(label, value, extra, primary) {
    const node = el("article", "card" + (primary ? " primary" : ""));
    node.appendChild(el("div", "label", label));
    const number = el("div", primary ? "value" : "value plain", value);
    node.appendChild(number);
    if (extra) node.appendChild(extra);
    return node;
  }
  function changeNode(value) {
    const node = el("div", "change", value == null ? t().na : pct(value) + " " + t().change);
    if (value > 0) node.classList.add("up");
    if (value < 0) node.classList.add("down");
    return node;
  }

  function renderMetrics() {
    const copy = t();
    const overview = state.data["overview.json"];
    const root = document.getElementById("metrics");
    root.replaceChildren();
    const span = overview.verified_window;
    const last = overview.last_complete_hour;
    root.appendChild(card(copy.cards.windowTx, num(span.router_transactions), el("div", "sub", fill(copy.hours, { n: span.complete_hours })), true));
    root.appendChild(card(copy.cards.windowSenders, num(span.transaction_senders), el("div", "sub", copy.union), true));
    root.appendChild(card(copy.cards.hourTx, num(last.router_transactions), changeNode(last.transaction_change_vs_previous_complete_hour), true));
    root.appendChild(card(copy.cards.hourSenders, num(last.transaction_senders), changeNode(last.sender_change_vs_previous_complete_hour), false));
    root.appendChild(card(copy.cards.chains, num(overview.tracked_chains), el("div", "sub", "BNB Chain"), false));
    root.appendChild(card(copy.cards.contracts, num(overview.verified_contracts), el("div", "sub", state.lang === "zh" ? "高置信度" : "High confidence"), false));
    document.getElementById("coverage").textContent = fill(copy.coverage, {
      start: dayLabel(overview.coverage_start),
      end: dayLabel(overview.coverage_end),
      collected: when(overview.last_successful_collection_at)
    });
  }

  function visibleSeries() {
    const series = state.data["daily_activity.json"].series || [];
    if (state.range === "ALL") return series;
    const count = Number(state.range);
    return series.slice(-count);
  }

  function renderRanges() {
    const series = state.data["daily_activity.json"].series || [];
    const root = document.getElementById("ranges");
    root.replaceChildren();
    const options = [];
    if (series.length >= 12) options.push(["12", "12H"]);
    options.push(["ALL", "ALL"]);
    const seen = new Set();
    options.forEach(function (option) {
      if (seen.has(option[0])) return;
      seen.add(option[0]);
      const button = el("button", "", option[1]);
      button.type = "button";
      button.setAttribute("aria-pressed", String(state.range === option[0]));
      button.addEventListener("click", function () {
        state.range = option[0];
        renderRanges();
        renderChart();
      });
      root.appendChild(button);
    });
    if (!seen.has(state.range)) state.range = "ALL";
  }

  function renderChart() {
    const copy = t();
    const series = visibleSeries();
    document.getElementById("chart-note").textContent = copy.chartNote;
    if (!window.echarts) return;
    if (!state.chart) state.chart = echarts.init(document.getElementById("chart"), null, { renderer: "canvas" });
    state.chart.setOption({
      backgroundColor: "transparent",
      textStyle: { color: "#a0bac2", fontFamily: "Segoe UI, system-ui, sans-serif" },
      legend: { textStyle: { color: "#a0bac2" }, top: 0 },
      tooltip: {
        trigger: "axis",
        backgroundColor: "#062a33",
        borderColor: "#20434d",
        textStyle: { color: "#f2fafc" },
        formatter: function (items) {
          const date = items[0] ? items[0].axisValue : "";
          const lines = [date + " UTC"];
          items.forEach(function (item) {
            const value = item.data == null ? copy.missing : num(item.data);
            lines.push(item.marker + item.seriesName + ": " + value);
          });
          return lines.join("<br>");
        }
      },
      grid: { left: 48, right: 48, top: 36, bottom: 28 },
      xAxis: {
        type: "category",
        data: series.map(function (point) { return axisHour(point.hour || point.date); }),
        axisLine: { lineStyle: { color: "#20434d" } },
        axisLabel: { color: "#8eafb8" }
      },
      yAxis: [
        { type: "value", axisLabel: { color: "#8eafb8" }, splitLine: { lineStyle: { color: "#20434d" } } },
        { type: "value", axisLabel: { color: "#8eafb8" }, splitLine: { show: false } }
      ],
      series: [
        {
          name: copy.chartTx,
          type: "bar",
          data: series.map(function (point) { return point.router_transactions; }),
          itemStyle: { color: "#00f0ff" },
          barMaxWidth: 18
        },
        {
          name: copy.chartAvg,
          type: "line",
          data: series.map(function (point) { return point.trailing_7h_average_router_transactions; }),
          connectNulls: false,
          showSymbol: false,
          lineStyle: { color: "#00b8c8", width: 2 }
        },
        {
          name: copy.chartSenders,
          type: "line",
          yAxisIndex: 1,
          data: series.map(function (point) { return point.transaction_senders; }),
          connectNulls: false,
          showSymbol: series.length < 16,
          lineStyle: { color: "#7b91d8", width: 2 }
        }
      ]
    }, true);
  }

  function renderTable() {
    const copy = t();
    const table = document.getElementById("daily-table");
    const head = el("thead");
    const row = el("tr");
    [copy.date, copy.chartTx, copy.chartSenders, copy.events].forEach(function (label) {
      row.appendChild(el("th", "", label));
    });
    head.appendChild(row);
    const body = el("tbody");
    (state.data["daily_activity.json"].series || []).slice().reverse().forEach(function (point) {
      const line = el("tr");
      line.appendChild(el("td", "", axisHour(point.hour || point.date)));
      if (point.status !== "complete") {
        line.appendChild(el("td", "", copy.missing));
        line.appendChild(el("td", "", copy.missing));
        line.appendChild(el("td", "", copy.missing));
      } else {
        line.appendChild(el("td", "num", num(point.router_transactions)));
        line.appendChild(el("td", "num", num(point.transaction_senders)));
        line.appendChild(el("td", "num", num(point.event_count)));
      }
      body.appendChild(line);
    });
    table.replaceChildren(head, body);
  }

  function renderGrowth() {
    const copy = t();
    const overview = state.data["overview.json"];
    const hourChange = overview.last_complete_hour.transaction_change_vs_previous_complete_hour;
    const section = document.getElementById("growth");
    if (hourChange == null) {
      section.classList.add("hidden");
      return;
    }
    section.classList.remove("hidden");
    document.getElementById("growth-copy").textContent = fill(copy.growthDay, { tx: pct(hourChange) });
  }

  function renderContracts() {
    const copy = t();
    const chain = state.data["chain_distribution.json"].chains[0];
    document.getElementById("chain-copy").textContent = fill(copy.chainOne, {
      name: chain.chain_name,
      start: dayLabel(chain.coverage_start),
      end: dayLabel(chain.coverage_end),
      tx: num(chain.router_transactions),
      senders: num(chain.transaction_senders),
      verified: num(chain.verified_contracts)
    });
    const table = document.getElementById("contract-table");
    const head = el("tr");
    [copy.colContract, copy.colChain, copy.colAddress, copy.colVersion, copy.colConfidence, copy.colTx, copy.colEvents, copy.colLinks].forEach(function (label) {
      head.appendChild(el("th", "", label));
    });
    const body = el("tbody");
    (state.data["contract_activity.json"].contracts || []).forEach(function (item) {
      const line = el("tr");
      const name = el("td");
      name.appendChild(document.createTextNode(item.contract_name || "—"));
      name.appendChild(el("div", "sub", item.included_in_metrics ? copy.included : copy.excluded));
      line.appendChild(name);
      line.appendChild(el("td", "", item.chain_name));
      const address = el("td");
      const code = el("span", "addr", short(item.contract_address));
      code.title = item.contract_address;
      address.appendChild(code);
      const copyButton = el("button", "icon-btn", copy.copy);
      copyButton.type = "button";
      copyButton.addEventListener("click", async function () {
        try {
          await navigator.clipboard.writeText(item.contract_address);
          copyButton.textContent = copy.copied;
        } catch (error) {
          copyButton.textContent = item.contract_address;
        }
      });
      address.appendChild(copyButton);
      line.appendChild(address);
      line.appendChild(el("td", "", item.contract_version || "—"));
      const confidence = el("td");
      confidence.appendChild(el("span", "badge " + (item.confidence_level || "low"), copy.confidence[item.confidence_level] || item.confidence_level));
      line.appendChild(confidence);
      line.appendChild(el("td", "num", num(item.router_transactions)));
      line.appendChild(el("td", "num", num(item.event_count)));
      const links = el("td");
      const explorer = el("a", "", copy.explorer);
      explorer.href = item.explorer_url;
      explorer.target = "_blank";
      explorer.rel = "noopener noreferrer";
      links.appendChild(explorer);
      if (item.source_urls && item.source_urls[0]) {
        links.appendChild(document.createTextNode(" · "));
        const evidence = el("a", "", copy.evidence);
        evidence.href = item.source_urls[0];
        evidence.target = "_blank";
        evidence.rel = "noopener noreferrer";
        links.appendChild(evidence);
      }
      line.appendChild(links);
      body.appendChild(line);
    });
    const thead = el("thead");
    thead.appendChild(head);
    table.replaceChildren(thead, body);
  }

  function renderHealth() {
    const copy = t();
    const health = state.data["data_health.json"];
    const overview = state.data["overview.json"];
    const level = staleness(health.last_successful_collection_at);
    const status = document.getElementById("status");
    status.className = "status " + level;
    document.getElementById("status-label").textContent = copy.status[level];
    const grid = document.getElementById("health-grid");
    const rows = [
      [copy.health.collected, when(health.last_successful_collection_at)],
      [copy.health.built, when(health.last_successful_build_at)],
      [copy.health.coverage, dayLabel(health.coverage_start) + " → " + dayLabel(health.coverage_end) + " UTC"],
      [copy.health.asof, when(overview.source_data_as_of)],
      [copy.health.chains, (health.chains || []).join(", ")],
      [copy.health.wallets, (health.wallets || []).join(", ")],
      [copy.health.contracts, num(health.verified_contracts)],
      [copy.health.method, health.methodology_version || "—"],
      [copy.health.attribution, health.attribution_version || "—"],
      [copy.health.sources, (health.sources || []).map(function (item) { return item.id; }).join(", ") || "—"],
      [copy.health.failure, health.previous_failure ? health.previous_failure.message : copy.health.none]
    ];
    grid.replaceChildren();
    rows.forEach(function (pair) {
      const block = el("div");
      block.appendChild(el("strong", "", pair[0]));
      block.appendChild(document.createTextNode(pair[1]));
      grid.appendChild(block);
    });
    const checks = document.getElementById("checks");
    checks.replaceChildren();
    (health.quality_checks || []).forEach(function (item) {
      const line = el("li", item.passed ? "" : "fail", (item.passed ? "✓ " : "✗ ") + item.detail);
      checks.appendChild(line);
    });
    document.getElementById("competition-copy").textContent = copy.competition;
  }

  function renderDownloads() {
    const root = document.getElementById("downloads");
    root.replaceChildren();
    [
      ["daily_activity.csv", "CSV"],
      ["daily_activity.json", "JSON"],
      ["overview.json", "Overview"],
      ["manifest.json", "Manifest"]
    ].forEach(function (item) {
      const link = el("a", "btn", item[1]);
      link.href = "data/" + item[0];
      link.setAttribute("download", item[0]);
      root.appendChild(link);
    });
  }

  function render() {
    if (!state.data) return;
    renderMetrics();
    renderRanges();
    renderChart();
    renderTable();
    renderGrowth();
    renderContracts();
    renderHealth();
    renderDownloads();
  }

  document.getElementById("lang-en").addEventListener("click", function () { setLang("en"); });
  document.getElementById("lang-zh").addEventListener("click", function () { setLang("zh"); });
  window.addEventListener("resize", function () { if (state.chart) state.chart.resize(); });
  setLang(state.lang);
  load().catch(function () {
    const node = document.getElementById("data-error");
    node.classList.remove("hidden");
    node.textContent = TEXT[state.lang].loadError;
  });
})();
