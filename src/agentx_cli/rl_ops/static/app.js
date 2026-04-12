const state = {
  activeView: "dashboard",
  overview: null,
  replay: null,
  episodes: null,
  datasets: null,
  runs: null,
  ingestion: null,
  admin: null,
  jobs: null,
  replayQuery: "",
  replayBucket: "all",
  runningPoller: null,
  backgroundPoller: null,
};

const content = document.querySelector("#content");
const inspectorTitle = document.querySelector("#inspector-title");
const inspectorBody = document.querySelector("#inspector-body");
const contextStrip = document.querySelector("#context-strip");
const refreshButton = document.querySelector("#refresh-button");

const viewConfig = {
  dashboard: {
    title: "Dashboard",
    subtitle: "Visao operacional do pipeline de planning, qualidade do replay e execucao dos jobs offline.",
  },
  ingestion: {
    title: "Ingestao",
    subtitle: "Fluxo bruto da aplicacao atual: planning turns, execution events, feedback events e materializacao do replay.",
  },
  replay: {
    title: "Replay Buffer",
    subtitle: "Exploracao tecnica das transicoes, buckets de prioridade, sinais de feedback e linhagem por item.",
  },
  episodes: {
    title: "Episodes",
    subtitle: "Rodadas completas por conversa, do primeiro passo ao fechamento operacional observado no planner.",
  },
  runs: {
    title: "Planning Runs",
    subtitle: "Conversas tratadas como runs operacionais, com linha do tempo, aceita/rejeita e valor medio das acoes.",
  },
  datasets: {
    title: "Datasets",
    subtitle: "Bundles curados, corpora de treino e targets formatados para preparar a policy barata.",
  },
  evaluation: {
    title: "Avaliacao",
    subtitle: "Prontidao do pipeline para avaliacao comparativa: cobertura dos targets, corpora e sinais de feedback.",
  },
  admin: {
    title: "Admin",
    subtitle: "Roots monitorados, banco atual, artefatos ativos e fila de jobs da aplicacao web.",
  },
};

document.querySelectorAll(".nav-link").forEach((button) => {
  button.addEventListener("click", async () => {
    document.querySelectorAll(".nav-link").forEach((item) => item.classList.remove("active"));
    button.classList.add("active");
    state.activeView = button.dataset.view;
    await render();
  });
});

refreshButton.addEventListener("click", async () => {
  await loadData(true);
  await render();
});

async function fetchJson(url) {
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`${url} -> ${response.status}`);
  }
  return response.json();
}

async function postJson(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload ?? {}),
  });
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `${url} -> ${response.status}`);
  }
  return response.json();
}

async function loadData(force = false) {
  if (
    !force &&
    state.overview &&
    state.replay &&
    state.episodes &&
    state.datasets &&
    state.runs &&
    state.ingestion &&
    state.admin &&
    state.jobs
  ) {
    return;
  }
  const [overview, replay, episodes, datasets, runs, ingestion, admin, jobs] = await Promise.all([
    fetchJson("/api/overview"),
    fetchJson("/api/replay-buffer?limit=80"),
    fetchJson("/api/episodes?limit=40"),
    fetchJson("/api/datasets"),
    fetchJson("/api/runs?limit=40"),
    fetchJson("/api/ingestion?limit=80"),
    fetchJson("/api/admin"),
    fetchJson("/api/jobs"),
  ]);
  state.overview = overview;
  state.replay = replay;
  state.episodes = episodes;
  state.datasets = datasets;
  state.runs = runs;
  state.ingestion = ingestion;
  state.admin = admin;
  state.jobs = jobs;
  renderContextStrip();
  updatePolling();
}

function updatePolling() {
  const hasRunningJobs = (state.jobs?.jobs ?? []).some((job) => job.status === "queued" || job.status === "running");
  if (hasRunningJobs && !state.runningPoller) {
    state.runningPoller = window.setInterval(async () => {
      state.jobs = await fetchJson("/api/jobs");
      state.datasets = await fetchJson("/api/datasets");
      state.episodes = await fetchJson("/api/episodes?limit=40");
      state.overview = await fetchJson("/api/overview");
      state.admin = await fetchJson("/api/admin");
      renderContextStrip();
      if (state.activeView === "dashboard" || state.activeView === "datasets" || state.activeView === "admin" || state.activeView === "episodes") {
        await render();
      }
      updatePolling();
    }, 2500);
  }
  if (!hasRunningJobs && state.runningPoller) {
    window.clearInterval(state.runningPoller);
    state.runningPoller = null;
  }
  if (!state.backgroundPoller) {
    state.backgroundPoller = window.setInterval(async () => {
      try {
        await loadData(true);
        if (["dashboard", "ingestion", "replay", "episodes", "runs", "admin"].includes(state.activeView)) {
          await render();
        }
      } catch (_error) {
        // Ignore transient refresh errors.
      }
    }, 5000);
  }
}

