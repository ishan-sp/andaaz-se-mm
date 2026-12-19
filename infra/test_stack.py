import json
import aws_cdk as cdk
import pytest
from aws_cdk.assertions import Match, Template

from stack import AndaazStack


@pytest.fixture(scope="module")
def template():
    return Template.from_stack(AndaazStack(cdk.App(), "Test"))


def test_media_bucket_is_private_encrypted_tls_only_and_expires(template):
    template.has_resource_properties("AWS::S3::Bucket", {
        "PublicAccessBlockConfiguration": {"BlockPublicAcls": True, "BlockPublicPolicy": True,
                                           "IgnorePublicAcls": True, "RestrictPublicBuckets": True},
        "BucketEncryption": Match.any_value(),
        "LifecycleConfiguration": {"Rules": Match.array_with(
            [Match.object_like({"Prefix": "raw/", "ExpirationInDays": 30})])},
    })
    template.has_resource_properties("AWS::S3::BucketPolicy", {"PolicyDocument": {"Statement": Match.array_with(
        [Match.object_like({"Effect": "Deny", "Condition": {"Bool": {"aws:SecureTransport": "false"}}})])}})


def test_every_route_requires_a_signed_in_user(template):
    routes = template.find_resources("AWS::ApiGatewayV2::Route")
    assert routes
    assert all(r["Properties"]["AuthorizationType"] == "JWT" for r in routes.values())


def test_api_is_throttled_and_logs_expire(template):
    template.has_resource_properties("AWS::ApiGatewayV2::Stage", {
        "DefaultRouteSettings": {"ThrottlingRateLimit": 10, "ThrottlingBurstLimit": 20}})
    for group in template.find_resources("AWS::Logs::LogGroup").values():
        assert group["Properties"]["RetentionInDays"] == 7


@pytest.mark.parametrize("kind", ["AWS::EC2::NatGateway", "AWS::EC2::Instance", "AWS::RDS::DBInstance",
                                  "AWS::ElasticLoadBalancingV2::LoadBalancer", "AWS::KMS::Key"])
def test_nothing_that_bills_by_the_hour(template, kind):
    template.resource_count_is(kind, 0)


def test_media_function_can_only_read_raw_and_write_work(template):
    statements = [s for p in template.find_resources("AWS::IAM::Policy").values()
                  for s in p["Properties"]["PolicyDocument"]["Statement"]]
    text = str(statements)
    assert "/raw/*" in text and "/work/*" in text
    assert "s3:*" not in text


def test_state_machine_runs_the_pipeline_with_a_time_limit_and_a_failure_path(template):
    machines = list(template.find_resources("AWS::StepFunctions::StateMachine").values())
    assert len(machines) == 1
    definition = str(machines[0]["Properties"]["DefinitionString"])
    for step in ("Prepare", "StartTranscribe", "CheckTranscribe", "Annotate", "Observe", "Resolve", "Measure", "Compose",
                 "Publish", "MarkFailed", "ListenAndWatch", "SpeechUnavailable", "VideoUnavailable"):
        assert step in definition
    assert "TimeoutSeconds" in definition


def test_every_recipe_route_exists_and_the_health_placeholder_is_gone(template):
    keys = {r["Properties"]["RouteKey"] for r in template.find_resources("AWS::ApiGatewayV2::Route").values()}
    assert keys == {"GET /recipes/{id}/story", "GET /recipes/{id}/making", "POST /recipes/{id}/edits",
                    "POST /recipes/{id}/ask", "POST /recipes", "GET /recipes", "GET /recipes/{id}", "POST /recipes/{id}/process",
                    "POST /recipes/{id}/answers", "DELETE /recipes/{id}", "POST /recipes/{id}/coach",
                    "GET /measures", "PUT /measures/{name}"}


def test_each_stage_may_call_only_its_own_models(template):
    allowed = {}
    for name, p in template.find_resources("AWS::IAM::Policy").items():
        for s in p["Properties"]["PolicyDocument"]["Statement"]:
            actions = [s["Action"]] if isinstance(s["Action"], str) else s["Action"]
            assert "bedrock:*" not in actions
            if "bedrock:InvokeModel" in actions:
                assert s["Resource"] != "*"
                text = str(s["Resource"])
                stage = next(k for k in ("Annotate", "Observe", "Resolve", "Measure", "Compose", "Api") if k in name)
                allowed[stage] = {m for m in ("haiku-4-5", "sonnet-4-6", "titan-embed-image") if m in text}
    assert allowed == {"Annotate": {"haiku-4-5"}, "Observe": {"haiku-4-5", "titan-embed-image"},
                       "Resolve": {"sonnet-4-6", "titan-embed-image"}, "Measure": {"sonnet-4-6"},
                       "Compose": {"sonnet-4-6"}, "Api": {"haiku-4-5", "sonnet-4-6", "titan-embed-image"}}


def test_functions_have_the_settings_they_need(template):
    fns = template.find_resources("AWS::Lambda::Function")
    api = [f for f in fns.values() if "TABLE" in f["Properties"].get("Environment", {}).get("Variables", {})
           and "STATE_MACHINE_ARN" in f["Properties"]["Environment"]["Variables"]]
    assert api, "the API function needs TABLE, MEDIA_BUCKET and STATE_MACHINE_ARN"
    found = {f["Properties"]["Environment"]["Variables"].get("STAGE") for f in fns.values()
             if "Environment" in f["Properties"]} - {None}
    assert found == {"speech", "vision", "resolve", "measure", "compose"}


def test_steps_receive_the_workflow_state_not_a_literal_string(template):
    machine = list(template.find_resources("AWS::StepFunctions::StateMachine").values())[0]
    definition = json.dumps(machine["Properties"]["DefinitionString"])
    assert '\\"Parameters\\":\\"$\\"' not in definition.replace(" ", "")


def test_pipeline_failures_have_an_alarm_without_logging_execution_payloads(template):
    template.has_resource_properties("AWS::CloudWatch::Alarm", {
        "Namespace": "AWS/States", "MetricName": "ExecutionsFailed", "Threshold": 1,
        "TreatMissingData": "notBreaching",
    })
    template.has_resource_properties("AWS::StepFunctions::StateMachine", {
        "LoggingConfiguration": {"IncludeExecutionData": False, "Level": "ERROR"},
    })


def test_hosting_uses_its_own_origin_and_a_content_security_policy():
    hosted = Template.from_stack(AndaazStack(cdk.App(context={"hosting": "true"}), "Hosted"))
    hosted.resource_count_is("AWS::Amplify::App", 1)
    hosted.has_resource_properties("AWS::Amplify::App", {
        "CustomHeaders": Match.string_like_regexp("Content-Security-Policy"),
    })
    for kind in ("AWS::ApiGatewayV2::Api", "AWS::S3::Bucket"):
        resources = hosted.find_resources(kind)
        assert "localhost" not in str(resources)
        assert "DefaultDomain" in str(resources)
