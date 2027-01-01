import { useId, useRef, useState, useSyncExternalStore } from "react";
import { Link, NavLink } from "react-router-dom";
import type { Capabilities } from "../../api/system";
import CapabilityGate from "../../features/CapabilityGate";
import { optionalFeatures } from "../../features/optionalFeatures";
import styles from "./NavBar.module.css";

type NavBarProps = {
  capabilities: Capabilities | null;
};

const mobileQuery = "(max-width: 768px)";

function subscribeToViewport(notify: () => void) {
  const query = window.matchMedia?.(mobileQuery);
  query?.addEventListener("change", notify);
  return () => query?.removeEventListener("change", notify);
}

function isMobileViewport() {
  return window.matchMedia?.(mobileQuery).matches ?? false;
}

const icons: Record<string, string> = {
  "/": "m3 10 9-7 9 7v10H3z M9 20v-6h6v6",
  "/mine": "m3 9 4-5h10l4 5-9 12z M3 9h18 M9 9l3 12 3-12",
  "/chat":
    "M20 15a3 3 0 0 1-3 3H9l-5 3V6a3 3 0 0 1 3-3h10a3 3 0 0 1 3 3z M8 9h8 M8 13h5",
  "/tts": "M3 9v6h4l5 4V5L7 9z M16 8a6 6 0 0 1 0 8 M19 5a10 10 0 0 1 0 14",
  "/settings":
    "M10 3h4l.6 2.5 1.5.9 2.5-.7 2 3.5-1.8 1.8v2l1.8 1.8-2 3.5-2.5-.7-1.5.9L14 21h-4l-.6-2.5-1.5-.9-2.5.7-2-3.5L5.2 13v-2L3.4 9.2l2-3.5 2.5.7 1.5-.9z M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0z",
  menu: "M4 6h16 M4 12h16 M4 18h16",
  close: "m6 6 12 12 M18 6 6 18",
  collapse: "m14 6-6 6 6 6 M19 5v14",
  expand: "m10 6 6 6-6 6 M5 5v14",
};

function Icon({ name }: { name: string }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={icons[name] ?? "M5 5h14v14H5z M9 12h6 M12 9v6"} />
    </svg>
  );
}

function Brand({
  compact = false,
  onClick,
}: {
  compact?: boolean;
  onClick?: () => void;
}) {
  return (
    <Link
      to="/"
      aria-label="Japanese Tutor home"
      className={styles.brand}
      title={compact ? "Japanese Tutor home" : undefined}
      onClick={onClick}
    >
      <svg
        className={styles.mark}
        aria-hidden="true"
        viewBox="0 0 36 36"
        fill="none"
      >
        <rect width="36" height="36" rx="10" fill="#274638" />
        <circle cx="18" cy="11" r="3" fill="#9ce6b4" />
        <path
          d="M8 17h20M10 21h16m-13-4v11m10-11v11"
          stroke="#b7f4cb"
          strokeWidth="2"
          strokeLinecap="round"
        />
      </svg>
      {!compact && <span>Japanese Tutor</span>}
    </Link>
  );
}

export default function NavBar({ capabilities }: NavBarProps) {
  const mobile = useSyncExternalStore(
    subscribeToViewport,
    isMobileViewport,
    () => false,
  );
  return mobile ? (
    <MobileNav capabilities={capabilities} />
  ) : (
    <DesktopNav capabilities={capabilities} />
  );
}

function DesktopNav({ capabilities }: NavBarProps) {
  const [collapsed, setCollapsed] = useState(false);
  const navId = useId();
  const toggleLabel = collapsed ? "Expand sidebar" : "Collapse sidebar";
  return (
    <header className={styles.sidebar} data-collapsed={collapsed}>
      <Brand compact={collapsed} />
      <Navigation id={navId} capabilities={capabilities} compact={collapsed} />
      <button
        type="button"
        className={styles.toggle}
        aria-controls={navId}
        aria-expanded={!collapsed}
        aria-label={toggleLabel}
        title={collapsed ? toggleLabel : undefined}
        onClick={() => setCollapsed(!collapsed)}
      >
        <Icon name={collapsed ? "expand" : "collapse"} />
        {!collapsed && <span>Collapse</span>}
      </button>
    </header>
  );
}

function MobileNav({ capabilities }: NavBarProps) {
  const drawer = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const drawerId = useId();
  const label = open ? "Close navigation menu" : "Open navigation menu";

  function close() {
    drawer.current?.close();
    setOpen(false);
  }

  return (
    <header className={styles.mobileHeader}>
      <Brand />
      <button
        type="button"
        className={styles.toggle}
        aria-controls={drawerId}
        aria-expanded={open}
        aria-label={label}
        onClick={() => {
          if (open) {
            close();
          } else {
            drawer.current?.showModal();
            setOpen(true);
          }
        }}
      >
        <Icon name={open ? "close" : "menu"} />
      </button>
      <dialog
        ref={drawer}
        id={drawerId}
        className={styles.drawer}
        aria-label="Navigation menu"
        onClick={(event) => {
          if (event.target === event.currentTarget) close();
        }}
        onCancel={(event) => {
          event.preventDefault();
          close();
        }}
      >
        <div className={styles.drawerPanel}>
          <div className={styles.drawerHeader}>
            <Brand onClick={close} />
            <button
              type="button"
              className={styles.toggle}
              aria-label="Close navigation menu"
              onClick={close}
            >
              <Icon name="close" />
            </button>
          </div>
          <Navigation capabilities={capabilities} onSelect={close} />
        </div>
      </dialog>
    </header>
  );
}

function Navigation({
  id,
  capabilities,
  compact = false,
  onSelect,
}: NavBarProps & {
  id?: string;
  compact?: boolean;
  onSelect?: () => void;
}) {
  function renderLink(path: string, label: string) {
    return (
      <NavLink
        to={path}
        end={path !== "/settings"}
        className={styles.link}
        aria-label={label}
        title={compact ? label : undefined}
        onClick={onSelect}
      >
        <Icon name={path} />
        {!compact && <span>{label}</span>}
      </NavLink>
    );
  }

  return (
    <nav id={id} className={styles.nav} aria-label="Main navigation">
      {renderLink("/", "Home")}
      {renderLink("/mine", "Mine")}
      {optionalFeatures.map(({ path, label, capability }) => (
        <CapabilityGate
          key={path}
          capabilities={capabilities}
          required={capability}
        >
          {renderLink(path, label)}
        </CapabilityGate>
      ))}
      {renderLink("/settings", "Settings")}
    </nav>
  );
}
