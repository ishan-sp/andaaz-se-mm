import { Authenticator } from "@aws-amplify/ui-react";
import "@aws-amplify/ui-react/styles.css";
import { Amplify } from "aws-amplify";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import type { ReactNode } from "react";
import { useLocation, useNavigate } from "react-router";
import { awsConfig, sessionChanged } from "../lib/api";

Amplify.configure({
  Auth: { Cognito: { userPoolId: awsConfig.userPoolId, userPoolClientId: awsConfig.userPoolClientId } },
});

/** Tells the header, which is drawn before any of this has loaded. */
function Announce({ user }: { user?: string }) {
  useEffect(() => { sessionChanged(); return sessionChanged; }, [user]);
  return null;
}

export default function LiveAuth({ children }: { children: ReactNode }) {
  const cache = useQueryClient();
  const navigate = useNavigate();
  const recipe = /^\/recipes\/./.test(useLocation().pathname);
  return (
    <Authenticator loginMechanisms={["email"]} signUpAttributes={["email"]}>
      {({ signOut, user }) => (
        <div key={user?.userId}>
          <Announce user={user?.userId} />
          {!recipe && <div className="account-bar">
            <span className="quiet">{user?.signInDetails?.loginId}</span>
            <button className="button secondary" type="button" onClick={() => {
              cache.clear();
              signOut?.();
              navigate("/");
              setTimeout(sessionChanged, 500);
            }}>Sign out</button>
          </div>}
          {children}
        </div>
      )}
    </Authenticator>
  );
}
