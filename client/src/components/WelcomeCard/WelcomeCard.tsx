import { FunctionComponent } from "react";
import { useNavigate } from "react-router-dom";
import type { Capabilities } from "../../api/system";
import CapabilityGate from "../../features/CapabilityGate";
import { optionalFeatures } from "../../features/optionalFeatures";

const WelcomeCard: FunctionComponent<{ capabilities: Capabilities | null }> = ({
  capabilities,
}) => {
  const navigate = useNavigate();

  const handleMineClick = () => {
    navigate("/mine");
  };

  return (
    <div className="card">
      <h1 className="title">Japanese Tutor</h1>
      <p className="text">Get started by clicking the button below</p>

      <button className="start-button" onClick={handleMineClick}>
        Mine
      </button>

      {optionalFeatures.map(({ path, label, capability }) => (
        <CapabilityGate
          key={path}
          capabilities={capabilities}
          required={capability}
        >
          <button className="start-button" onClick={() => navigate(path)}>
            {label}
          </button>
        </CapabilityGate>
      ))}
    </div>
  );
};

export default WelcomeCard;
