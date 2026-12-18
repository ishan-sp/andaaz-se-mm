import { Authenticator } from "@aws-amplify/ui-react";
import "@aws-amplify/ui-react/styles.css";
import { Amplify } from "aws-amplify";
import { cognitoUserPoolsTokenProvider } from "aws-amplify/auth/cognito";
import { sessionStorage } from "aws-amplify/utils";
import { useQueryClient } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { useNavigate } from "react-router";
import { awsConfig } from "../lib/api";

Amplify.configure({
  Auth: { Cognito: { userPoolId: awsConfig.userPoolId, userPoolClientId: awsConfig.userPoolClientId } },
});
cognitoUserPoolsTokenProvider.setKeyValueStorage(sessionStorage);

export default function LiveAuth({ children }: { children: ReactNode }) {
  const cache = useQueryClient();
  const navigate = useNavigate();
  return (
    <Authenticator loginMechanisms={["email"]} signUpAttributes={["email"]}>
      {({ signOut, user }) => (
        <div key={user?.userId}>
          <div className="page account-bar">
            <button className="button secondary" type="button" onClick={() => {
              cache.clear();
              signOut?.();
              navigate("/");
            }}>Sign out</button>
          </div>
          {children}
        </div>
      )}
    </Authenticator>
  );
}
