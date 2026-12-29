import os
from ipaddress import IPv6Address

import boto3

assumed_role = os.environ.get("DNS_ASSUMED_ROLE")
hosted_zone = os.environ.get("DNS_HOSTED_ZONE")
domain_name = os.environ.get("DNS_DOMAIN")
enable_ipv6 = os.environ.get("DNS_ENABLE_IPV6") == "true"

if not domain_name:
    raise Exception("DNS_DOMAIN environment variable must be set")
if not hosted_zone:
    raise Exception("DNS_HOSTED_ZONE environment variable must be set")


def find_eni_id(event):
    attachments = event["detail"]["attachments"]
    for attachment in attachments:
        if attachment["type"] == "eni" and attachment["status"] == "ATTACHED":
            for detail in attachment["details"]:
                if detail["name"] == "networkInterfaceId":
                    return detail["value"]

    raise Exception("Unable to locate attached ENI")


def record_change(record_type, addresses):
    return {
        "Action": "UPSERT",
        "ResourceRecordSet": {
            "Name": domain_name,
            "Type": record_type,
            "TTL": 300,
            "ResourceRecords": [{"Value": address} for address in addresses],
        },
    }


def update_dns(changes, hosted_zone, assumed_role=None):

    r53 = boto3.client("route53")

    if assumed_role:
        sts = boto3.client("sts")
        sts_response = sts.assume_role(
            RoleArn=assumed_role, RoleSessionName="cdk-fargate-public-dns"
        )

        credentials = sts_response["Credentials"]

        r53 = boto3.client(
            "route53",
            aws_access_key_id=credentials["AccessKeyId"],
            aws_secret_access_key=credentials["SecretAccessKey"],
            aws_session_token=credentials["SessionToken"],
        )

    r53.change_resource_record_sets(
        HostedZoneId=hosted_zone,
        ChangeBatch={"Changes": changes},
    )


def handler(event, context):

    eni_id = find_eni_id(event)

    ec2 = boto3.resource("ec2")
    eni = ec2.NetworkInterface(eni_id)

    changes = []
    public_ip = (eni.association_attribute or {}).get("PublicIp")
    if public_ip:
        changes.append(record_change("A", [public_ip]))

    if enable_ipv6:
        addresses = [
            entry["Ipv6Address"]
            for entry in eni.ipv6_addresses or []
            if entry.get("Ipv6Address") and IPv6Address(entry["Ipv6Address"]).is_global
        ]
        if addresses:
            changes.append(record_change("AAAA", addresses))

    if not changes:
        raise ValueError(f"No public address available for DNS updates on ENI {eni_id}")

    update_dns(changes, hosted_zone, assumed_role)

    return True