function renderContextStrip() {
  const latestArtifacts = state.overview?.latest_artifacts ?? [];
  const runningJobs = (state.jobs?.jobs ?? []).filter((job) => job.status === "queued" || job.status === "running").length;
  const cards = [
    { label: "DB", value: state.admin?.db_exists ? "connected" : "missing" },
    { label: "Replay", value: state.replay?.stats?.total_items ?? 0 },
    { label: "Episodes", value: state.episodes?.episodes?.length ?? 0 },
    { label: "Runs", value: state.runs?.runs?.length ?? 0 },
    { label: "Jobs", value: runningJobs ? `${runningJobs} running` : "idle" },
  ];
  latestArtifacts.forEach((artifact) => {
    cards.push({ label: artifact.kind, value: artifact.version || "latest" });
  });
  contextStrip.innerHTML = cards
    .map((item) => `<span class="chip"><span>${escapeHtml(item.label)}</span><strong>${escapeHtml(String(item.value))}</strong></span>`)
    .join("");
}

async function render() {
  const view = viewConfig[state.activeView];
  const sections = [`
    <div class="view-header">
      <div>
        <p class="eyebrow">RL Ops Cockpit</p>
        <h2 class="view-title">${escapeHtml(view.title)}</h2>
        <p class="view-subtitle">${escapeHtml(view.subtitle)}</p>
      </div>
    </div>
  `];

  if (state.activeView === "dashboard") {
    sections.push(renderDashboard());
  } else if (state.activeView === "ingestion") {
    sections.push(renderIngestion());
  } else if (state.activeView === "replay") {
    sections.push(renderReplay());
  } else if (state.activeView === "episodes") {
    sections.push(renderEpisodes());
  } else if (state.activeView === "runs") {
    sections.push(renderRuns());
  } else if (state.activeView === "datasets") {
    sections.push(renderDatasets());
  } else if (state.activeView === "evaluation") {
    sections.push(renderEvaluation());
  } else if (state.activeView === "admin") {
    sections.push(renderAdmin());
  }
  content.innerHTML = sections.join("");
  bindInteractiveRows();
}

