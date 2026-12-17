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
