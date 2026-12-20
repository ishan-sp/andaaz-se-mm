"""Serverless only: nothing here bills while idle beyond the few bytes stored."""
from pathlib import Path

from aws_cdk import CfnOutput, Duration, RemovalPolicy, Size, Stack
from aws_cdk import aws_amplify as amplify
from aws_cdk import aws_apigatewayv2 as apigw
from aws_cdk import aws_apigatewayv2_authorizers as authorizers
from aws_cdk import aws_apigatewayv2_integrations as integrations
from aws_cdk import aws_cognito as cognito
from aws_cdk import aws_cloudwatch as cloudwatch
from aws_cdk import aws_dynamodb as dynamodb
from aws_cdk import aws_ecr_assets as assets
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from aws_cdk import aws_s3 as s3
from aws_cdk import aws_stepfunctions as sfn
from aws_cdk import aws_stepfunctions_tasks as tasks
from constructs import Construct

BACKEND = str(Path(__file__).parents[1] / "backend")
REGION = "ap-south-1"
# Inference profile ids the code calls, and the models behind them.
FAST_MODEL = "in.anthropic.claude-haiku-4-5-20251001-v1:0"
VISION_MODEL = "global.anthropic.claude-sonnet-4-6"
EMBED_MODEL = "amazon.titan-embed-image-v1"
FOUNDATION = ["anthropic.claude-haiku-4-5-20251001-v1:0", "anthropic.claude-sonnet-4-6"]
ROUTES = [("POST", "/recipes"), ("GET", "/recipes"), ("GET", "/recipes/{id}"),
           ("POST", "/recipes/{id}/process"), ("POST", "/recipes/{id}/answers"), ("GET", "/recipes/{id}/story"),
          ("GET", "/recipes/{id}/making"),
          ("POST", "/recipes/{id}/edits"), ("POST", "/recipes/{id}/ask"), ("DELETE", "/recipes/{id}"),
           ("POST", "/recipes/{id}/coach"), ("GET", "/measures"), ("PUT", "/measures/{name}")]


class AndaazStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs):
        super().__init__(scope, construct_id, **kwargs)
        web_origin = self.node.try_get_context("webOrigin") or "http://localhost:5173"
        hosting = None
        if self.node.try_get_context("hosting") == "true":
            hosting = amplify.CfnApp(
                self, "Hosting", name="andaaz-web", platform="WEB",
                custom_rules=[amplify.CfnApp.CustomRuleProperty(
                    source="</^[^.]+$/>", target="/index.html", status="200")],
                custom_headers="""customHeaders:
  - pattern: '**'
    headers:
      - key: Content-Security-Policy
        value: "default-src 'self'; connect-src 'self' https://*.execute-api.ap-south-1.amazonaws.com https://cognito-idp.ap-south-1.amazonaws.com https://*.s3.ap-south-1.amazonaws.com https://*.s3.amazonaws.com https://s3.ap-south-1.amazonaws.com; media-src 'self' blob: https://*.s3.ap-south-1.amazonaws.com https://*.s3.amazonaws.com https://s3.ap-south-1.amazonaws.com; img-src 'self' data: blob: https://*.s3.ap-south-1.amazonaws.com https://*.s3.amazonaws.com https://s3.ap-south-1.amazonaws.com; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
      - key: X-Content-Type-Options
        value: nosniff
      - key: Referrer-Policy
        value: strict-origin-when-cross-origin
""",
            )
            amplify.CfnBranch(self, "HostingBranch", app_id=hosting.attr_app_id,
                              branch_name="main", enable_auto_build=False, stage="PRODUCTION")
            web_origin = f"https://main.{hosting.attr_default_domain}"
            CfnOutput(self, "HostingAppId", value=hosting.attr_app_id)
            CfnOutput(self, "WebOrigin", value=web_origin)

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

        env = {"MEDIA_BUCKET": bucket.bucket_name, "TABLE": table.table_name}

        def core(name: str, handler: str, *, memory: int = 512, timeout: int = 60, environment=None):
            """A function from the shared backend image (API and workflow steps)."""
            return lambda_.DockerImageFunction(
                self, f"{name}Fn",
                code=lambda_.DockerImageCode.from_image_asset(
                    BACKEND, file="Dockerfile.core", cmd=[handler], platform=assets.Platform.LINUX_AMD64),
                memory_size=memory, timeout=Duration.seconds(timeout),
                environment={**env, **(environment or {})}, log_group=log_group(f"{name}Logs"),
            )

        # --- workflow steps -------------------------------------------------------
        media = lambda_.DockerImageFunction(
            self, "PrepareFn",
            code=lambda_.DockerImageCode.from_image_asset(
                BACKEND, file="Dockerfile.media", platform=assets.Platform.LINUX_AMD64),
            memory_size=3008, ephemeral_storage_size=Size.gibibytes(4), timeout=Duration.minutes(15),
            environment={"MEDIA_BUCKET": bucket.bucket_name}, log_group=log_group("PrepareLogs"),
        )
        bucket.grant_read(media, "raw/*")
        bucket.grant_put(media, "work/*")
        bucket.grant_read(media, "work/*")  # a retry checks whether its work is already done

        job_arn = f"arn:aws:transcribe:{REGION}:{self.account}:transcription-job/andaaz-*"
        transcribe_start = core("TranscribeStart", "andaaz.workflow.handle_transcribe_start")
        table.grant(transcribe_start, "dynamodb:UpdateItem")
        bucket.grant_read(transcribe_start, "work/*")  # Transcribe reads and writes as this role
        bucket.grant_put(transcribe_start, "work/*")
        transcribe_start.add_to_role_policy(iam.PolicyStatement(
            actions=["transcribe:StartTranscriptionJob"], resources=[job_arn]))
        transcribe_check = core("TranscribeCheck", "andaaz.workflow.handle_transcribe_check")
        transcribe_check.add_to_role_policy(iam.PolicyStatement(
            actions=["transcribe:GetTranscriptionJob"], resources=[job_arn]))

        fast = [f"arn:aws:bedrock:{REGION}:{self.account}:inference-profile/{FAST_MODEL}",
                f"arn:aws:bedrock:*::foundation-model/{FOUNDATION[0]}"]
        sonnet = [f"arn:aws:bedrock:{REGION}:{self.account}:inference-profile/{VISION_MODEL}",
                  f"arn:aws:bedrock:*::foundation-model/{FOUNDATION[1]}"]
        embed = [f"arn:aws:bedrock:{REGION}::foundation-model/{EMBED_MODEL}"]

        def engine(name: str, stage: str, models: list[str], *, memory: int = 1024, minutes: int = 10):
            """One engine stage: reads and writes this recipe's work files, and may call only its own models."""
            fn = core(name, "andaaz.workflow.handle_engine", memory=memory, timeout=minutes * 60,
                      environment={"FAST_MODEL": FAST_MODEL, "VISION_MODEL": VISION_MODEL, "STAGE": stage})
            bucket.grant_read(fn, "work/*")
            bucket.grant_put(fn, "work/*")
            if models:
                fn.add_to_role_policy(iam.PolicyStatement(
                    actions=["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"], resources=models))
            return fn

        annotate = engine("Annotate", "speech", [])  # plain code
        observe = engine("Observe", "vision", fast + embed, memory=1769, minutes=15)
        resolve = engine("Resolve", "resolve", sonnet, minutes=15)
        measure = engine("Measure", "measure", sonnet)
        compose = engine("Compose", "compose", sonnet)
        for fn in (resolve, measure, compose):
            table.grant(fn, "dynamodb:UpdateItem")
        table.grant(measure, "dynamodb:Query")

        publish = core("Publish", "andaaz.workflow.handle_publish")
        mark_failed = core("MarkFailed", "andaaz.workflow.handle_mark_failed")
        for fn in (publish, mark_failed):
            table.grant(fn, "dynamodb:UpdateItem")
        bucket.grant_read(publish, "work/*")

        # --- state machine --------------------------------------------------------
        def step(name, fn, result_path):
            return tasks.LambdaInvoke(self, name, lambda_function=fn,
                                      payload_response_only=True, result_path=result_path)

        failed = step("MarkFailed", mark_failed, sfn.JsonPath.DISCARD).next(sfn.Fail(self, "Failed"))
        begin = sfn.Pass(self, "Begin", parameters={
            "sub.$": "$.sub", "recipeId.$": "$.recipeId", "title.$": "$.title", "languages.$": "$.languages",
            "execution.$": "$$.Execution.Name"})
        prepare = step("Prepare", media, "$.prepared")
        start_job = step("StartTranscribe", transcribe_start, "$.transcribe")
        wait = sfn.Wait(self, "WaitForTranscribe", time=sfn.WaitTime.duration(Duration.seconds(10)))
        check = step("CheckTranscribe", transcribe_check, "$.transcribe")

        def engine_step(name, fn):
            state = step(name, fn, sfn.JsonPath.DISCARD)
            state.add_retry(errors=["Rejected"], max_attempts=0)
            state.add_retry(errors=[sfn.Errors.TASKS_FAILED], interval=Duration.seconds(10), max_attempts=1)
            return state

        speech, watch = engine_step("Annotate", annotate), engine_step("Observe", observe)
        # Losing one half still leaves a recipe. Resolve fails only if both are missing.
        no_speech, no_video = sfn.Pass(self, "SpeechUnavailable"), sfn.Pass(self, "VideoUnavailable")
        for state in (start_job, check, speech):
            state.add_catch(no_speech, result_path=sfn.JsonPath.DISCARD)
        watch.add_catch(no_video, result_path=sfn.JsonPath.DISCARD)
        transcribed = sfn.Condition.string_equals("$.transcribe.status", "COMPLETED")
        listen = (sfn.Choice(self, "HasSound?")
                  .when(sfn.Condition.boolean_equals("$.prepared.hasAudio", True), start_job)
                  .otherwise(speech))
        start_job.next(sfn.Choice(self, "AlreadyTranscribed?").when(transcribed, speech).otherwise(wait))
        wait.next(check).next(sfn.Choice(self, "Transcribed?").when(transcribed, speech).otherwise(wait))
        both = sfn.Parallel(self, "ListenAndWatch", result_path=sfn.JsonPath.DISCARD)
        both.branch(listen).branch(watch)

        rest = [engine_step("Resolve", resolve), engine_step("Measure", measure), engine_step("Compose", compose),
                step("Publish", publish, sfn.JsonPath.DISCARD)]
        for state in (prepare, both, *rest):
            state.add_catch(failed, result_path="$.error")
        definition = begin.next(prepare).next(both)
        for state in rest:
            definition = definition.next(state)
        machine = sfn.StateMachine(
            self, "Pipeline", definition_body=sfn.DefinitionBody.from_chainable(definition),
            timeout=Duration.minutes(60),
            logs=sfn.LogOptions(destination=log_group("PipelineLogs"), level=sfn.LogLevel.ERROR,
                                include_execution_data=False))
        machine.metric_failed(period=Duration.minutes(5)).create_alarm(
            self, "PipelineFailures", threshold=1, evaluation_periods=1,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
        )

        # --- API ------------------------------------------------------------------
        api_fn = core("Api", "andaaz.api.handler.handler", timeout=25,
                      environment={"STATE_MACHINE_ARN": machine.state_machine_arn, "FAST_MODEL": FAST_MODEL})
        table.grant(api_fn, "dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:Query",
                    "dynamodb:UpdateItem", "dynamodb:DeleteItem")
        bucket.grant_put(api_fn, "raw/*")
        bucket.grant_read(api_fn, "raw/*")
        bucket.grant_read(api_fn, "work/*")
        bucket.grant_delete(api_fn, "raw/*")
        bucket.grant_delete(api_fn, "work/*")
        api_fn.add_to_role_policy(iam.PolicyStatement(
            actions=["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
            resources=fast + sonnet + embed,  # questions, finding a moment, and comparing photos
        ))
        machine.grant_start_execution(api_fn)

        api = apigw.HttpApi(
            self, "Api",
            default_authorizer=authorizers.HttpUserPoolAuthorizer("Auth", users, user_pool_clients=[client]),
            cors_preflight=apigw.CorsPreflightOptions(
                allow_origins=[web_origin], allow_headers=["authorization", "content-type"],
                allow_methods=[apigw.CorsHttpMethod.ANY]),
        )
        integration = integrations.HttpLambdaIntegration("ApiFn", api_fn)
        for method, path in ROUTES:
            api.add_routes(path=path, methods=[apigw.HttpMethod(method)], integration=integration)
        api.default_stage.node.default_child.default_route_settings = apigw.CfnStage.RouteSettingsProperty(
            throttling_rate_limit=10, throttling_burst_limit=20)

        for name, value in {"ApiUrl": api.url, "UserPoolId": users.user_pool_id,
                            "UserPoolClientId": client.user_pool_client_id, "StateMachineArn": machine.state_machine_arn,
                            "MediaBucket": bucket.bucket_name, "TableName": table.table_name}.items():
            CfnOutput(self, name, value=value)
