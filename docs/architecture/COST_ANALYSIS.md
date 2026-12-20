# What it costs

## One video

Measured on live runs. Model costs come from the token counts of every call. Transcribe is length times price.

| Part | Cucumber poha, 3 min 48 s | Dragon fruit halwa, 6 min 5 s |
|---|---|---|
| Transcribe | $0.02 | $0.04 |
| Scan (Haiku) | $0.13 | $0.22 |
| Read and close looks (Sonnet) | $0.29 | $0.35 |
| Amounts nobody said (Sonnet) | $0.06 | $0.12 |
| Writing (Sonnet, Haiku) | $0.05 | $0.04 |
| **Total** | **about $0.55** | **about $0.76** |
| Time to finish | 3 min 13 s | 3 min 28 s |

The gongura pulihora example (4 min 26 s, 17 foods, live) cost more: $0.17 scan, $0.34 reading, $0.32 amounts, $0.06 writing and
about $0.03 for Transcribe, so **about $0.91** in 5 min 8 s. Many foods with no spoken amount make the amounts stage dearer.

The old engine spent $0.86 on models and 58 calls for the poha. The new one spends about $0.53 and 15 calls.

Lambda, Step Functions, S3, DynamoDB and API Gateway add well under a cent for each video, by estimate.

## The most it can cost

| Stage | Limit |
|---|---|
| Speech | $0.01 |
| Scan | $0.75 |
| Read, close looks | $1.60 |
| Amounts | $0.40 |
| Writing | $0.40 |
| Transcribe, 20 minutes (the longest video taken) | $0.12 |
| **Most** | **$3.28** |

- That is under the $4 limit. What a failed try spent counts towards the stage's limit, so retries do not start again from zero.
- At about 12 cents a minute, a 20-minute video should cost around $2.50. **This is an estimate. None that long was run.**
- A person can start five readings a day.

## Prices used (Mumbai)

| Service | Price | Where from |
|---|---|---|
| Transcribe, batch | $0.0001 a second | AWS Pricing API |
| Claude Haiku 4.5 | $1.10 in, $5.50 out, per million tokens | Set in the code |
| Claude Sonnet 4.6 | $3 in, $15 out, per million tokens | Set in the code |

## What the experiments cost (limit: $6)

| What | Cost |
|---|---|
| Trials before the new design, the tests that chose it, local poha and gajar runs | about $2.44 |
| Poha, live, version 3.1 | $0.55 |
| Kannada video, live, version 3.1 | $0.76 |
| Kannada video, local, from the saved scan, version 3.2 | $0.54 |
| Poha, local, from the saved scan, version 3.2 | $0.39 |
| Poha, live, version 3.2 | $0.55 |
| **Total** | **about $5.23** |

Later on 20 December: three more poha runs ($1.48) and the gongura example (about $0.91).

These come from our own counters, not the bill. AWS Billing shows the final figure a day or so later.

## When nobody uses it

Nothing runs. There is no server, database instance, NAT gateway or reserved capacity. What is left is storage: videos and working
files are deleted after 30 days.
