---
name: pull-request-creator
description: Use simple language to write the description of PR requests
---

## Short and simple

The PR description should be short and simple. For example

```

## Proposed Changes

This PR is introducing the endpoint GET /news to allow users to query for the news sources they have subscribed to. To achieve that this PR:

- Introduces the `GET /news` endpoint along with pagination rules
- Introduces the <NAME> in service layer to allow for paginated queries
- Introduces the <NAME> in data access layer to allow database access
- Adds tests for the above
```


## Format

When asked, print the PR description in markdown format
