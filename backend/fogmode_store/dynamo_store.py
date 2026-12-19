"""Amazon DynamoDB JourneyStore (4 PAY_PER_REQUEST tables, Decimal codec, paginated scans)."""

from __future__ import annotations

import math
import os
import time
from decimal import Decimal
from typing import Any

from fogmode_core.constants import OBSERVATION_TTL_DAYS

from fogmode_store.protocol import ConditionalUpdateError

WEATHER_PREFIX = "__WEATHER__#"
RESERVED_PREFIX = "__"


def to_ddb(value: Any) -> Any:
    """Recursively convert Python floats to Decimal and reject NaN/Infinity."""
    if isinstance(value, bool) or value is None or isinstance(value, (str, int, Decimal)):
        return value
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            raise ValueError(f"Non-finite float cannot be stored in DynamoDB: {value}")
        return Decimal(str(round(value, 6)))
    if isinstance(value, list):
        return [to_ddb(v) for v in value]
    if isinstance(value, tuple):
        return [to_ddb(v) for v in value]
    if isinstance(value, dict):
        return {str(k): to_ddb(v) for k, v in value.items()}
    raise TypeError(f"Unsupported type for DynamoDB serialization: {type(value).__name__}")


def from_ddb(value: Any) -> Any:
    """Recursively convert DynamoDB Decimals back into JSON-native ints/floats."""
    if isinstance(value, Decimal):
        if value % 1 == 0:
            return int(value)
        return float(value)
    if isinstance(value, list):
        return [from_ddb(v) for v in value]
    if isinstance(value, dict):
        return {k: from_ddb(v) for k, v in value.items()}
    return value


