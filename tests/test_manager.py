"""Unit tests for Route 53 service interactions."""

import unittest
from typing import Any
from unittest.mock import patch

from botocore.exceptions import ClientError, ProfileNotFound

from aws_route53_manager.enums import RecordAction, RecordType
from aws_route53_manager.errors import InvalidAwsResponseError, Route53ManagerError
from aws_route53_manager.manager import Route53Manager
from aws_route53_manager.models import RecordChangeRequest


def zone(zone_id: str, name: str, *, private: bool | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {"Id": f"/hostedzone/{zone_id}", "Name": name}
    if private is not None:
        payload["Config"] = {"PrivateZone": private}
    return payload


def page(*zones: dict[str, Any], next_marker: tuple[str, str] | None = None) -> dict[str, Any]:
    response: dict[str, Any] = {"HostedZones": list(zones), "IsTruncated": next_marker is not None}
    if next_marker is not None:
        response["NextDNSName"], response["NextHostedZoneId"] = next_marker
    return response


class FakeRoute53Client:
    """Simple fake Route 53 client used by manager tests."""

    def __init__(self, list_responses: list[object], change_response: object = None) -> None:
        self.list_responses = list(list_responses)
        self.change_response = change_response
        self.list_calls: list[dict[str, object]] = []
        self.change_calls: list[dict[str, object]] = []

    def list_hosted_zones_by_name(self, **kwargs: object) -> object:
        self.list_calls.append(kwargs)
        return self.list_responses.pop(0)

    def change_resource_record_sets(self, **kwargs: object) -> object:
        self.change_calls.append(kwargs)
        return self.change_response


def manager_with(*list_responses: object, change_response: object = None) -> tuple[Route53Manager, FakeRoute53Client]:
    client = FakeRoute53Client(list(list_responses), change_response)
    return Route53Manager(client=client), client  # type: ignore[arg-type]


class Route53ManagerTests(unittest.TestCase):
    """Validate hosted zone selection and strict response parsing."""

    def test_list_hosted_zones_follows_pagination_and_sorts_most_specific_first(self) -> None:
        manager, client = manager_with(
            page(zone("Z1", "example.com."), next_marker=("dev.example.com.", "/hostedzone/Z2")),
            page(zone("Z2", "dev.example.com.")),
        )

        hosted_zones = manager.list_hosted_zones()

        self.assertEqual([hosted_zone.name for hosted_zone in hosted_zones], ["dev.example.com", "example.com"])
        self.assertEqual(client.list_calls[0], {"MaxItems": "100"})
        self.assertEqual(client.list_calls[1], {"MaxItems": "100", "DNSName": "dev.example.com.", "HostedZoneId": "/hostedzone/Z2"})

    def test_list_hosted_zones_rejects_malformed_responses(self) -> None:
        manager, _ = manager_with({"HostedZones": {"bad": "payload"}, "IsTruncated": False})

        with self.assertRaises(InvalidAwsResponseError):
            manager.list_hosted_zones()

    def test_list_hosted_zones_rejects_non_mapping_responses(self) -> None:
        manager, _ = manager_with(None)

        with self.assertRaises(InvalidAwsResponseError):
            manager.list_hosted_zones()

    def test_list_hosted_zones_rejects_truncated_response_without_markers(self) -> None:
        manager, _ = manager_with({"HostedZones": [], "IsTruncated": True})

        with self.assertRaises(InvalidAwsResponseError):
            manager.list_hosted_zones()

    def test_list_hosted_zones_aborts_on_repeated_pagination_marker(self) -> None:
        marker = ("example.com.", "/hostedzone/Z1")
        manager, _ = manager_with(page(next_marker=marker), page(next_marker=marker), page())

        with self.assertRaises(InvalidAwsResponseError):
            manager.list_hosted_zones()

    def test_list_hosted_zones_wraps_aws_errors(self) -> None:
        class FailingClient:
            def list_hosted_zones_by_name(self, **kwargs: object) -> object:
                raise ClientError({"Error": {"Code": "AccessDenied", "Message": "nope"}}, "ListHostedZonesByName")

        manager = Route53Manager(client=FailingClient())  # type: ignore[arg-type]

        with self.assertRaises(Route53ManagerError) as raised:
            manager.list_hosted_zones()
        self.assertIn("AccessDenied", str(raised.exception))

    def test_find_best_hosted_zone_uses_longest_matching_zone(self) -> None:
        manager, _ = manager_with(page(zone("Z1", "example.com."), zone("Z2", "dev.example.com.")))

        self.assertEqual(manager.find_best_hosted_zone("api.dev.example.com").id, "Z2")

    def test_find_best_hosted_zone_prefers_public_zone_over_private_twin(self) -> None:
        manager, _ = manager_with(page(zone("ZPRIV", "example.com.", private=True), zone("ZPUB", "example.com.", private=False)))

        self.assertEqual(manager.find_best_hosted_zone("app.example.com").id, "ZPUB")

    def test_find_best_hosted_zone_uses_sole_private_zone(self) -> None:
        manager, _ = manager_with(page(zone("ZPRIV", "internal.example.", private=True)))

        self.assertEqual(manager.find_best_hosted_zone("db.internal.example").id, "ZPRIV")

    def test_find_best_hosted_zone_refuses_ambiguous_zones(self) -> None:
        manager, _ = manager_with(page(zone("Z1", "example.com.", private=True), zone("Z2", "example.com.", private=True)))

        with self.assertRaises(Route53ManagerError) as raised:
            manager.find_best_hosted_zone("app.example.com")
        self.assertIn("Z1, Z2", str(raised.exception))

    def test_find_best_hosted_zone_raises_when_no_zone_matches(self) -> None:
        manager, _ = manager_with(page(zone("Z1", "example.com.")))

        with self.assertRaises(Route53ManagerError):
            manager.find_best_hosted_zone("app.otherdomain.com")

    def test_submit_record_change_returns_parsed_change_result(self) -> None:
        manager, client = manager_with(
            page(zone("Z1", "example.com.")),
            change_response={"ChangeInfo": {"Id": "/change/C123", "Status": "PENDING"}},
        )
        request = RecordChangeRequest(
            action=RecordAction.UPSERT,
            record_name="app.example.com",
            record_value="203.0.113.10",
            ttl=300,
            record_type=RecordType.A,
        )

        result = manager.submit_record_change(request)

        self.assertEqual(result.change_id, "C123")
        self.assertEqual(result.hosted_zone_name, "example.com")
        self.assertEqual(client.change_calls[0]["HostedZoneId"], "Z1")

    def test_submit_record_change_rejects_non_mapping_response(self) -> None:
        manager, _ = manager_with(page(zone("Z1", "example.com.")), change_response=None)
        request = RecordChangeRequest("CREATE", "app.example.com", "203.0.113.10", 300, "A")

        with self.assertRaises(InvalidAwsResponseError):
            manager.submit_record_change(request)

    def test_default_client_creation_wraps_botocore_errors(self) -> None:
        with (
            patch("aws_route53_manager.manager.boto3.client", side_effect=ProfileNotFound(profile="missing")),
            self.assertRaises(Route53ManagerError) as raised,
        ):
            Route53Manager()

        self.assertIn("missing", str(raised.exception))
