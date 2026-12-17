import aws_cdk as cdk

from stack import AndaazStack

app = cdk.App()
AndaazStack(app, "andaaz", env=cdk.Environment(region="ap-south-1"))
cdk.Tags.of(app).add("project", "andaaz")
app.synth()
