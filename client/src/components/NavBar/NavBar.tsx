import { NavLink } from "react-router-dom";
import type { Capabilities } from "../../api/system";
import CapabilityGate from "../../features/CapabilityGate";
import { optionalFeatures } from "../../features/optionalFeatures";
import styles from "./NavBar.module.css";

type NavBarProps = {
  capabilities: Capabilities | null;
};

export default function NavBar({ capabilities }: NavBarProps) {
  return (
    <header className={styles.header}>
      <nav className={styles.nav} aria-label="Main navigation">
        <NavLink to="/" end className={styles.link}>
          Home
        </NavLink>
        <NavLink to="/mine" end className={styles.link}>
          Mine
        </NavLink>
        {optionalFeatures.map(({ path, label, capability }) => (
          <CapabilityGate
            key={path}
            capabilities={capabilities}
            required={capability}
          >
            <NavLink to={path} end className={styles.link}>
              {label}
            </NavLink>
          </CapabilityGate>
        ))}
      </nav>
    </header>
  );
}
