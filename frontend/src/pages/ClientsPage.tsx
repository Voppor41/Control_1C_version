import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { ApiError } from "../api/errors";
import { useAccess } from "../auth/session";
import { useAsync, useDebounced, useSubmit } from "../lib/hooks";
import { useToast } from "../ui/toast";
import {
  Banner,
  Button,
  EmptyState,
  Field,
  LoadBlock,
  Modal,
  PageHeader,
  Pager,
  Select,
  TextInput,
} from "../ui/ui";

const LIMIT = 20;
const PHONE_PREFIX = "+7";
const PHONE_DIGITS = 10;
const PHONE_FORMAT_ERROR = "Введите 10 цифр после +7";
const EMAIL_PATTERN = /^[^\s@.]+(?:\.[^\s@.]+)*@(?:[^\s@.]+\.)+[^\s@.]+$/;

export function ClientsPage() {
  const { canAdmin, isClient } = useAccess();
  const [q, setQ] = useState("");
  const debounced = useDebounced(q);
  const [offset, setOffset] = useState(0);
  const [creating, setCreating] = useState(false);
  const filterKey = debounced;
  const [seen, setSeen] = useState(filterKey);
  if (seen !== filterKey) {
    setSeen(filterKey);
    setOffset(0);
  }
  const list = useAsync(
    () => api.listClients({ q: debounced || undefined, limit: LIMIT, offset }),
    [debounced, offset],
  );

  return (
    <>
      <PageHeader
        title={isClient ? "Моя организация" : "Клиенты"}
        lede={
          isClient
            ? "Карточка компании, к которой привязана ваша учётная запись."
            : "Реестр компаний, их почта и ответственный специалист."
        }
        actions={canAdmin ? <Button onClick={() => setCreating(true)}>Новая организация</Button> : null}
      />
      {isClient ? null : (
        <div className="toolbar">
          <Field label="Поиск">
            <TextInput
              value={q}
              onChange={(event) => setQ(event.target.value)}
              placeholder="Название, почта или телефон"
            />
          </Field>
        </div>
      )}
      <section className="panel">
        <LoadBlock
          status={list.status}
          error={list.error}
          hasData={Boolean(list.data)}
          onRetry={list.reload}
          isEmpty={list.data?.items.length === 0}
          empty={
            <EmptyState
              title={q ? "Никого не нашлось" : "Клиентов пока нет"}
              text={
                isClient
                  ? "Учётная запись не привязана к организации. Обратитесь к администратору."
                  : "Зарегистрируйте компанию, затем создайте для неё пользователя с ролью «Клиент»."
              }
            />
          }
        >
          <ul className="entries">
            {list.data?.items.map((client) => (
              <li className="entry" key={client.id}>
                <div>
                  <h3>
                    <Link to={`/clients/${client.id}`}>{client.company_name}</Link>
                  </h3>
                  <p>
                    {client.email} · {client.phone}
                  </p>
                </div>
                <p className="meta">{client.responsible_employee_name || "Ответственный не назначен"}</p>
                <div className="entry-actions">
                  <Link className="btn btn-quiet btn-sm" to={`/clients/${client.id}`}>
                    Карточка
                  </Link>
                </div>
              </li>
            ))}
          </ul>
          <Pager total={list.data?.total ?? 0} limit={LIMIT} offset={offset} onOffset={setOffset} />
        </LoadBlock>
      </section>
      {canAdmin && creating ? (
        <ClientForm
          onClose={() => setCreating(false)}
          onSaved={() => {
            setCreating(false);
            list.reload();
          }}
        />
      ) : null}
    </>
  );
}

