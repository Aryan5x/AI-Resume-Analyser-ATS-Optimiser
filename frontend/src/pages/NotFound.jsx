import { TLink } from "../components/Curtains.jsx";
import { EmptyState } from "../components/UI.jsx";
import { usePaper, useTitle } from "../lib/hooks.js";

export default function NotFound() {
  usePaper();
  useTitle("Page not found · ResumeIQ");
  return (
    <div className="notfound">
      <EmptyState title="This page isn't here" text="The link may be old, or the page moved when the app was rebuilt."
        action={<div className="row" style={{ justifyContent: "center" }}><TLink className="btn" to="/">Home</TLink><TLink className="btn secondary" to="/dashboard">Dashboard</TLink></div>} />
    </div>
  );
}
