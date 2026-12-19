import { Component, useEffect, useRef, useSyncExternalStore } from "react";
import type { ReactNode } from "react";
import type { StoryControls } from "../lib/useStory";
import { Icon } from "./Icon";

/** If one part breaks, the rest of the recipe stays. */
export class Part extends Component<{ name: string; children: ReactNode }, { broken: boolean }> {
  state = { broken: false };
  static getDerivedStateFromError() { return { broken: true }; }
  render() {
    if (!this.state.broken) return this.props.children;
    return (
      <div className="notice" role="alert">
        <p>The {this.props.name} couldn’t be shown. The rest of the recipe still works.</p>
        <button type="button" className="button secondary" onClick={() => this.setState({ broken: false })}>Try again</button>
      </div>
    );
  }
}

export function Offline() {
  const online = useSyncExternalStore((changed) => {
    addEventListener("online", changed);
    addEventListener("offline", changed);
    return () => { removeEventListener("online", changed); removeEventListener("offline", changed); };
  }, () => navigator.onLine);
  return <div role="status">{!online && <p className="notice">You’re offline. You can keep reading, but changes need a connection.</p>}</div>;
}

export function Toast({ controls }: { controls: StoryControls }) {
  const { notice, change, dismiss, saving } = controls;
  const keep = Boolean(notice?.retry);
  const hide = useRef(dismiss);
  hide.current = dismiss;
  useEffect(() => {
    if (!notice || keep) return;
    const timer = setTimeout(() => hide.current(), 8000);
    return () => clearTimeout(timer);
  }, [notice, keep]);
  return (
    <div className="toast" role="status">
      {notice && (
        <>
          <span>{notice.text}</span>
          {notice.undo && <button type="button" className="button" disabled={saving} onClick={() => void change({ action: "undo" })}>Undo</button>}
          {notice.retry && <button type="button" className="button" disabled={saving} onClick={() => void change(notice.retry!)}>Try again</button>}
          <button type="button" className="button" aria-label="Dismiss" onClick={dismiss}><Icon name="close" size={16} /></button>
        </>
      )}
    </div>
  );
}