function renderDashboard() {
  const cards = state.overview?.status_cards ?? [];
  const recent = state.overview?.recent_events ?? [];
  const alerts = state.overview?.alerts ?? [];
  return `
    <div class="grid cards-6">
      ${cards.map((card) => `
        <article class="panel metric-card">
          <div class="metric-label">${escapeHtml(card.label)}</div>
          <div class="metric-value">${escapeHtml(String(card.value))}</div>
          <div class="metric-hint">${escapeHtml(card.hint || "")}</div>
        </article>
      `).join("")}
    </div>
    <div class="section-spacer"></div>
    <div class="grid cards-3">
      ${renderDistributionPanel("Replay Buckets", state.overview?.bucket_distribution ?? [])}
      ${renderDistributionPanel("Feedback Signals", state.overview?.feedback_distribution ?? [])}
      ${renderJobPanel()}
    </div>
    <div class="section-spacer"></div>
    <div class="grid cards-2">
      <section class="panel">
        <div class="panel-head">
          <h3 class="panel-title">Operational alerts</h3>
          <p>Sinais para orientar a proxima acao no pipeline.</p>
        </div>
        <div class="panel-body">
          ${alerts.length ? `
            <div class="alert-list">
              ${alerts.map((alert) => `
                <div class="alert ${escapeAttr(alert.level || "info")}">
                  <span class="tag">${escapeHtml(alert.level || "info")}</span>
                  <div>${escapeHtml(alert.message)}</div>
                </div>
              `).join("")}
            </div>
          ` : renderEmptyInline("Sem alertas importantes agora.")}
        </div>
      </section>
      ${renderActionConsole()}
    </div>
    <div class="section-spacer"></div>
    <section class="panel">
      <div class="panel-head">
        <h3 class="panel-title">Recent events</h3>
        <p>Ultimos eventos da pipeline, uteis para validar movimento recente do planner.</p>
      </div>
      <div class="panel-body table-wrap">
        ${recent.length ? `
          <table>
            <thead>
              <tr><th>Type</th><th>Conversation</th><th>Turn</th><th>Reward</th><th>Created</th></tr>
            </thead>
            <tbody>
              ${recent.map((item) => `
                <tr>
                  <td><span class="tag">${escapeHtml(item.event_type)}</span></td>
                  <td class="mono">${shortId(item.conversation_id)}</td>
                  <td>${escapeHtml(String(item.chat_turn_id))}</td>
                  <td>${item.reward == null ? "—" : escapeHtml(String(item.reward))}</td>
                  <td>${escapeHtml(item.created_at || "")}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        ` : renderEmptyInline()}
      </div>
    </section>
  `;
}

function renderIngestion() {
  const counts = state.ingestion?.counts ?? [];
  const events = state.ingestion?.events ?? [];
  return `
    <div class="grid cards-4">
      ${counts.map((item) => `
        <article class="panel metric-card compact">
          <div class="metric-label">${escapeHtml(item.key)}</div>
          <div class="metric-value">${escapeHtml(String(item.count))}</div>
        </article>
      `).join("")}
    </div>
    <div class="section-spacer"></div>
    <section class="panel">
      <div class="panel-head">
        <h3 class="panel-title">Recent ingestion timeline</h3>
        <p>Eventos brutos desta aplicacao antes e durante a materializacao do replay buffer.</p>
      </div>
      <div class="panel-body table-wrap">
        ${events.length ? `
          <table>
            <thead>
              <tr><th>Kind</th><th>Conversation</th><th>Turn</th><th>Message</th><th>Summary</th><th>Created</th></tr>
            </thead>
            <tbody>
              ${events.map((item) => `
                <tr>
                  <td><span class="tag">${escapeHtml(item.event_kind)}</span></td>
                  <td class="mono">${shortId(item.conversation_id)}</td>
                  <td>${escapeHtml(String(item.chat_turn_id))}</td>
                  <td>${escapeHtml(String(item.chat_message_index))}</td>
                  <td>${escapeHtml(item.summary)}</td>
                  <td>${escapeHtml(item.created_at || "")}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        ` : renderEmptyInline()}
      </div>
    </section>
  `;
}

function renderReplay() {
  const stats = state.replay?.stats ?? {};
  const quality = state.replay?.quality ?? [];
  const transitions = filterReplayTransitions(state.replay?.transitions ?? []);
  const buckets = ["all", ...Object.keys(stats.by_bucket ?? {})];
  return `
    <div class="grid cards-3">
      <section class="panel">
        <div class="panel-head"><h3 class="panel-title">Overview</h3></div>
        <div class="panel-body detail-list">
          ${detailItems([
            ["total items", stats.total_items ?? 0],
            ["avg reward", stats.avg_reward ?? 0],
            ["max priority", stats.max_priority ?? 0],
            ["min priority", stats.min_priority ?? 0],
          ])}
        </div>
      </section>
      ${renderDistributionPanel("Buckets", distributionToList(stats.by_bucket))}
      <section class="panel">
        <div class="panel-head"><h3 class="panel-title">Quality</h3></div>
        <div class="panel-body detail-list">
          ${quality.map((item) => `<div class="detail-item"><div class="detail-label">${escapeHtml(item.label)}</div><div>${escapeHtml(String(item.value))}</div></div>`).join("")}
        </div>
      </section>
    </div>
    <div class="section-spacer"></div>
    <section class="panel">
      <div class="panel-head">
        <h3 class="panel-title">Transitions</h3>
        <p>Filtre por bucket ou busque por intencao/acao. Clique na linha para abrir a linhagem completa.</p>
      </div>
      <div class="panel-body">
        <div class="toolbar">
          <input class="text-input" id="replay-query" placeholder="Buscar intent ou action" value="${escapeAttr(state.replayQuery)}" />
          <select class="text-input" id="replay-bucket-filter">
            ${buckets.map((bucket) => `<option value="${escapeAttr(bucket)}" ${bucket === state.replayBucket ? "selected" : ""}>${escapeHtml(bucket)}</option>`).join("")}
          </select>
        </div>
        <div class="table-wrap">
          ${transitions.length ? `
            <table>
              <thead>
                <tr>
                  <th>Replay</th><th>Intent</th><th>Action</th><th>Reward</th><th>Priority</th><th>Bucket</th><th>Feedback</th>
                </tr>
              </thead>
              <tbody>
                ${transitions.map((item) => `
                  <tr data-transition-id="${escapeAttr(item.replay_id)}">
                    <td class="mono">${shortId(item.replay_id)}</td>
                    <td>${escapeHtml(item.intent_inference_at_t)}</td>
                    <td class="mono">${escapeHtml(item.action)}</td>
                    <td>${escapeHtml(String(item.reward_t))}</td>
                    <td>${escapeHtml(String(item.priority))}</td>
                    <td><span class="tag">${escapeHtml(item.priority_bucket)}</span></td>
                    <td>${escapeHtml(item.feedback_kind || "(none)")}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          ` : renderEmptyInline("Nenhuma transicao combina com os filtros atuais.")}
        </div>
      </div>
    </section>
  `;
}

function renderRuns() {
  const runs = state.runs?.runs ?? [];
  return `
    <section class="panel">
      <div class="panel-head">
        <h3 class="panel-title">Conversation runs</h3>
        <p>Cada conversa vira um run operacional. Clique para inspecionar timeline e sinais de aceitacao.</p>
      </div>
      <div class="panel-body table-wrap">
        ${runs.length ? `
          <table>
            <thead>
              <tr>
                <th>Conversation</th><th>Last turn</th><th>Latest intent</th><th>Planning turns</th><th>Executions</th><th>Accept rate</th><th>Avg value</th>
              </tr>
            </thead>
            <tbody>
              ${runs.map((item) => `
                <tr data-run-id="${escapeAttr(item.conversation_id)}">
                  <td class="mono">${shortId(item.conversation_id)}</td>
                  <td>${escapeHtml(String(item.last_turn))}</td>
                  <td>${escapeHtml(item.latest_intent)}</td>
                  <td>${escapeHtml(String(item.planning_turns))}</td>
                  <td>${escapeHtml(String(item.execution_events))}</td>
                  <td>${item.accept_rate == null ? "—" : escapeHtml(String(item.accept_rate))}</td>
                  <td>${escapeHtml(String(item.avg_value))}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        ` : renderEmptyInline()}
      </div>
    </section>
  `;
}

function renderEpisodes() {
  const episodes = state.episodes?.episodes ?? [];
  return `
    <section class="panel">
      <div class="panel-head">
        <h3 class="panel-title">Episodes</h3>
        <p>Cada episodio representa a jornada completa de uma conversa, com inicio, fim, reward acumulada e estado terminal.</p>
      </div>
      <div class="panel-body table-wrap">
        ${episodes.length ? `
          <table>
            <thead>
              <tr>
                <th>Conversation</th><th>Started</th><th>Ended</th><th>Turns</th><th>Reward</th><th>Feedback</th><th>Terminal</th><th>Latest intent</th>
              </tr>
            </thead>
            <tbody>
              ${episodes.map((item) => `
                <tr data-episode-id="${escapeAttr(item.conversation_id)}">
                  <td class="mono">${shortId(item.conversation_id)}</td>
                  <td>${escapeHtml(item.started_at || "—")}</td>
                  <td>${escapeHtml(item.ended_at || "—")}</td>
                  <td>${escapeHtml(String(item.turn_count))}</td>
                  <td>${escapeHtml(String(item.reward_total))}</td>
                  <td>${escapeHtml(`${item.accepts}/${item.rejects}`)}</td>
                  <td><span class="tag">${escapeHtml(item.terminal_reason)}</span></td>
                  <td>${escapeHtml(item.latest_intent)}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        ` : renderEmptyInline()}
      </div>
    </section>
  `;
}

function renderDatasets() {
  const datasets = state.datasets ?? { bundles: [], corpora: [], targets: [] };
  return `
    <div class="grid cards-2">
      ${renderActionConsole()}
      ${renderJobPanel()}
    </div>
    <div class="section-spacer"></div>
    <div class="grid cards-3">
      ${renderArtifactPanel("Curated Bundles", datasets.bundles, "bundle")}
      ${renderArtifactPanel("Training Corpora", datasets.corpora, "corpus")}
      ${renderArtifactPanel("Formatted Targets", datasets.targets, "targets")}
    </div>
  `;
}

function renderEvaluation() {
  const datasets = state.datasets ?? { bundles: [], corpora: [], targets: [] };
  const targetTasks = new Set();
  (datasets.targets ?? []).forEach((item) => (item.tasks ?? []).forEach((task) => targetTasks.add(task)));
  return `
    <div class="grid cards-3">
      <article class="panel metric-card">
        <div class="metric-label">Bundles</div>
        <div class="metric-value">${escapeHtml(String((datasets.bundles ?? []).length))}</div>
        <div class="metric-hint">curated versions</div>
      </article>
      <article class="panel metric-card">
        <div class="metric-label">Corpora</div>
        <div class="metric-value">${escapeHtml(String((datasets.corpora ?? []).length))}</div>
        <div class="metric-hint">train / validation sets</div>
      </article>
      <article class="panel metric-card">
        <div class="metric-label">Target tasks</div>
        <div class="metric-value">${escapeHtml(String(targetTasks.size))}</div>
        <div class="metric-hint">formatted policy targets</div>
      </article>
    </div>
    <div class="section-spacer"></div>
    <section class="panel">
      <div class="panel-head">
        <h3 class="panel-title">Evaluation readiness</h3>
        <p>Leitura operacional do que ja existe para uma comparacao de politicas ou datasets.</p>
      </div>
      <div class="panel-body detail-list">
        ${detailItems([
          ["latest bundle", datasets.bundles?.[0]?.version || "n/a"],
          ["latest corpus", datasets.corpora?.[0]?.version || "n/a"],
          ["latest targets", datasets.targets?.[0]?.version || "n/a"],
          ["explicit feedback signals", (state.overview?.feedback_distribution ?? []).map((item) => `${item.key}:${item.count}`).join(", ") || "n/a"],
        ])}
      </div>
    </section>
  `;
}

function renderAdmin() {
  const jobs = state.jobs?.jobs ?? [];
  return `
    <div class="grid cards-2">
      <section class="panel">
        <div class="panel-head">
          <h3 class="panel-title">Runtime configuration</h3>
        </div>
        <div class="panel-body detail-list">
          ${detailItems([
            ["db path", state.admin?.db_path || "n/a"],
            ["db exists", state.admin?.db_exists ? "yes" : "no"],
            ["artifact root", state.admin?.artifact_root || "n/a"],
            ["scan roots", (state.admin?.scan_roots ?? []).join(", ") || "n/a"],
          ])}
        </div>
      </section>
      <section class="panel">
        <div class="panel-head">
          <h3 class="panel-title">Artifact counts</h3>
        </div>
        <div class="panel-body detail-list">
          ${detailItems([
            ["bundles", state.admin?.artifact_counts?.bundles ?? 0],
            ["corpora", state.admin?.artifact_counts?.corpora ?? 0],
            ["targets", state.admin?.artifact_counts?.targets ?? 0],
            ["jobs tracked", jobs.length],
          ])}
        </div>
      </section>
    </div>
    <div class="section-spacer"></div>
    <section class="panel">
      <div class="panel-head">
        <h3 class="panel-title">Buffer reset</h3>
        <p>Limpa o buffer de planning inteiro, incluindo planning turns, execution events, feedback events e replay buffer.</p>
      </div>
      <div class="panel-body">
        <div class="toolbar">
          <button class="primary-button danger-button" id="clear-buffer-button">Clear planner buffer</button>
          <span class="muted">Use isso apenas para remover trajetorias de teste durante o desenvolvimento.</span>
        </div>
      </div>
    </section>
    <div class="section-spacer"></div>
    ${renderJobPanel()}
  `;
}

function renderActionConsole() {
  return `
    <section class="panel">
      <div class="panel-head">
        <h3 class="panel-title">Operation Console</h3>
        <p>Dispara os jobs principais do pipeline sem sair do cockpit.</p>
      </div>
      <div class="panel-body">
        <div class="stack">
          <form class="job-form" data-job-form="curate">
            <div class="form-head">
              <strong>Curate bundle</strong>
              <span class="mono">bundles/</span>
            </div>
            <div class="form-grid">
              <label><span>Strategy</span><select class="text-input" name="strategy"><option value="diverse">diverse</option><option value="priority">priority</option></select></label>
              <label><span>Batch size</span><input class="text-input" type="number" name="batch_size" value="256" min="1" /></label>
              <label><span>Min priority</span><input class="text-input" type="number" step="0.01" name="min_priority" value="0" min="0" /></label>
            </div>
            <div class="button-row">
              <button class="primary-button" type="submit">Run curate</button>
            </div>
          </form>
          <form class="job-form" data-job-form="build">
            <div class="form-head">
              <strong>Build corpus</strong>
              <span class="mono">corpora/</span>
            </div>
            <div class="form-grid">
              <label><span>Strategy</span><select class="text-input" name="strategy"><option value="diverse">diverse</option><option value="priority">priority</option></select></label>
              <label><span>Validation ratio</span><input class="text-input" type="number" name="validation_ratio" step="0.05" value="0.2" min="0" max="0.9" /></label>
              <label><span>Max items</span><input class="text-input" type="number" name="max_items" placeholder="optional" min="1" /></label>
            </div>
            <div class="button-row">
              <button class="primary-button" type="submit">Run build</button>
            </div>
          </form>
          <form class="job-form" data-job-form="format">
            <div class="form-head">
              <strong>Format targets</strong>
              <span class="mono">targets/</span>
            </div>
            <div class="form-grid">
              <label class="wide"><span>Tasks (comma separated)</span><input class="text-input" type="text" name="tasks" placeholder="next_step, accept_reject, action_ranking" /></label>
            </div>
            <div class="button-row">
              <button class="primary-button" type="submit">Run format</button>
            </div>
          </form>
        </div>
      </div>
    </section>
  `;
}

function renderJobPanel() {
  const jobs = state.jobs?.jobs ?? [];
  return `
    <section class="panel">
      <div class="panel-head">
        <h3 class="panel-title">Jobs</h3>
        <p>Fila local do cockpit para curate, build e format.</p>
      </div>
      <div class="panel-body">
        ${jobs.length ? `
          <div class="list">
            ${jobs.slice(0, 10).map((job) => `
              <button class="mini-button row" data-job-id="${escapeAttr(job.job_id)}">
                <span class="row-main">
                  <span class="tag ${escapeAttr(job.status || "idle")}">${escapeHtml(job.status || "unknown")}</span>
                  <span>${escapeHtml(job.job_kind)}</span>
                </span>
                <span class="mono">${escapeHtml(job.finished_at || job.started_at || job.created_at || "")}</span>
              </button>
            `).join("")}
          </div>
        ` : renderEmptyInline("Nenhum job disparado ainda.")}
      </div>
    </section>
  `;
}

function renderArtifactPanel(title, items, kind) {
  return `
    <section class="panel">
      <div class="panel-head">
        <h3 class="panel-title">${escapeHtml(title)}</h3>
      </div>
      <div class="panel-body">
        ${items.length ? `
          <div class="list">
            ${items.slice(0, 10).map((item) => `
              <button class="mini-button row" data-artifact-kind="${escapeAttr(kind)}" data-artifact-path="${escapeAttr(item.path)}">
                <span class="row-main">
                  <span class="status version">${escapeHtml(item.version || kind)}</span>
                  <span>${escapeHtml(item.path)}</span>
                </span>
                <span class="mono">${escapeHtml(item.created_at || "")}</span>
              </button>
            `).join("")}
          </div>
        ` : renderEmptyInline()}
      </div>
    </section>
  `;
}

function renderDistributionPanel(title, items) {
  const normalized = Array.isArray(items) ? items : [];
  const max = Math.max(...normalized.map((item) => Number(item.count || 0)), 1);
  return `
    <section class="panel">
      <div class="panel-head">
        <h3 class="panel-title">${escapeHtml(title)}</h3>
      </div>
      <div class="panel-body">
        ${normalized.length ? `
          <div class="bar-list">
            ${normalized.map((item) => `
              <div class="bar-row">
                <span>${escapeHtml(item.key)}</span>
                <div class="bar-track"><div class="bar-fill" style="width:${(Number(item.count || 0) / max) * 100}%"></div></div>
                <span class="mono">${escapeHtml(String(item.count))}</span>
              </div>
            `).join("")}
          </div>
        ` : renderEmptyInline()}
      </div>
    </section>
  `;
}

function bindInteractiveRows() {
  document.querySelectorAll("[data-transition-id]").forEach((row) => {
    row.addEventListener("click", async () => {
      const replayId = row.dataset.transitionId;
      const detail = await fetchJson(`/api/replay-buffer/${encodeURIComponent(replayId)}`);
      renderTransitionInspector(detail);
    });
  });
  document.querySelectorAll("[data-run-id]").forEach((row) => {
    row.addEventListener("click", async () => {
      const runId = row.dataset.runId;
      const detail = await fetchJson(`/api/runs/${encodeURIComponent(runId)}`);
      renderRunInspector(detail);
    });
  });
  document.querySelectorAll("[data-episode-id]").forEach((row) => {
    row.addEventListener("click", async () => {
      const episodeId = row.dataset.episodeId;
      const detail = await fetchJson(`/api/episodes/${encodeURIComponent(episodeId)}`);
      renderEpisodeInspector(detail);
    });
  });
  document.querySelectorAll("[data-artifact-path]").forEach((row) => {
    row.addEventListener("click", async () => {
      const path = row.dataset.artifactPath;
      const detail = await fetchJson(`/api/artifacts/detail?path=${encodeURIComponent(path)}`);
      renderArtifactInspector(detail);
    });
  });
  document.querySelectorAll("[data-job-id]").forEach((row) => {
    row.addEventListener("click", async () => {
      const jobId = row.dataset.jobId;
      const detail = await fetchJson(`/api/jobs/${encodeURIComponent(jobId)}`);
      renderJobInspector(detail);
    });
  });
  document.querySelectorAll("[data-job-form]").forEach((form) => {
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const kind = form.dataset.jobForm;
      const formData = new FormData(form);
      const payload = Object.fromEntries(formData.entries());
      try {
        const job = await postJson(`/api/jobs/${kind}`, payload);
        state.jobs = await fetchJson("/api/jobs");
        state.datasets = await fetchJson("/api/datasets");
        state.overview = await fetchJson("/api/overview");
        renderContextStrip();
        updatePolling();
        await render();
        renderJobInspector(job);
      } catch (error) {
        renderErrorInspector(String(error));
      }
    });
  });
  const clearBufferButton = document.querySelector("#clear-buffer-button");
  if (clearBufferButton) {
    clearBufferButton.addEventListener("click", async () => {
      const confirmation = window.prompt("Type CLEAR to remove all planning telemetry and replay items.");
      if (confirmation !== "CLEAR") {
        return;
      }
      try {
        const result = await postJson("/api/admin/clear-buffer", { confirm: "CLEAR" });
        await loadData(true);
        await render();
        inspectorTitle.textContent = "Planner buffer cleared";
        inspectorBody.innerHTML = `<pre class="mono">${escapeHtml(JSON.stringify(result, null, 2))}</pre>`;
      } catch (error) {
        renderErrorInspector(String(error));
      }
    });
  }
  const replayQueryInput = document.querySelector("#replay-query");
  if (replayQueryInput) {
    replayQueryInput.addEventListener("input", async (event) => {
      state.replayQuery = event.target.value;
      await render();
    });
  }
  const replayBucketInput = document.querySelector("#replay-bucket-filter");
  if (replayBucketInput) {
    replayBucketInput.addEventListener("change", async (event) => {
      state.replayBucket = event.target.value;
      await render();
    });
  }
}

function filterReplayTransitions(items) {
  const query = state.replayQuery.trim().toLowerCase();
  return items.filter((item) => {
    if (state.replayBucket !== "all" && item.priority_bucket !== state.replayBucket) {
      return false;
    }
    if (!query) {
      return true;
    }
    const haystack = `${item.intent_inference_at_t} ${item.action} ${item.feedback_kind || ""}`.toLowerCase();
    return haystack.includes(query);
  });
}

function renderTransitionInspector(detail) {
  inspectorTitle.textContent = `Replay ${shortId(detail.replay_id)}`;
  inspectorBody.innerHTML = `
    <div class="detail-list">
      ${detailItems([
        ["conversation", detail.conversation_id],
        ["turn", detail.chat_turn_id],
        ["message index", detail.chat_message_index],
        ["bucket", detail.priority_bucket],
        ["feedback", detail.feedback_kind || "(none)"],
        ["reward", detail.reward_t],
        ["priority", detail.priority],
      ])}
      <div class="detail-item">
        <div class="detail-label">intent</div>
        <div>${escapeHtml(detail.intent_inference_at_t)}</div>
      </div>
      <div class="detail-item">
        <div class="detail-label">action</div>
        <pre class="mono">${escapeHtml(JSON.stringify(detail.action_t, null, 2))}</pre>
      </div>
      <div class="detail-item">
        <div class="detail-label">planning turn</div>
        <pre class="mono">${escapeHtml(JSON.stringify(detail.planning_turn, null, 2))}</pre>
      </div>
      <div class="detail-item">
        <div class="detail-label">execution event</div>
        <pre class="mono">${escapeHtml(JSON.stringify(detail.execution_event, null, 2))}</pre>
      </div>
      <div class="detail-item">
        <div class="detail-label">feedback event</div>
        <pre class="mono">${escapeHtml(JSON.stringify(detail.feedback_event, null, 2))}</pre>
      </div>
    </div>
  `;
}

function renderRunInspector(run) {
  inspectorTitle.textContent = `Run ${shortId(run.conversation_id)}`;
  inspectorBody.innerHTML = `
    <div class="detail-list">
      ${detailItems([
        ["planning turns", run.planning_turns],
        ["execution events", run.execution_events],
        ["accepts", run.accepts],
        ["rejects", run.rejects],
        ["accept rate", run.accept_rate ?? "—"],
        ["avg value", run.avg_value],
      ])}
      <div class="detail-item">
        <div class="detail-label">latest intent</div>
        <div>${escapeHtml(run.latest_intent)}</div>
      </div>
      <div class="detail-item">
        <div class="detail-label">timeline</div>
        <div class="timeline">
          ${(run.timeline ?? []).map((item) => `
            <div class="timeline-item">
              <div class="timeline-meta">
                <span class="tag">${escapeHtml(item.event_kind)}</span>
                <span class="mono">t${escapeHtml(String(item.chat_turn_id))}:${escapeHtml(String(item.chat_message_index))}</span>
              </div>
              <pre class="mono">${escapeHtml(JSON.stringify(item.payload, null, 2))}</pre>
            </div>
          `).join("")}
        </div>
      </div>
    </div>
  `;
}

function renderEpisodeInspector(episode) {
  inspectorTitle.textContent = `Episode ${shortId(episode.conversation_id)}`;
  inspectorBody.innerHTML = `
    <div class="detail-list">
      ${detailItems([
        ["started", episode.started_at || "—"],
        ["ended", episode.ended_at || "—"],
        ["turns", episode.last_turn],
        ["planning turns", episode.planning_turns],
        ["execution events", episode.execution_events],
        ["feedback events", episode.feedback_events],
        ["reward total", episode.reward_total],
        ["terminal", episode.terminal_reason],
      ])}
      <div class="detail-item">
        <div class="detail-label">latest intent</div>
        <div>${escapeHtml(episode.latest_intent)}</div>
      </div>
      <div class="detail-item">
        <div class="detail-label">timeline</div>
        <div class="timeline">
          ${(episode.timeline ?? []).map((item) => `
            <div class="timeline-item">
              <div class="timeline-meta">
                <span class="tag">${escapeHtml(item.event_kind)}</span>
                <span class="mono">t${escapeHtml(String(item.chat_turn_id))}:${escapeHtml(String(item.chat_message_index))}</span>
              </div>
              <pre class="mono">${escapeHtml(JSON.stringify(item.payload, null, 2))}</pre>
            </div>
          `).join("")}
        </div>
      </div>
    </div>
  `;
}

function renderArtifactInspector(detail) {
  inspectorTitle.textContent = `Artifact ${shortId(detail.path)}`;
  inspectorBody.innerHTML = `
    <div class="detail-list">
      ${detailItems([
        ["path", detail.path],
        ["manifest", detail.manifest_path || "none"],
        ["files", (detail.files ?? []).length],
      ])}
      <div class="detail-item">
        <div class="detail-label">manifest</div>
        <pre class="mono">${escapeHtml(JSON.stringify(detail.manifest, null, 2))}</pre>
      </div>
      <div class="detail-item">
        <div class="detail-label">files</div>
        <div class="timeline">
          ${(detail.files ?? []).map((item) => `
            <div class="timeline-item">
              <div class="timeline-meta">
                <span class="tag">${escapeHtml(item.kind)}</span>
                <span>${escapeHtml(item.name)}</span>
              </div>
              ${item.preview ? `<pre class="mono">${escapeHtml(item.preview)}</pre>` : `<div class="muted mono">${escapeHtml(item.path)}</div>`}
            </div>
          `).join("")}
        </div>
      </div>
    </div>
  `;
}

function renderJobInspector(job) {
  inspectorTitle.textContent = `Job ${job.job_kind}`;
  inspectorBody.innerHTML = `
    <div class="detail-list">
      ${detailItems([
        ["job id", job.job_id],
        ["status", job.status],
        ["created", job.created_at || "—"],
        ["started", job.started_at || "—"],
        ["finished", job.finished_at || "—"],
      ])}
      <div class="detail-item">
        <div class="detail-label">payload</div>
        <pre class="mono">${escapeHtml(JSON.stringify(job.payload || {}, null, 2))}</pre>
      </div>
      <div class="detail-item">
        <div class="detail-label">result</div>
        <pre class="mono">${escapeHtml(JSON.stringify(job.result || {}, null, 2))}</pre>
      </div>
      ${job.error ? `
        <div class="detail-item">
          <div class="detail-label">error</div>
          <pre class="mono">${escapeHtml(job.error)}</pre>
        </div>
      ` : ""}
    </div>
  `;
}

function renderErrorInspector(errorText) {
  inspectorTitle.textContent = "Operation error";
  inspectorBody.innerHTML = `<pre class="mono">${escapeHtml(errorText)}</pre>`;
}

function renderEmptyInline(message = "This section is wired, but there is nothing to show yet.") {
  return `<div class="empty-state"><h3>No records</h3><p>${escapeHtml(message)}</p></div>`;
}

function detailItems(items) {
  return items.map(([label, value]) => `
    <div class="detail-item">
      <div class="detail-label">${escapeHtml(String(label))}</div>
      <div>${escapeHtml(String(value))}</div>
    </div>
  `).join("");
}

function distributionToList(distributionMap = {}) {
  return Object.entries(distributionMap ?? {}).map(([key, count]) => ({ key, count }));
}

function shortId(value) {
  return value ? `${String(value).slice(0, 8)}…` : "—";
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function escapeAttr(value) {
  return escapeHtml(value).replaceAll("'", "&#39;");
}

await loadData(true);
await render();