export function ClientForm({
  client,
  onClose,
  onSaved,
}: {
  client?: {
    id: string;
    company_name: string;
    phone: string;
    email: string;
    responsible_employee_id: string | null;
    responsible_employee_name: string | null;
  };
  onClose: () => void;
  onSaved: () => void;
}) {
  const toast = useToast();
  const submit = useSubmit();
  const specialists = useAsync(() => api.listUsers({ role: "specialist", is_active: true, limit: 200 }), []);
  const [company, setCompany] = useState(client?.company_name ?? "");
  const [phone, setPhone] = useState(client?.phone ?? PHONE_PREFIX);
  const [email, setEmail] = useState(client?.email ?? "");
  const [responsible, setResponsible] = useState(client?.responsible_employee_id ?? "");

  const people = specialists.data?.items ?? [];
  const currentResponsible = client?.responsible_employee_id;
  const currentMissing = currentResponsible && !people.some((person) => person.id === currentResponsible);

  function onPhoneChange(event: React.ChangeEvent<HTMLInputElement>) {
    const value = event.currentTarget.value;
    if (client) {
      setPhone(value);
      return;
    }
    const digits = value.replace(PHONE_PREFIX, "").replace(/\D/g, "");
    setPhone(PHONE_PREFIX + digits.slice(0, PHONE_DIGITS));
  }

  function onPhonePaste(event: React.ClipboardEvent<HTMLInputElement>) {
    if (client) return;
    const { selectionStart, selectionEnd } = event.currentTarget;
    const replacesNumber = selectionStart !== null && selectionStart <= PHONE_PREFIX.length && selectionEnd === phone.length;
    if (phone !== PHONE_PREFIX && !replacesNumber) return;

    event.preventDefault();
    const value = event.clipboardData.getData("text").trim();
    const digits = value.replace(/\D/g, "");
    const hasPrefix = value.startsWith(PHONE_PREFIX) || /^[78]\d{10,}$/.test(digits);
    const nationalNumber = hasPrefix ? digits.slice(1) : digits;
    setPhone(PHONE_PREFIX + nationalNumber.slice(0, PHONE_DIGITS));
  }

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const emailInput = event.currentTarget.querySelector<HTMLInputElement>('input[type="email"]');
    const address = email.trim();
    const errors: Record<string, string> = {};
    if (!company.trim()) errors.company_name = "Укажите название";
    if (client && !phone.trim()) errors.phone = "Укажите телефон";
    if (!client && phone.length !== PHONE_PREFIX.length + PHONE_DIGITS) errors.phone = PHONE_FORMAT_ERROR;
    if (!address) errors.email = "Укажите почту";
    else if (!EMAIL_PATTERN.test(address) || emailInput?.validity.typeMismatch) {
      errors.email = "Укажите корректную почту, например name@example.com";
    }
    if (Object.keys(errors).length) {
      submit.setError(new ApiError(0, "Проверьте форму", errors));
      return;
    }
    const ok = await submit.run(async () => {
      const payload = {
        company_name: company.trim(),
        phone: phone.trim(),
        email: address,
        responsible_employee_id: client && (responsible || null) === client.responsible_employee_id
          ? undefined
          : responsible || null,
      };
      if (client) await api.updateClient(client.id, payload);
      else await api.createClient(payload);
    });
    if (ok) {
      toast.success(client ? "Карточка сохранена" : "Клиент зарегистрирован");
      onSaved();
    }
  }

  return (
    <Modal title={client ? "Карточка клиента" : "Новый клиент"} onClose={onClose} locked={submit.pending}>
      <form className="stack" noValidate onSubmit={onSubmit}>
        {submit.error && Object.keys(submit.error.fieldErrors).length === 0 ? <Banner>{submit.error.detail}</Banner> : null}
        <Field label="Организация" error={submit.error?.fieldErrors.company_name}>
          <TextInput value={company} maxLength={255} onChange={(event) => setCompany(event.target.value)} />
        </Field>
        <div className="form-grid">
          <Field label="Телефон" hint={client ? undefined : PHONE_FORMAT_ERROR} error={submit.error?.fieldErrors.phone}>
            <TextInput
              type="tel"
              inputMode="tel"
              value={phone}
              maxLength={client ? 32 : undefined}
              onChange={onPhoneChange}
              onPaste={onPhonePaste}
              aria-invalid={Boolean(submit.error?.fieldErrors.phone)}
            />
          </Field>
          <Field label="Почта" error={submit.error?.fieldErrors.email}>
            <TextInput
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              aria-invalid={Boolean(submit.error?.fieldErrors.email)}
            />
          </Field>
        </div>
        <Field
          label="Ответственный"
          hint="Назначить можно активного специалиста."
          error={submit.error?.fieldErrors.responsible_employee_id}
        >
          <Select value={responsible} onChange={(event) => setResponsible(event.target.value)}>
            <option value="">Не назначен</option>
            {currentMissing ? (
              <option value={currentResponsible} disabled>{client?.responsible_employee_name ?? "Текущий ответственный"}</option>
            ) : null}
            {people.map((person) => (
              <option key={person.id} value={person.id}>
                {person.full_name}
              </option>
            ))}
          </Select>
        </Field>
        {specialists.status === "error" ? (
          <Banner>{specialists.error?.detail ?? "Не удалось загрузить специалистов"}</Banner>
        ) : null}
        <div className="modal-actions">
          <Button tone="quiet" onClick={onClose} disabled={submit.pending}>
            Отмена
          </Button>
          <Button type="submit" disabled={submit.pending}>
            {submit.pending ? "Сохраняем…" : "Сохранить"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
