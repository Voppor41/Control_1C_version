import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api/client";
import type { UpdateStatus } from "../api/types";
import { useAccess } from "../auth/session";
import { formatDate, formatDateTime } from "../lib/format";
import { useAsync, useSubmit } from "../lib/hooks";
import { NEXT_STATUS, statusAction, statusLabel } from "../lib/labels";
import { useConfirm } from "../ui/confirm";
import { useToast } from "../ui/toast";
import { Banner, Button, Crumbs, ErrorState, Field, PageHeader, SkeletonList, StatusPill, TextArea, TextInput } from "../ui/ui";

export function UpdatePage() {
  const { updateId = "" } = useParams();
  const { canWrite } = useAccess();
  const toast = useToast();
  const confirm = useConfirm();
  const submit = useSubmit();
  const [comment, setComment] = useState("");
  const [date, setDate] = useState("");
  const [picking, setPicking] = useState(false);
  const detail = useAsync(() => api.getUpdate(updateId), [updateId]);

  if (detail.status === "loading" && !detail.data) return <SkeletonList rows={5} />;
  if (!detail.data) {
    return <ErrorState message={detail.error?.detail ?? "Обновление не найдено"} onRetry={detail.reload} />;
  }
  const row = detail.data;
  const history = [...row.status_history].sort((a, b) => a.changed_at.localeCompare(b.changed_at));
  const next = NEXT_STATUS[row.status];
  const canEditDate = canWrite && (row.status === "requested" || row.status === "scheduled");

  async function change(status: UpdateStatus) {
    const hints: Partial<Record<UpdateStatus, string>> = {
      completed: "Установленная версия базы будет заменена на целевой релиз. Клиент получит уведомление.",
      cancelled: "Работа будет отменена, клиент получит уведомление.",
      in_progress: "Работа перейдёт в выполнение.",
    };
    const ok = await confirm({
      title: statusAction(status),
      body: hints[status] ?? "Статус будет изменён.",
      confirmLabel: statusAction(status),
      tone: status === "cancelled" ? "danger" : "primary",
    });
    if (!ok) return;
    const saved = await submit.run(async () => {
      await api.changeUpdateStatus(row.id, { status, comment: comment.trim() || null });
    });
    if (saved) {
      toast.success(`Статус: ${statusLabel(status)}`);
      setComment("");
      detail.reload();
    }
  }

  async function saveDate() {
    if (!date) {
      toast.error(new Error("Выберите дату"));
      return;
    }
    const ok = await submit.run(async () => {
      await api.patchUpdate(row.id, { scheduled_date: date, comment: comment.trim() || null });
    });
    if (ok) {
      toast.success("Дата сохранена");
      setPicking(false);
      setComment("");
      detail.reload();
    }
  }

  async function saveComment() {
    const ok = await submit.run(async () => {
      await api.patchUpdate(row.id, { comment: comment.trim() || null });
    });
    if (ok) {
      toast.success("Комментарий сохранён");
      detail.reload();
    }
  }

  return (
    <>
      <Crumbs items={[{ to: "/updates", label: "Обновления" }, { label: row.configuration_name }]} />
      <PageHeader
        kicker={row.company_name}
        title={row.configuration_name}
        lede={row.scheduled_date ? formatDate(row.scheduled_date) : "Дата не назначена"}
        actions={<StatusPill status={row.status} />}
      />
      {submit.error ? <Banner>{submit.error.detail}</Banner> : null}
      <section className="facts">
        <div>
          <span>Откуда</span>
          <b className="mono">{row.source_version ?? "—"}</b>
        </div>
        <div>
          <span>Куда</span>
          <b className="mono">{row.target_version ?? "—"}</b>
        </div>
        <div>
          <span>Специалист</span>
          <b>{row.assigned_specialist_name || "Не назначен"}</b>
        </div>
        <div>
          <span>Оформил запись</span>
          <b>{row.requested_by_name}</b>
        </div>
      </section>
      <div className="split">
        <section className="panel">
          <h2>История статуса</h2>
          {history.length === 0 ? <p className="meta">Событий пока нет.</p> : null}
          <ol className="timeline">
            {history.map((event) => (
              <li key={event.id}>
                <span className="dot" aria-hidden="true" />
                <div className="stem">
                  <strong>
                    {event.old_status ? `${statusLabel(event.old_status)} → ` : ""}
                    {statusLabel(event.new_status)}
                  </strong>
                  <p className="meta">
                    {formatDateTime(event.changed_at)} · {event.changed_by_name}
                  </p>
                  {event.comment ? <p>{event.comment}</p> : null}
                </div>
              </li>
            ))}
          </ol>
        </section>
        <section className="panel">
          <h2>Действия</h2>
          <p className="lede">{row.comment || "Комментария нет."}</p>
          <p className="meta">
            База: {row.infobase_name || "без имени"} ·{" "}
            <Link to={`/clients/${row.client_id}`}>{row.company_name}</Link>
          </p>
          {canWrite ? (
            <Field label="Комментарий">
              <TextArea value={comment} maxLength={4000} onChange={(event) => setComment(event.target.value)} />
            </Field>
          ) : null}
          {canEditDate ? (
            <div className="stack" style={{ marginTop: 12 }}>
              <Button tone="quiet" onClick={() => {
                setDate(row.scheduled_date ?? "");
                setPicking(!picking);
              }}>
                {picking ? "Скрыть даты" : row.scheduled_date ? "Перенести обновление" : "Назначить дату"}
              </Button>
              {picking ? (
                <>
                  <Field label="Дата обновления">
                    <TextInput type="date" value={date} onChange={(event) => setDate(event.target.value)} />
                  </Field>
                  <Button onClick={saveDate} disabled={submit.pending || !date}>
                    Сохранить дату
                  </Button>
                </>
              ) : null}
            </div>
          ) : null}
          {canWrite ? (
            <div className="inline-actions" style={{ marginTop: 16 }}>
              {next.map((status) => (
                <Button
                  key={status}
                  tone={status === "cancelled" ? "danger" : "primary"}
                  disabled={submit.pending}
                  onClick={() => change(status)}
                >
                  {statusAction(status)}
                </Button>
              ))}
              <Button tone="quiet" onClick={saveComment} disabled={submit.pending || !comment.trim()}>
                Сохранить комментарий
              </Button>
            </div>
          ) : null}
          {row.completed_at ? <p className="meta">Завершено {formatDateTime(row.completed_at)}</p> : null}
        </section>
      </div>
    </>
  );
}
