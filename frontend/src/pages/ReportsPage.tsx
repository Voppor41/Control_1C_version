import { useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api, type ReportKind, type ReportQuery } from "../api/client";
import type { OutdatedReport, UpdateBrief, UpdatedClientsReport, UpdatesReport } from "../api/types";
import { formatDate } from "../lib/format";
import { useSubmit } from "../lib/hooks";
import { Banner, Button, EmptyState, Field, PageHeader, Segmented, StatusPill, TextInput } from "../ui/ui";

const REPORT_TIMEZONE = "Europe/Moscow";
const REPORT_DATE_TIME = new Intl.DateTimeFormat("ru-RU", {
  timeZone: REPORT_TIMEZONE,
  dateStyle: "short",
  timeStyle: "short",
});

function currentMonth() {
  const parts = new Intl.DateTimeFormat("ru-RU", {
    timeZone: REPORT_TIMEZONE, year: "numeric", month: "2-digit",
  }).formatToParts(new Date());
  const year = parts.find((part) => part.type === "year")!.value;
  const month = parts.find((part) => part.type === "month")!.value;
  const lastDay = new Date(Date.UTC(Number(year), Number(month), 0)).getUTCDate();
  return { date_from: `${year}-${month}-01`, date_to: `${year}-${month}-${lastDay}` };
}

function periodLabel(from?: string, to?: string) {
  if (from && to) return `С ${formatDate(from)} по ${formatDate(to)}`;
  if (from) return `С ${formatDate(from)}`;
  if (to) return `По ${formatDate(to)}`;
  return "За всё время";
}

const REPORTS: { value: ReportKind; label: string }[] = [
  { value: "updates", label: "План и факт" },
  { value: "updated-clients", label: "Обновлённые организации" },
  { value: "outdated-clients", label: "Устаревшие базы" },
];

export function ReportsPage() {
  const [active, setActive] = useState<ReportKind>("updates");
  return (
    <>
      <PageHeader kicker="Руководителю" title="Отчёты" />
      <Segmented label="Отчёт" value={active} onChange={setActive} options={REPORTS} />
      <div hidden={active !== "updates"}>
        <ReportPanel kind="updates" load={api.reportUpdates}>
          {(report) => <PlanAndActual report={report} />}
        </ReportPanel>
      </div>
      <div hidden={active !== "updated-clients"}>
        <ReportPanel kind="updated-clients" load={api.reportUpdatedClients}>
          {(report) => <UpdatedOrganizations report={report} />}
        </ReportPanel>
      </div>
      <div hidden={active !== "outdated-clients"}>
        <ReportPanel kind="outdated-clients" load={api.reportOutdated}>
          {(report) => <OutdatedOrganizations report={report} />}
        </ReportPanel>
      </div>
    </>
  );
}

function ReportPanel<T>({ kind, load, children }: {
  kind: ReportKind;
  load: (query: ReportQuery) => Promise<T>;
  children: (report: T) => ReactNode;
}) {
  const [initialDates] = useState(currentMonth);
  const isOutdated = kind === "outdated-clients";
  const [from, setFrom] = useState(isOutdated ? "" : initialDates.date_from);
  const [to, setTo] = useState(isOutdated ? "" : initialDates.date_to);
  const [search, setSearch] = useState("");
  const [result, setResult] = useState<{ report: T; query: ReportQuery } | null>(null);
  const generation = useSubmit();
  const download = useSubmit();
  const rangeError = Boolean(from && to && from > to);
  const title = REPORTS.find((tab) => tab.value === kind)?.label;

  async function generate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (rangeError) return;
    const query = { date_from: from || undefined, date_to: to || undefined, q: search.trim() || undefined };
    download.setError(null);
    await generation.run(async () => {
      const report = await load(query);
      setResult({ report, query });
    });
  }

  async function exportExcel() {
    if (!result) return;
    const { query } = result;
    await download.run(async () => {
      const file = await api.reportExcel(kind, query);
      const url = URL.createObjectURL(file);
      const link = document.createElement("a");
      link.href = url;
      link.download = `${kind}${query.date_from ? `-${query.date_from}` : ""}${query.date_to ? `_${query.date_to}` : ""}.xlsx`;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    });
  }

  return (
    <section className="panel" aria-busy={generation.pending}>
      <h2>{title}</h2>
      {isOutdated ? (
        <p className="lede">За период отчёт учитывает последнюю проверку каждой базы. Пустые даты покажут текущее состояние.</p>
      ) : null}
      <form className="toolbar" onSubmit={generate}>
        <Field label="С">
          <TextInput type="date" value={from} onChange={(event) => setFrom(event.target.value)} />
        </Field>
        <Field label="По">
          <TextInput type="date" value={to} onChange={(event) => setTo(event.target.value)} />
        </Field>
        <Field label="Организация">
          <TextInput value={search} maxLength={255} onChange={(event) => setSearch(event.target.value)} placeholder="Все организации" />
        </Field>
        <Button type="submit" disabled={generation.pending || download.pending || rangeError}>
          {generation.pending ? "Формируем…" : "Сформировать отчёт"}
        </Button>
      </form>
      {rangeError ? <Banner>Дата начала должна быть раньше даты окончания или совпадать с ней.</Banner> : null}
      {generation.error ? <Banner>{generation.error.detail}</Banner> : null}
      {result ? (
        <div className="stack">
          <div className="panel-head">
            <p className="meta">
              {isOutdated && !result.query.date_from && !result.query.date_to
                ? "На дату формирования"
                : periodLabel(result.query.date_from, result.query.date_to)}
              {result.query.q ? ` · Поиск «${result.query.q}»` : ""}
            </p>
            <Button tone="quiet" onClick={exportExcel} disabled={generation.pending || download.pending}>
              {download.pending ? "Готовим файл…" : "Скачать Excel"}
            </Button>
          </div>
          {download.error ? <Banner>{download.error.detail}</Banner> : null}
          {children(result.report)}
        </div>
      ) : null}
    </section>
  );
}

