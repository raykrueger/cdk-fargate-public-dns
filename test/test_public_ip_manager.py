import os
import runpy
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import boto3
from botocore.stub import Stubber


MANAGER = Path(__file__).parents[1] / "resources/functions/public_ip_manager/index.py"
EVENT = {
    "detail": {
        "attachments": [
            {
                "type": "eni",
                "status": "ATTACHED",
                "details": [{"name": "networkInterfaceId", "value": "eni-test"}],
            }
        ]
    }
}


def upsert(record_type, *addresses):
    return {
        "Action": "UPSERT",
        "ResourceRecordSet": {
            "Name": "www.example.com",
            "Type": record_type,
            "TTL": 300,
            "ResourceRecords": [{"Value": address} for address in addresses],
        },
    }


class PublicIPManagerTest(unittest.TestCase):
    def setUp(self):
        self.boto3 = Mock()
        self.eni = self.boto3.resource.return_value.NetworkInterface.return_value
        self.eni.association_attribute = {"PublicIp": "192.0.2.1"}
        self.eni.ipv6_addresses = [{"Ipv6Address": "2600:1f00::1"}]
        self.route53 = self.boto3.client.return_value

    def invoke(self, **options):
        env = {"DNS_DOMAIN": "www.example.com", "DNS_HOSTED_ZONE": "ZONEID", **options}
        with (
            patch.dict(os.environ, env, clear=True),
            patch.dict(sys.modules, boto3=self.boto3),
        ):
            handler = runpy.run_path(str(MANAGER))["handler"]
            self.assertTrue(handler(EVENT, None))
        ec2 = self.boto3.resource.return_value
        ec2.NetworkInterface.assert_called_once_with("eni-test")

    def assert_changes(self, *changes):
        self.route53.change_resource_record_sets.assert_called_once_with(
            HostedZoneId="ZONEID", ChangeBatch={"Changes": list(changes)}
        )

    def test_default_leaves_aaaa_untouched(self):
        self.invoke()
        self.assert_changes(upsert("A", "192.0.2.1"))

    def test_dual_stack_uses_one_batch(self):
        self.eni.ipv6_addresses.extend(
            [{"Ipv6Address": "fd00::1"}, {"Ipv6Address": "2600:1f00::2"}]
        )
        self.invoke(DNS_ENABLE_IPV6="true")
        self.assert_changes(
            upsert("A", "192.0.2.1"), upsert("AAAA", "2600:1f00::1", "2600:1f00::2")
        )

    def test_ipv6_only_with_assumed_role(self):
        self.eni.association_attribute = None
        sts = Mock()
        sts.assume_role.return_value = {
            "Credentials": {
                "AccessKeyId": "key",
                "SecretAccessKey": "secret",
                "SessionToken": "token",
            }
        }
        self.boto3.client.side_effect = (
            lambda name, **kwargs: sts if name == "sts" else self.route53
        )
        self.invoke(DNS_ENABLE_IPV6="true", DNS_ASSUMED_ROLE="role")
        sts.assume_role.assert_called_once_with(
            RoleArn="role", RoleSessionName="cdk-fargate-public-dns"
        )
        self.boto3.client.assert_called_with(
            "route53",
            aws_access_key_id="key",
            aws_secret_access_key="secret",
            aws_session_token="token",
        )
        self.assert_changes(upsert("AAAA", "2600:1f00::1"))

    def test_ipv4_only_skips_empty_aaaa(self):
        for addresses in (None, [], [{}]):
            with self.subTest(addresses=addresses):
                self.boto3.reset_mock()
                self.eni.ipv6_addresses = addresses
                self.invoke(DNS_ENABLE_IPV6="true")
                self.assert_changes(upsert("A", "192.0.2.1"))

    def test_disabled_ipv6_does_not_publish_an_ipv6_only_task(self):
        self.eni.association_attribute = None
        with self.assertRaisesRegex(ValueError, "eni-test"):
            self.invoke(DNS_ENABLE_IPV6="false")
        self.boto3.client.assert_not_called()

    def test_no_public_addresses_does_not_send_empty_batch(self):
        self.eni.association_attribute = {}
        self.eni.ipv6_addresses = [{"Ipv6Address": "fd00::1"}]
        with self.assertRaisesRegex(ValueError, "eni-test"):
            self.invoke(DNS_ENABLE_IPV6="true")
        self.boto3.client.assert_not_called()


class PublicIPManagerStubberTest(unittest.TestCase):
    def run_case(self, ipv4, ipv6):
        session = boto3.Session(
            aws_access_key_id="test", aws_secret_access_key="test", region_name="us-east-1"
        )
        ec2 = session.resource("ec2")
        route53 = session.client("route53")
        interface = {"NetworkInterfaceId": "eni-test"}
        changes = []
        if ipv4:
            interface["Association"] = {"PublicIp": "192.0.2.1"}
            changes.append(upsert("A", "192.0.2.1"))
        if ipv6:
            interface["Ipv6Addresses"] = [{"Ipv6Address": "2600:1f00::1"}]
            changes.append(upsert("AAAA", "2600:1f00::1"))
        with Stubber(ec2.meta.client) as ec2_stub, Stubber(route53) as route53_stub:
            ec2_stub.add_response(
                "describe_network_interfaces",
                {"NetworkInterfaces": [interface]},
                {"NetworkInterfaceIds": ["eni-test"]},
            )
            route53_stub.add_response(
                "change_resource_record_sets",
                {
                    "ChangeInfo": {
                        "Id": "/change/stub",
                        "Status": "PENDING",
                        "SubmittedAt": "2026-12-29T00:00:00Z",
                    }
                },
                {"HostedZoneId": "ZONEID", "ChangeBatch": {"Changes": changes}},
            )
            with (
                patch.dict(os.environ, {
                    "DNS_HOSTED_ZONE": "ZONEID",
                    "DNS_DOMAIN": "www.example.com",
                    "DNS_ENABLE_IPV6": "true",
                }, clear=True),
                patch.object(boto3, "resource", return_value=ec2),
                patch.object(boto3, "client", return_value=route53),
            ):
                handler = runpy.run_path(str(MANAGER))["handler"]
                self.assertTrue(handler(EVENT, None))
            ec2_stub.assert_no_pending_responses()
            route53_stub.assert_no_pending_responses()

    def test_boto_stubber_dual_stack(self):
        self.run_case(True, True)

    def test_boto_stubber_ipv4_only(self):
        self.run_case(True, False)

    def test_boto_stubber_ipv6_only(self):
        self.run_case(False, True)
