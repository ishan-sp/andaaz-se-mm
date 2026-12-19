import { Amplify } from "aws-amplify";
import { awsConfig } from "./api";

Amplify.configure({
  Auth: { Cognito: { userPoolId: awsConfig.userPoolId, userPoolClientId: awsConfig.userPoolClientId } },
});