function PlanAndActual({ report }: { report: UpdatesReport }) {
  return (
    <>
      <div className="split">
        <div className="metric">
          <span>Запланировано</span>
          <b>{report.scheduled_count}</b>
          <small>По первой дате записи</small>
        </div>
        <div className="metric">
          <span>Выполнено</span>
          <b>{report.completed_count}</b>
          <small>По дате завершения</small>
        </div>
      </div>
      <div className="split">
        <UpdateList title="Запланированные работы" items={report.scheduled} />
        <UpdateList title="Выполненные работы" items={report.completed} />
      </div>
    </>
  );
}

function UpdateList({ title, items }: { title: string; items: UpdateBrief[] }) {
  return (
    <div>
      <h3>{title}</h3>
      {items.length === 0 ? <p className="meta">За период работ нет.</p> : (
        <ul className="entries">
          {items.map((item) => (
            <li className="entry" key={item.id}>
              <div>
                <h3><Link to={`/updates/${item.id}`}>{item.company_name}</Link></h3>
                <p>{item.configuration_name}</p>
                {item.initial_scheduled_date ? <p>План на {formatDate(item.initial_scheduled_date)}</p> : null}
                {item.scheduled_date && item.scheduled_date !== item.initial_scheduled_date ? (
                  <p>Перенесено на {formatDate(item.scheduled_date)}</p>
                ) : null}
                {item.completed_at ? <p>Завершено {REPORT_DATE_TIME.format(new Date(item.completed_at))} МСК</p> : null}
              </div>
              <StatusPill status={item.status} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function UpdatedOrganizations({ report }: { report: UpdatedClientsReport }) {
  if (report.clients.length === 0) {
    return <EmptyState title="Завершённых обновлений нет" text="По выбранным фильтрам ничего не найдено." />;
  }
  return (
    <>
      <p className="lede">Организаций {report.total_clients} · Выполнено обновлений {report.total_updates}</p>
      {report.clients.map((client) => (
        <article key={client.client_id}>
          <h3><Link to={`/clients/${client.client_id}`}>{client.company_name}</Link></h3>
          <ul className="entries">
            {client.updates.map((update) => (
              <li className="entry" key={update.scheduled_update_id}>
                <div>
                  <h3><Link to={`/updates/${update.scheduled_update_id}`}>{update.configuration_name}</Link></h3>
                  <p>
                    Завершено {REPORT_DATE_TIME.format(new Date(update.completed_at))} МСК
                    {update.assigned_specialist_name ? ` · ${update.assigned_specialist_name}` : ""}
                  </p>
                  {update.scheduled_date ? <p>Назначено на {formatDate(update.scheduled_date)}</p> : null}
                </div>
                <p className="mono">{update.source_version ?? "—"} → {update.target_version ?? "—"}</p>
              </li>
            ))}
          </ul>
        </article>
      ))}
    </>
  );
}

function OutdatedOrganizations({ report }: { report: OutdatedReport }) {
  if (report.clients.length === 0) {
    return <EmptyState title="Устаревших баз нет" text="По этому фильтру ничего не найдено." />;
  }
  return (
    <>
      <p className="lede">Организаций {report.total_clients} · Устаревших баз {report.total_configurations}</p>
      {report.clients.map((client) => (
        <article key={client.client_id}>
          <h3><Link to={`/clients/${client.client_id}`}>{client.company_name}</Link></h3>
          <p className="meta">{client.email} · {client.phone}</p>
          <ul className="entries">
            {client.configurations.map((item) => (
              <li className="entry" key={item.client_configuration_id}>
                <div>
                  <h3>{item.configuration_name}</h3>
                  <p>
                    {item.infobase_name || "База не названа"}
                    {item.checked_at ? ` · Проверено ${REPORT_DATE_TIME.format(new Date(item.checked_at))} МСК` : ""}
                  </p>
                </div>
                <p className="mono">{item.installed_version} → {item.current_version}</p>
              </li>
            ))}
          </ul>
        </article>
      ))}
    </>
  );
}
