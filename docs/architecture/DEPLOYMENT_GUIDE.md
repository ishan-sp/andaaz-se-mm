# Deploying

Needs Docker running, Node 22, Python 3.12, and AWS credentials for the account. Region: ap-south-1 (Mumbai).

```bash
# 1. Everything offline first. It costs nothing.
cd backend && python -m pytest -q
cd ../infra && ../backend/.venv/Scripts/python -m pytest -q
cd ../web && npx tsc --noEmit && npx vitest run src
python ../evals/bench.py            # with the backend's Python

# 2. The stack: Lambda, Step Functions, S3, DynamoDB, Cognito, API Gateway, Amplify app
cd ../infra && source ../backend/.venv/Scripts/activate
npx aws-cdk@2 deploy andaaz -c hosting=true --require-approval never

# 3. The website. Keep --demo, or the demo video disappears.
# web/public/sample/gongura/gongura.mp4 is not in Git. Without it, that example goes live with no video.
PYTHONUTF8=1 python publish_web.py --demo path/to/demo.mp4
```

Try it locally without AWS: `cd backend && python -m andaaz.local`, then open http://127.0.0.1:5180.

## After a change to the engine

- Raise `ENGINE` in `stages.py` if a stage would answer differently. A changed prompt is noticed by itself.
- Raise `SCHEMA_VERSION` in `contracts.py` only if older recipes deserve a new reading. Their owners then see "Read it again". It
  costs a full reading each time, so it is never automatic. Their answers and corrections start over.

## Going back

`git checkout <commit>` and repeat steps 2 and 3. Recipes stay readable: the older engine reads the same files. The table, the
user pool and the bucket are never replaced by a deployment.

## What to watch

- Each stage writes one log line with its cost and time. `"stage": "resolve"` is the dear one.
- A user can start five readings a day. The stack has no budget alarm; set one in AWS Budgets.
- Nothing in the stack bills while idle, apart from stored files. Recordings and work files are deleted after 30 days.