class DynamoStore:
    mode = "dynamodb"

    def __init__(
        self,
        journeys_table: str | None = None,
        observations_table: str | None = None,
        alert_state_table: str | None = None,
        alerts_table: str | None = None,
        resource: Any | None = None,
    ) -> None:
        if resource is None:
            import boto3  # preinstalled in AWS Lambda Python 3.11 runtime

            resource = boto3.resource("dynamodb")
        self._ddb = resource
        self._journeys = resource.Table(journeys_table or os.environ["TABLE_JOURNEYS"])
        self._observations = resource.Table(
            observations_table or os.environ["TABLE_OBSERVATIONS"]
        )
        self._alert_state = resource.Table(alert_state_table or os.environ["TABLE_ALERT_STATE"])
        self._alerts = resource.Table(alerts_table or os.environ["TABLE_ALERTS"])

    def put_journey(self, journey: dict[str, Any]) -> None:
        self._journeys.put_item(Item=to_ddb(journey))

    def put_journey_if_tick_matches(
        self, journey: dict[str, Any], expected_tick: int
    ) -> None:
        from boto3.dynamodb.conditions import Attr
        from botocore.exceptions import ClientError

        try:
            self._journeys.put_item(
                Item=to_ddb(journey),
                ConditionExpression=Attr("replay_tick").eq(expected_tick),
            )
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                raise ConditionalUpdateError(
                    f"Journey {journey['journey_id']} replay_tick changed concurrently"
                ) from exc
            raise

    def get_journey(self, journey_id: str) -> dict[str, Any] | None:
        resp = self._journeys.get_item(Key={"journey_id": journey_id})
        item = resp.get("Item")
        return from_ddb(item) if item is not None else None

    def _paginated_scan(self, table: Any, filter_expr: Any, limit: int) -> list[dict[str, Any]]:
        """Paginate Scan so DynamoDB's pre-filter Limit never drops valid matching rows."""
        matches: list[dict[str, Any]] = []
        kwargs: dict[str, Any] = {"FilterExpression": filter_expr}
        while len(matches) < limit:
            resp = table.scan(**kwargs)
            matches.extend(from_ddb(item) for item in resp.get("Items", []))
            last_key = resp.get("LastEvaluatedKey")
            if not last_key:
                break
            kwargs["ExclusiveStartKey"] = last_key
        return matches[:limit]

    def list_journeys(self, limit: int = 100) -> list[dict[str, Any]]:
        from boto3.dynamodb.conditions import Attr

        rows = self._paginated_scan(
            self._journeys, ~Attr("journey_id").begins_with(RESERVED_PREFIX), limit
        )
        rows.sort(key=lambda r: str(r.get("created_at_utc", "")), reverse=True)
        return rows

    def delete_journey(self, journey_id: str) -> None:
        self._journeys.delete_item(Key={"journey_id": journey_id})
        self.delete_alert_state(journey_id, 0)
        self.delete_alerts_for_journey(journey_id)

    def list_due_journeys(self, now_utc_iso: str, limit: int = 50) -> list[dict[str, Any]]:
        from boto3.dynamodb.conditions import Attr

        # Scale-out path: replace Scan with sparse GSI on (eval_bucket, next_eval_at_utc).
        expr = (~Attr("journey_id").begins_with(RESERVED_PREFIX)) & (
            Attr("next_eval_at_utc").lte(now_utc_iso)
        )
        rows = self._paginated_scan(self._journeys, expr, limit)
        rows.sort(key=lambda r: str(r.get("next_eval_at_utc", "")))
        return rows

    def put_observation(self, obs: dict[str, Any]) -> None:
        item = dict(obs)
        item["expires_at"] = int(time.time()) + OBSERVATION_TTL_DAYS * 86400
        self._observations.put_item(Item=to_ddb(item))

    def list_observations(self, train_key: str, limit: int = 100) -> list[dict[str, Any]]:
        from boto3.dynamodb.conditions import Key

        resp = self._observations.query(
            KeyConditionExpression=Key("train_key").eq(train_key),
            ScanIndexForward=True,
            Limit=limit,
        )
        return [from_ddb(item) for item in resp.get("Items", [])]

    def delete_observations(self, train_key: str) -> int:
        rows = self.list_observations(train_key, limit=500)
        with self._observations.batch_writer() as batch:
            for row in rows:
                batch.delete_item(
                    Key={
                        "train_key": train_key,
                        "observed_at_utc": str(row["observed_at_utc"]),
                    }
                )
        return len(rows)

    def get_alert_state(
        self, journey_id: str, connection_index: int = 0
    ) -> dict[str, Any] | None:
        resp = self._alert_state.get_item(
            Key={"journey_id": journey_id, "connection_index": connection_index}
        )
        item = resp.get("Item")
        return from_ddb(item) if item is not None else None

    def put_alert_state(self, state: dict[str, Any]) -> None:
        self._alert_state.put_item(Item=to_ddb(state))

    def delete_alert_state(self, journey_id: str, connection_index: int = 0) -> None:
        self._alert_state.delete_item(
            Key={"journey_id": journey_id, "connection_index": connection_index}
        )

    def put_alert(self, alert: dict[str, Any]) -> None:
        self._alerts.put_item(Item=to_ddb(alert))

    def list_alerts(
        self, journey_id: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        from boto3.dynamodb.conditions import Attr, Key

        if journey_id is not None:
            resp = self._alerts.query(
                KeyConditionExpression=Key("journey_id").eq(journey_id),
                ScanIndexForward=False,
                Limit=limit,
            )
            return [from_ddb(item) for item in resp.get("Items", [])]
        rows = self._paginated_scan(self._alerts, Attr("journey_id").exists(), limit)
        rows.sort(key=lambda r: str(r.get("sk_ts_id", "")), reverse=True)
        return rows[:limit]

    def ack_alert(
        self, journey_id: str, sk_ts_id: str, ack_at_utc: str
    ) -> dict[str, Any] | None:
        from botocore.exceptions import ClientError

        try:
            resp = self._alerts.update_item(
                Key={"journey_id": journey_id, "sk_ts_id": sk_ts_id},
                UpdateExpression="SET acknowledged_at_utc = :ts",
                ConditionExpression="attribute_exists(journey_id)",
                ExpressionAttributeValues={":ts": ack_at_utc},
                ReturnValues="ALL_NEW",
            )
            return from_ddb(resp["Attributes"])
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                return None
            raise

    def resolve_open_alerts(self, journey_id: str, resolved_at_utc: str) -> int:
        rows = self.list_alerts(journey_id=journey_id, limit=200)
        count = 0
        for row in rows:
            if row.get("resolved_at_utc") is None:
                self._alerts.update_item(
                    Key={"journey_id": journey_id, "sk_ts_id": str(row["sk_ts_id"])},
                    UpdateExpression="SET resolved_at_utc = :ts",
                    ExpressionAttributeValues={":ts": resolved_at_utc},
                )
                count += 1
        return count

    def delete_alerts_for_journey(self, journey_id: str) -> int:
        rows = self.list_alerts(journey_id=journey_id, limit=200)
        with self._alerts.batch_writer() as batch:
            for row in rows:
                batch.delete_item(
                    Key={"journey_id": journey_id, "sk_ts_id": str(row["sk_ts_id"])}
                )
        return len(rows)

    def get_weather_cache(self, station_code: str) -> dict[str, Any] | None:
        item = self.get_journey(f"{WEATHER_PREFIX}{station_code.upper()}")
        return item

    def put_weather_cache(self, reading: dict[str, Any]) -> None:
        item = dict(reading)
        item["journey_id"] = f"{WEATHER_PREFIX}{str(reading['station_code']).upper()}"
        self.put_journey(item)
