import { useQueryClient } from "@tanstack/react-query";
import { fetchUserAttributes, signOut } from "aws-amplify/auth";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import "../lib/cognito";
import { sessionChanged } from "../lib/api";

/** Who is signed in, and the way out. Loaded only once someone has signed in. */
export default function Account() {
  const cache = useQueryClient();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const box = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    fetchUserAttributes().then((found) => setEmail(found.email ?? ""), () => {});
    const away = (event: Event) => {
      const open = box.current;
      if (open?.open && (event instanceof KeyboardEvent ? event.key === "Escape" : !open.contains(event.target as Node))) open.open = false;
    };
    addEventListener("pointerdown", away);
    addEventListener("keydown", away);
    return () => { removeEventListener("pointerdown", away); removeEventListener("keydown", away); };
  }, []);
  return (
    <details className="account" ref={box}>
      <summary aria-label="Your account"><span aria-hidden="true">{(email[0] ?? "·").toUpperCase()}</span></summary>
      <div className="account-menu">
        <p className="quiet">Signed in as</p>
        <p className="account-email">{email || "…"}</p>
        <button type="button" onClick={() => {
          void signOut().finally(() => {
            cache.clear();
            sessionChanged();
            navigate("/");
          });
        }}>Sign out</button>
      </div>
    </details>
  );
}
