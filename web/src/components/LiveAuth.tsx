import { Authenticator } from "@aws-amplify/ui-react";
import "@aws-amplify/ui-react/styles.css";
import { useEffect } from "react";
import type { ReactNode } from "react";
import "../lib/cognito";
import { sessionChanged } from "../lib/api";

/** Tells the header, which is drawn before any of this has loaded. */
function Announce({ user }: { user?: string }) {
  useEffect(() => { sessionChanged(); return sessionChanged; }, [user]);
  return null;
}

export default function LiveAuth({ children }: { children: ReactNode }) {
  return (
    <Authenticator loginMechanisms={["email"]} signUpAttributes={["email"]}>
      {({ user }) => <div key={user?.userId}><Announce user={user?.userId} />{children}</div>}
    </Authenticator>
  );
}
