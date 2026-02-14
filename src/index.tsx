import { definePlugin, ServerAPI, PanelSection, PanelSectionRow, staticClasses } from "decky-frontend-lib";
import { VFC, useState, useEffect } from "react";
import { FaMagic, FaBolt, FaCheckCircle } from "react-icons/fa";

const Content: VFC<{ serverAPI: ServerAPI }> = ({ serverAPI }) => {
  const [status, setStatus] = useState<any>(null);

  useEffect(() => {
    const fetchStatus = async () => {
      const result = await serverAPI.callPluginMethod("get_status", {});
      if (result.success) {
        setStatus(result.result);
      }
    };

    fetchStatus();
    const interval = setInterval(fetchStatus, 10000);
    return () => clearInterval(interval);
  }, []);

  if (!status) {
    return <div>Loading...</div>;
  }

  return (
    <div>
      <PanelSection title="Status">
        {status.undervolt_detected ? (
          <PanelSectionRow>
            <div style={{ 
              fontSize: "11px", 
              padding: "10px", 
              background: "rgba(255,193,7,0.15)", 
              borderRadius: "6px" 
            }}>
              <div style={{ fontWeight: "bold", color: "#ffc107", marginBottom: "6px" }}>
                <FaBolt /> Cooperation Mode
              </div>
              <div style={{ fontSize: "10px", color: "#ddd", marginTop: "8px" }}>
                <strong>Tools:</strong> {status.undervolt_tools.join(", ")}
                {status.voltage_offset !== 0 && (
                  <div><strong>Offset:</strong> {status.voltage_offset}mV</div>
                )}
                <div style={{ marginTop: "8px" }}>
                  {status.tdp_managed_externally && "✓ TDP: External tool\n"}
                  {status.gpu_managed_externally && "✓ GPU: External tool\n"}
                  {!status.tdp_managed_externally && !status.gpu_managed_externally && 
                    "✓ Jimmy managing (safe for your undervolt)"}
                </div>
              </div>
            </div>
          </PanelSectionRow>
        ) : (
          <PanelSectionRow>
            <div style={{ 
              fontSize: "11px", 
              padding: "10px", 
              background: "rgba(76,175,80,0.15)", 
              borderRadius: "6px" 
            }}>
              <div style={{ fontWeight: "bold", color: "#4caf50" }}>
                <FaCheckCircle /> Full Management Mode
              </div>
              <div style={{ fontSize: "10px", color: "#ddd", marginTop: "4px" }}>
                Jimmy has full control
              </div>
            </div>
          </PanelSectionRow>
        )}
      </PanelSection>

      <PanelSection title="About">
        <PanelSectionRow>
          <div style={{ fontSize: "10px", padding: "8px", color: "#aaa" }}>
            <div><strong>Version:</strong> {status.version}</div>
            <div style={{ marginTop: "8px" }}>
              Complete automation for Steam Deck with zero configuration needed.
            </div>
          </div>
        </PanelSectionRow>
      </PanelSection>
    </div>
  );
};

export default definePlugin((serverApi: ServerAPI) => {
  return {
    title: <div className={staticClasses.Title}>✨ Jimmy\'s Magic v3.2.1</div>,
    content: <Content serverAPI={serverApi} />,
    icon: <FaMagic />,
    onDismount() {}
  };
});
