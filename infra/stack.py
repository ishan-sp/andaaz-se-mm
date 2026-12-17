"""Serverless only: nothing here bills while idle beyond the few bytes stored."""
from pathlib import Path

from aws_cdk import CfnOutput, Duration, RemovalPolicy, Size, Stack
from aws_cdk import aws_apigatewayv2 as apigw
from aws_cdk import aws_apigatewayv2_authorizers as authorizers
from aws_cdk import aws_apigatewayv2_integrations as integrations
from aws_cdk import aws_cognito as cognito
from aws_cdk import aws_dynamodb as dynamodb
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from aws_cdk import aws_s3 as s3
from constructs import Construct

BACKEND = str(Path(__file__).parents[1] / "backend")


class AndaazStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs):
        super().__init__(scope, construct_id, **kwargs)
        web_origin = self.node.try_get_context("webOrigin") or "http://localhost:5173"

        bucket = s3.Bucket(
            self, "Media",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            enforce_ssl=True,
            removal_policy=RemovalPolicy.DESTROY,
            lifecycle_rules=[
                s3.LifecycleRule(prefix="raw/", expiration=Duration.days(30),
                                 abort_incomplete_multipart_upload_after=Duration.days(1)),
                s3.LifecycleRule(prefix="work/", expiration=Duration.days(30)),
            ],
            cors=[s3.CorsRule(allowed_origins=[web_origin], allowed_headers=["*"],
                              allowed_methods=[s3.HttpMethods.GET, s3.HttpMethods.POST])],
        )

        table = dynamodb.Table(
            self, "Table",
            partition_key=dynamodb.Attribute(name="PK", type=dynamodb.AttributeType.STRING),
            sort_key=dynamodb.Attribute(name="SK", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            point_in_time_recovery_specification=dynamodb.PointInTimeRecoverySpecification(
                point_in_time_recovery_enabled=True),
            removal_policy=RemovalPolicy.DESTROY,
        )

        users = cognito.UserPool(
            self, "Users",
            self_sign_up_enabled=True,
            sign_in_aliases=cognito.SignInAliases(email=True),
            password_policy=cognito.PasswordPolicy(min_length=10),
            removal_policy=RemovalPolicy.DESTROY,
        )
        client = users.add_client("Web", auth_flows=cognito.AuthFlow(user_srp=True),
                                  prevent_user_existence_errors=True)

        def log_group(name: str) -> logs.LogGroup:
            return logs.LogGroup(self, name, retention=logs.RetentionDays.ONE_WEEK,
                                 removal_policy=RemovalPolicy.DESTROY)

        media = lambda_.DockerImageFunction(
            self, "Prepare",
            code=lambda_.DockerImageCode.from_image_asset(BACKEND, file="Dockerfile.media"),
            memory_size=3008,
            ephemeral_storage_size=Size.gibibytes(4),
            timeout=Duration.minutes(15),
            environment={"MEDIA_BUCKET": bucket.bucket_name},
            log_group=log_group("PrepareLogs"),
        )
        bucket.grant_read(media, "raw/*")
        bucket.grant_put(media, "work/*")

        # Person B replaces this placeholder with the real API handler.
        health = lambda_.Function(
            self, "Health",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="index.handler",
            code=lambda_.Code.from_inline("def handler(e, c):\n    return {'statusCode': 200, 'body': 'ok'}\n"),
            log_group=log_group("HealthLogs"),
        )
        api = apigw.HttpApi(
            self, "Api",
            default_authorizer=authorizers.HttpUserPoolAuthorizer("Auth", users, user_pool_clients=[client]),
            cors_preflight=apigw.CorsPreflightOptions(
                allow_origins=[web_origin], allow_headers=["authorization", "content-type"],
                allow_methods=[apigw.CorsHttpMethod.ANY]),
        )
        api.add_routes(path="/health", methods=[apigw.HttpMethod.GET],
                       integration=integrations.HttpLambdaIntegration("HealthFn", health))
        api.default_stage.node.default_child.default_route_settings = apigw.CfnStage.RouteSettingsProperty(
            throttling_rate_limit=10, throttling_burst_limit=20)

        for name, value in {"ApiUrl": api.url, "UserPoolId": users.user_pool_id,
                            "UserPoolClientId": client.user_pool_client_id,
                            "MediaBucket": bucket.bucket_name, "TableName": table.table_name}.items():
            CfnOutput(self, name, value=value)
