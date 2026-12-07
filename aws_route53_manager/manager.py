"""AWS Route 53 service operations."""

import logging
from collections.abc import Mapping
from typing import TYPE_CHECKING, Final

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from .errors import InvalidAwsResponseError, Route53ManagerError
from .models import HostedZone, RecordChangeRequest, RecordChangeResult
from .version import __version__

if TYPE_CHECKING:
    from mypy_boto3_route53 import Route53Client

logger = logging.getLogger(__name__)

type PaginationMarker = tuple[str, str]

HOSTED_ZONE_PAGE_SIZE: Final = "100"


class Route53Manager:
    """Submit single-record Route 53 changes to the best matching hosted zone."""

    def __init__(self, client: Route53Client | None = None) -> None:
        self.client = client if client is not None else self._build_default_client()

    @staticmethod
    def _build_default_client() -> Route53Client:
        """Create the default boto3 Route 53 client using the standard credential chain."""
        logger.debug("Creating default boto3 Route 53 client")
        config = Config(retries={"mode": "standard"}, user_agent_extra=f"aws-route53-manager/{__version__}")

        try:
            return boto3.client("route53", config=config)
        except BotoCoreError as exc:
            raise Route53ManagerError(f"Could not create the Route 53 client: {exc}") from exc

    def list_hosted_zones(self) -> list[HostedZone]:
        """Return hosted zones sorted from most specific to least specific."""
        hosted_zones: list[HostedZone] = []
        seen_markers: set[PaginationMarker] = set()
        marker: PaginationMarker | None = None

        logger.debug("Listing hosted zones from Route 53")
        while True:
            response = self._list_hosted_zones_page(marker)
            page_hosted_zones, marker = self._parse_list_hosted_zones_response(response)
            logger.debug("Retrieved %s hosted zone(s) from the current page", len(page_hosted_zones))
            hosted_zones.extend(page_hosted_zones)

            if marker is None:
                break

            if marker in seen_markers:
                raise InvalidAwsResponseError("Route 53 repeated a pagination marker; aborting to avoid an endless loop.")
            seen_markers.add(marker)

        hosted_zones.sort(key=lambda zone: len(zone.name), reverse=True)
        logger.debug("Resolved %s hosted zone(s) in total", len(hosted_zones))
        return hosted_zones

    def _list_hosted_zones_page(self, marker: PaginationMarker | None) -> object:
        """Fetch one page of hosted zones from Route 53."""
        try:
            if marker is None:
                return self.client.list_hosted_zones_by_name(MaxItems=HOSTED_ZONE_PAGE_SIZE)

            next_dns_name, next_hosted_zone_id = marker
            return self.client.list_hosted_zones_by_name(
                MaxItems=HOSTED_ZONE_PAGE_SIZE,
                DNSName=next_dns_name,
                HostedZoneId=next_hosted_zone_id,
            )
        except (ClientError, BotoCoreError) as exc:
            raise Route53ManagerError(f"Could not list hosted zones: {exc}") from exc

    def _parse_list_hosted_zones_response(self, response: object) -> tuple[list[HostedZone], PaginationMarker | None]:
        """Validate and normalise a list_hosted_zones_by_name response payload."""
        if not isinstance(response, Mapping):
            raise InvalidAwsResponseError("Route 53 hosted zone response must be a mapping.")

        hosted_zone_payloads = response.get("HostedZones")
        if not isinstance(hosted_zone_payloads, list):
            raise InvalidAwsResponseError("Route 53 hosted zone response is missing a HostedZones list.")

        is_truncated = response.get("IsTruncated")
        if not isinstance(is_truncated, bool):
            raise InvalidAwsResponseError("Route 53 hosted zone response is missing a boolean IsTruncated field.")

        marker: PaginationMarker | None = None
        if is_truncated:
            match response.get("NextDNSName"), response.get("NextHostedZoneId"):
                case str(next_dns_name), str(next_hosted_zone_id):
                    marker = (next_dns_name, next_hosted_zone_id)
                case _:
                    raise InvalidAwsResponseError("Route 53 returned a truncated hosted zone response without pagination markers.")

        return self._parse_hosted_zone_payloads(hosted_zone_payloads), marker

    @staticmethod
    def _parse_hosted_zone_payloads(hosted_zone_payloads: list[object]) -> list[HostedZone]:
        """Convert a hosted zone payload list into HostedZone objects."""
        hosted_zones: list[HostedZone] = []
        for hosted_zone_payload in hosted_zone_payloads:
            if not isinstance(hosted_zone_payload, Mapping):
                raise InvalidAwsResponseError("Route 53 hosted zone list contained a non-mapping entry.")
            hosted_zones.append(HostedZone.from_api_payload(hosted_zone_payload))

        return hosted_zones

    def find_best_hosted_zone(self, record_name: str) -> HostedZone:
        """Return the most specific hosted zone that can manage record_name.

        Public zones are preferred when a public and a private zone share the same name.
        If the choice is still ambiguous the change is refused rather than guessed.
        """
        logger.debug("Selecting the best hosted zone for %s", record_name)
        candidates = [zone for zone in self.list_hosted_zones() if zone.matches_record(record_name)]
        if not candidates:
            raise Route53ManagerError(f"No hosted zone exists in this account for {record_name!r}")

        best_name = candidates[0].name
        best_matches = [zone for zone in candidates if zone.name == best_name]
        public_matches = [zone for zone in best_matches if not zone.is_private]

        match public_matches or best_matches:
            case [hosted_zone]:
                logger.debug("Matched %s to hosted zone %s (%s)", record_name, hosted_zone.name, hosted_zone.id)
                return hosted_zone
            case ambiguous_zones:
                zone_ids = ", ".join(zone.id for zone in ambiguous_zones)
                raise Route53ManagerError(
                    f"Multiple hosted zones named {best_name!r} could manage {record_name!r} ({zone_ids}); refusing to guess."
                )

    def submit_record_change(self, change_request: RecordChangeRequest) -> RecordChangeResult:
        """Submit a DNS record change and return the accepted change summary."""
        hosted_zone = self.find_best_hosted_zone(change_request.record_name)
        logger.debug(
            "Submitting %s %s record %s with TTL %s",
            change_request.action,
            change_request.record_type,
            change_request.record_name,
            change_request.ttl,
        )

        try:
            response = self.client.change_resource_record_sets(
                HostedZoneId=hosted_zone.id,
                ChangeBatch=change_request.to_change_batch(),  # type: ignore[arg-type]
            )
        except (ClientError, BotoCoreError) as exc:
            raise Route53ManagerError(f"DNS change request failed: {exc}") from exc

        change_result = RecordChangeResult.from_api_response(response, hosted_zone)
        logger.debug("Route 53 accepted change %s with status %s", change_result.change_id, change_result.status)
        return change_result
