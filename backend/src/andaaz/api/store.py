"""DynamoDB storage for recipes and per-user processing limits."""

from datetime import UTC, datetime
from decimal import Decimal

from boto3.dynamodb.conditions import Key


class Conflict(Exception):
    """The recipe changed or cannot be edited in its current state."""


class DailyLimit(Exception):
    """The user has already reserved five runs today."""


def recipe_key(sub: str, recipe_id: str) -> dict:
    return {"PK": f"USER#{sub}", "SK": f"RECIPE#{recipe_id}"}


class RecipeStore:
    def __init__(self, table):
        self.table = table
        self.client = table.meta.client

    def create(self, sub: str, recipe_id: str, title: str, languages: list[str]) -> None:
        self.table.put_item(Item={
            **recipe_key(sub, recipe_id),
            "title": title,
            "languages": languages,
            "status": "CREATED",
            "version": 0,
            "consentedAt": datetime.now(UTC).isoformat(),
        }, ConditionExpression="attribute_not_exists(PK)")

    def get(self, sub: str, recipe_id: str) -> dict | None:
        return self.table.get_item(Key=recipe_key(sub, recipe_id), ConsistentRead=True).get("Item")

    def list(self, sub: str):
        yield from self._list_prefix(sub, "RECIPE#")

    def _list_prefix(self, sub: str, prefix: str):
        pages = self.client.get_paginator("query").paginate(
            TableName=self.table.name,
            KeyConditionExpression=Key("PK").eq(f"USER#{sub}") & Key("SK").begins_with(prefix),
        )
        for page in pages:
            yield from page.get("Items", [])

    def save_measure(self, sub: str, name: str, millilitres: float) -> None:
        self.table.put_item(Item={
            "PK": f"USER#{sub}", "SK": f"MEASURE#{name}", "millilitres": Decimal(str(millilitres)),
        })

    def measures(self, sub: str) -> dict[str, float]:
        return {
            item["SK"].removeprefix("MEASURE#"): float(item["millilitres"])
            for item in self._list_prefix(sub, "MEASURE#")
        }

    def reserve_coaching(self, sub: str, day: str) -> None:
        try:
            self.table.update_item(
                Key={"PK": f"USER#{sub}", "SK": f"COACH#{day}"},
                ConditionExpression="attribute_not_exists(runs) OR runs < :limit",
                UpdateExpression="ADD runs :one",
                ExpressionAttributeValues={":limit": 5, ":one": 1},
            )
        except self.client.exceptions.ConditionalCheckFailedException as exc:
            raise DailyLimit from exc

    def reserve_run(self, sub: str, recipe_id: str, day: str, attempt: str, again: bool = False) -> None:
        quota_key = {"PK": f"USER#{sub}", "SK": f"RUNS#{day}"}
        try:
            self.client.transact_write_items(TransactItems=[
                {"Update": {
                    "TableName": self.table.name,
                    "Key": recipe_key(sub, recipe_id),
                    "ConditionExpression": "#status IN (:created, :failed, :again) AND attribute_not_exists(deleting)",
                    "UpdateExpression": "SET #status = :processing, attempt = :attempt, startPending = :pending, stage = :prepare, startedAt = :now",
                    "ExpressionAttributeNames": {"#status": "status"},
                    "ExpressionAttributeValues": {
                        ":created": "CREATED", ":failed": "FAILED", ":again": "READY" if again else "FAILED", ":processing": "PROCESSING",
                        ":attempt": attempt, ":pending": True, ":prepare": "PREPARE",
                        ":now": datetime.now(UTC).isoformat(),
                    },
                }},
                {"Update": {
                    "TableName": self.table.name,
                    "Key": quota_key,
                    "ConditionExpression": "attribute_not_exists(runs) OR runs < :limit",
                    "UpdateExpression": "ADD runs :one",
                    "ExpressionAttributeValues": {":limit": 5, ":one": 1},
                }},
            ])
        except self.client.exceptions.TransactionCanceledException as exc:
            reasons = exc.response.get("CancellationReasons", [])
            if reasons and any(reason["Code"] not in ("None", "ConditionalCheckFailed", "TransactionConflict")
                               for reason in reasons):
                raise
            item = self.get(sub, recipe_id)
            if not item or item.get("deleting") or item["status"] not in ("CREATED", "FAILED"):
                raise Conflict from exc
            quota = self.table.get_item(Key=quota_key, ConsistentRead=True).get("Item", {})
            if quota.get("runs", 0) >= 5:
                raise DailyLimit from exc
            raise Conflict from exc

    def finish_start(self, sub: str, recipe_id: str, attempt: str, *, failed: bool = False) -> None:
        values = {":attempt": attempt, ":processing": "PROCESSING"}
        update = "REMOVE startPending"
        if failed:
            update = "SET #status = :failed REMOVE startPending"
            values[":failed"] = "FAILED"
        try:
            self.table.update_item(
                Key=recipe_key(sub, recipe_id),
                ConditionExpression="#status = :processing AND attempt = :attempt AND attribute_exists(startPending)",
                UpdateExpression=update,
                ExpressionAttributeNames={"#status": "status"},
                ExpressionAttributeValues=values,
            )
        except self.client.exceptions.ConditionalCheckFailedException:
            # Another request acknowledged the same start, or the workflow already advanced.
            return

    def save_answer(self, sub: str, recipe_id: str, version: int, recipe_json: str) -> None:
        self._conditional_update(
            sub, recipe_id,
            ConditionExpression="#status = :ready AND version = :version AND attribute_not_exists(deleting)",
            UpdateExpression="SET recipe = :recipe, version = version + :one",
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues={":ready": "READY", ":version": version, ":recipe": recipe_json, ":one": 1},
        )

    def save_edits(self, sub: str, recipe_id: str, version: int, recipe: str, edits: str, revision: int,
                   keys: str) -> None:
        self._conditional_update(
            sub, recipe_id,
            ConditionExpression="#status = :ready AND version = :version AND attribute_not_exists(deleting)",
            UpdateExpression="SET recipe = :recipe, edits = :edits, revision = :revision, editKeys = :keys, "
                             "version = version + :one",
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues={":ready": "READY", ":version": version, ":recipe": recipe, ":edits": edits,
                                       ":revision": revision, ":keys": keys, ":one": 1},
        )

    def count_ask(self, sub: str, recipe_id: str, limit: int) -> bool:
        """Counts one paid question. False once the limit is reached."""
        try:
            self._conditional_update(
                sub, recipe_id, ConditionExpression="attribute_exists(PK) AND (attribute_not_exists(asks) OR asks < :limit)",
                UpdateExpression="ADD asks :one", ExpressionAttributeValues={":one": 1, ":limit": limit})
        except Conflict:
            return False
        return True

    def begin_delete(self, sub: str, recipe_id: str) -> None:
        self._conditional_update(
            sub, recipe_id,
            ConditionExpression="attribute_exists(PK) AND #status <> :processing",
            UpdateExpression="SET deleting = :yes",
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues={":processing": "PROCESSING", ":yes": True},
        )

    def delete(self, sub: str, recipe_id: str) -> None:
        self.table.delete_item(Key=recipe_key(sub, recipe_id))

    def _conditional_update(self, sub: str, recipe_id: str, **kwargs) -> None:
        try:
            self.table.update_item(Key=recipe_key(sub, recipe_id), **kwargs)
        except self.client.exceptions.ConditionalCheckFailedException as exc:
            raise Conflict from exc
