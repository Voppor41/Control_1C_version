import { useEffect, useRef, useState } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { api } from "../api/client";
import type { RoleCode } from "../api/types";
import { useAuth } from "../auth/session";
import { initials } from "../lib/format";
import { useAsync } from "../lib/hooks";
import { roleLabel } from "../lib/labels";
import { Icon, Mark, type IconName } from "./icons";

type Item = {
  to: string;
  label: string;
  icon: IconName;
  end?: boolean;
  roles: RoleCode[];
};

const GROUPS: { label: string; items: Item[] }[] = [
  {
    label: "",
    items: [{ to: "/", label: "Обзор", icon: "home", end: true, roles: ["admin", "specialist", "manager", "client"] }],
  },
  {
    label: "Клиенты и базы",
    items: [
      { to: "/clients", label: "Клиенты", icon: "building", roles: ["admin", "specialist", "manager"] },
      { to: "/clients", label: "Моя организация", icon: "building", roles: ["client"] },
      { to: "/installations", label: "Базы 1С", icon: "layers", roles: ["admin", "specialist", "manager"] },
      { to: "/installations", label: "Мои базы", icon: "layers", roles: ["client"] },
    ],
  },
  {
    label: "Версии 1С",
    items: [
      { to: "/configurations", label: "Конфигурации", icon: "book", roles: ["admin", "specialist", "manager", "client"] },
      { to: "/checks", label: "Проверки версий", icon: "pulse", roles: ["admin", "specialist", "manager"] },
    ],
  },
  {
    label: "Сопровождение",
    items: [
      { to: "/updates", label: "Обновления", icon: "refresh", roles: ["admin", "specialist", "manager", "client"] },
      { to: "/slots", label: "Расписание записи", icon: "calendar", roles: ["admin", "specialist", "manager"] },
      { to: "/notifications", label: "Уведомления", icon: "bell", roles: ["admin", "specialist", "manager", "client"] },
    ],
  },
  {
    label: "Аналитика",
    items: [{ to: "/reports", label: "Отчёты", icon: "chart", roles: ["admin", "manager"] }],
  },
  {
    label: "Доступ",
    items: [{ to: "/users", label: "Пользователи", icon: "users", roles: ["admin"] }],
  },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const { user, logout } = useAuth();
  const { pathname } = useLocation();
  const [open, setOpen] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  const notes = useAsync(() => api.listNotifications({ limit: 1 }), [pathname]);
  const unread = notes.data?.unread ?? 0;

  useEffect(() => {
    setOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!open) return;
    closeButton.current?.focus();
    const desktop = window.matchMedia("(min-width: 981px)");
    function onResize() {
      if (desktop.matches) setOpen(false);
    }
    desktop.addEventListener("change", onResize);
    return () => desktop.removeEventListener("change", onResize);
  }, [open]);

  function closeMenu() {
    setOpen(false);
    requestAnimationFrame(() => menuButton.current?.focus());
  }

  if (!user) return null;
  const role = user.role;

  return (
    <div className="app">
      <a className="skip" href="#content" inert={open}>
        К содержимому
      </a>
      <header className="mobile-bar" inert={open}>
        <button
          type="button"
          className="icon-btn"
          ref={menuButton}
          aria-label={open ? "Закрыть меню" : "Открыть меню"}
          aria-expanded={open}
          aria-controls="sidebar"
          onClick={() => setOpen((value) => !value)}
        >
          <svg viewBox="0 0 24 24" className="icon" aria-hidden="true">
            <path d="M4 7h16M4 12h16M4 17h16" />
          </svg>
        </button>
        <NavLink className="mobile-brand" to="/" end>Верконт</NavLink>
        <NavLink className="icon-btn mobile-notifications" to="/notifications" aria-label={unread ? `Уведомления, непрочитанных: ${unread}` : "Уведомления"}>
          <Icon name="bell" />
          {unread > 0 ? <span className="notification-dot" aria-hidden="true" /> : null}
        </NavLink>
      </header>
      {open ? (
        <div className="scrim" aria-hidden="true" onClick={closeMenu} />
      ) : null}
      <aside
        id="sidebar"
        className={open ? "sidebar is-open" : "sidebar"}
        onKeyDown={(event) => {
          if (event.key === "Escape" && open) closeMenu();
        }}
      >
        <button type="button" className="icon-btn sidebar-close" ref={closeButton} onClick={closeMenu} aria-label="Закрыть меню">
          <Icon name="close" />
        </button>
        <NavLink to="/" className="brand" end onClick={() => setOpen(false)}>
          <Mark />
          <span>
            <strong>Верконт</strong>
            <small>учёт версий 1С</small>
          </span>
        </NavLink>
        <nav className="nav-scroll" aria-label="Разделы">
          {GROUPS.map((group) => {
            const items = group.items.filter((item) => item.roles.includes(role));
            if (items.length === 0) return null;
            return (
              <div key={group.label}>
                {group.label ? <div className="nav-label">{group.label}</div> : null}
                {items.map((item) => (
                  <NavLink key={item.label} to={item.to} end={item.end} className="nav-link" onClick={() => setOpen(false)}>
                    <Icon name={item.icon} />
                    <span>{item.label}</span>
                    {item.to === "/notifications" && unread > 0 ? (
                      <span className="count" aria-label={`Непрочитанных: ${unread}`}>{unread > 99 ? "99+" : unread}</span>
                    ) : null}
                  </NavLink>
                ))}
              </div>
            );
          })}
        </nav>
        <div className="user-card">
          <div className="who">
            <div className="avatar" aria-hidden="true">
              {initials(user.full_name)}
            </div>
            <p title={user.full_name}>
              {user.full_name}
              <small>
                {roleLabel(role)}
                {user.client_name ? ` · ${user.client_name}` : ""}
              </small>
            </p>
          </div>
          <button type="button" className="btn btn-quiet" onClick={logout}>
            Выйти
          </button>
        </div>
      </aside>
      <main className="canvas" inert={open}>
        <div id="content" tabIndex={-1} key={pathname} className="canvas-inner rise">
          {children}
        </div>
      </main>
    </div>
  );
}

export function BootScreen() {
  return (
    <div className="boot">
      <div className="boot-card">
        <Mark size={36} />
        <p className="wordmark">Верконт</p>
        <p>Открываем консоль…</p>
      </div>
    </div>
  );
}
