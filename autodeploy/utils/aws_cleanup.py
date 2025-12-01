"""AWS resource cleanup utilities for handling orphaned resources."""

import subprocess
import os
from typing import List, Optional
from autodeploy.utils.logger import logger


class AWSResourceCleaner:
    """Clean up AWS resources that may be left behind by failed deployments."""
    
    def __init__(self, region: str = "us-east-1", resource_prefix: str = "repo"):
        self.region = region
        self.resource_prefix = resource_prefix
    
    def _run_aws_cmd(self, cmd: List[str], capture: bool = True) -> Optional[str]:
        """Run an AWS CLI command."""
        try:
            full_cmd = ["aws"] + cmd + ["--region", self.region]
            result = subprocess.run(
                full_cmd,
                capture_output=capture,
                text=True,
                timeout=60,
                env=os.environ.copy()
            )
            return result.stdout if capture else None
        except Exception as e:
            logger.debug(f"AWS CLI command failed: {e}")
            return None
    
    def cleanup_vpc(self, vpc_id: str) -> bool:
        """
        Clean up a VPC and all its dependencies.
        
        AWS requires resources to be deleted in order:
        1. Terminate EC2 instances
        2. Release Elastic IPs
        3. Delete NAT Gateways
        4. Delete Network Interfaces
        5. Detach and delete Internet Gateways
        6. Delete Subnets
        7. Delete Route Tables (non-main)
        8. Delete Security Groups (non-default)
        9. Delete VPC
        """
        logger.info(f"Cleaning up VPC: {vpc_id}")
        
        try:
            # 1. Terminate instances
            instances = self._run_aws_cmd([
                "ec2", "describe-instances",
                "--filters", f"Name=vpc-id,Values={vpc_id}",
                "--query", "Reservations[*].Instances[*].InstanceId",
                "--output", "text"
            ])
            if instances and instances.strip():
                for instance_id in instances.strip().split():
                    self._run_aws_cmd([
                        "ec2", "terminate-instances",
                        "--instance-ids", instance_id
                    ])
                    logger.debug(f"Terminated instance: {instance_id}")
                # Wait for termination
                import time
                time.sleep(10)
            
            # 2. Release EIPs associated with this VPC
            eips = self._run_aws_cmd([
                "ec2", "describe-addresses",
                "--filters", f"Name=domain,Values=vpc",
                "--query", "Addresses[?AssociationId!=null].AllocationId",
                "--output", "text"
            ])
            if eips and eips.strip():
                for eip in eips.strip().split():
                    self._run_aws_cmd(["ec2", "release-address", "--allocation-id", eip])
                    logger.debug(f"Released EIP: {eip}")
            
            # 3. Delete NAT Gateways
            nat_gws = self._run_aws_cmd([
                "ec2", "describe-nat-gateways",
                "--filter", f"Name=vpc-id,Values={vpc_id}",
                "--query", "NatGateways[*].NatGatewayId",
                "--output", "text"
            ])
            if nat_gws and nat_gws.strip():
                for nat in nat_gws.strip().split():
                    self._run_aws_cmd(["ec2", "delete-nat-gateway", "--nat-gateway-id", nat])
                    logger.debug(f"Deleted NAT Gateway: {nat}")
            
            # 4. Delete Network Interfaces
            enis = self._run_aws_cmd([
                "ec2", "describe-network-interfaces",
                "--filters", f"Name=vpc-id,Values={vpc_id}",
                "--query", "NetworkInterfaces[*].NetworkInterfaceId",
                "--output", "text"
            ])
            if enis and enis.strip():
                for eni in enis.strip().split():
                    self._run_aws_cmd(["ec2", "delete-network-interface", "--network-interface-id", eni])
                    logger.debug(f"Deleted ENI: {eni}")
            
            # 5. Detach and delete Internet Gateways
            igws = self._run_aws_cmd([
                "ec2", "describe-internet-gateways",
                "--filters", f"Name=attachment.vpc-id,Values={vpc_id}",
                "--query", "InternetGateways[*].InternetGatewayId",
                "--output", "text"
            ])
            if igws and igws.strip():
                for igw in igws.strip().split():
                    self._run_aws_cmd(["ec2", "detach-internet-gateway", "--internet-gateway-id", igw, "--vpc-id", vpc_id])
                    self._run_aws_cmd(["ec2", "delete-internet-gateway", "--internet-gateway-id", igw])
                    logger.debug(f"Deleted IGW: {igw}")
            
            # 6. Delete Subnets
            subnets = self._run_aws_cmd([
                "ec2", "describe-subnets",
                "--filters", f"Name=vpc-id,Values={vpc_id}",
                "--query", "Subnets[*].SubnetId",
                "--output", "text"
            ])
            if subnets and subnets.strip():
                for subnet in subnets.strip().split():
                    self._run_aws_cmd(["ec2", "delete-subnet", "--subnet-id", subnet])
                    logger.debug(f"Deleted subnet: {subnet}")
            
            # 7. Delete Route Tables (non-main)
            rts = self._run_aws_cmd([
                "ec2", "describe-route-tables",
                "--filters", f"Name=vpc-id,Values={vpc_id}",
                "--query", "RouteTables[?Associations[0].Main!=`true`].RouteTableId",
                "--output", "text"
            ])
            if rts and rts.strip():
                for rt in rts.strip().split():
                    self._run_aws_cmd(["ec2", "delete-route-table", "--route-table-id", rt])
                    logger.debug(f"Deleted route table: {rt}")
            
            # 8. Delete Security Groups (non-default)
            sgs = self._run_aws_cmd([
                "ec2", "describe-security-groups",
                "--filters", f"Name=vpc-id,Values={vpc_id}",
                "--query", "SecurityGroups[?GroupName!=`default`].GroupId",
                "--output", "text"
            ])
            if sgs and sgs.strip():
                for sg in sgs.strip().split():
                    self._run_aws_cmd(["ec2", "delete-security-group", "--group-id", sg])
                    logger.debug(f"Deleted security group: {sg}")
            
            # 9. Delete VPC
            self._run_aws_cmd(["ec2", "delete-vpc", "--vpc-id", vpc_id])
            logger.info(f"Deleted VPC: {vpc_id}")
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to cleanup VPC {vpc_id}: {e}")
            return False
    
    def cleanup_orphaned_vpcs(self, name_pattern: str = "repo-vpc") -> int:
        """Find and cleanup VPCs matching the name pattern."""
        logger.info(f"Looking for orphaned VPCs matching: {name_pattern}")
        
        vpcs = self._run_aws_cmd([
            "ec2", "describe-vpcs",
            "--query", f"Vpcs[?Tags[?Key==`Name` && Value==`{name_pattern}`]].VpcId",
            "--output", "text"
        ])
        
        if not vpcs or not vpcs.strip():
            logger.info("No orphaned VPCs found")
            return 0
        
        cleaned = 0
        for vpc_id in vpcs.strip().split():
            if self.cleanup_vpc(vpc_id):
                cleaned += 1
        
        logger.info(f"Cleaned up {cleaned} orphaned VPCs")
        return cleaned
    
    def cleanup_orphaned_key_pairs(self, prefix: str = "repo-") -> int:
        """Delete key pairs matching the prefix."""
        logger.info(f"Looking for orphaned key pairs with prefix: {prefix}")
        
        keys = self._run_aws_cmd([
            "ec2", "describe-key-pairs",
            "--query", f"KeyPairs[?starts_with(KeyName, `{prefix}`)].KeyName",
            "--output", "text"
        ])
        
        if not keys or not keys.strip():
            logger.info("No orphaned key pairs found")
            return 0
        
        cleaned = 0
        for key_name in keys.strip().split():
            self._run_aws_cmd(["ec2", "delete-key-pair", "--key-name", key_name])
            logger.debug(f"Deleted key pair: {key_name}")
            cleaned += 1
        
        logger.info(f"Cleaned up {cleaned} orphaned key pairs")
        return cleaned
    
    def cleanup_orphaned_eips(self) -> int:
        """Release unassociated Elastic IPs."""
        logger.info("Looking for orphaned Elastic IPs")
        
        # Find EIPs that are not associated with any instance
        eips = self._run_aws_cmd([
            "ec2", "describe-addresses",
            "--query", "Addresses[?AssociationId==null].AllocationId",
            "--output", "text"
        ])
        
        if not eips or not eips.strip():
            logger.info("No orphaned Elastic IPs found")
            return 0
        
        cleaned = 0
        for eip in eips.strip().split():
            self._run_aws_cmd(["ec2", "release-address", "--allocation-id", eip])
            logger.debug(f"Released EIP: {eip}")
            cleaned += 1
        
        logger.info(f"Cleaned up {cleaned} orphaned Elastic IPs")
        return cleaned
    
    def full_cleanup(self) -> dict:
        """Perform full cleanup of all orphaned resources."""
        return {
            "vpcs_cleaned": self.cleanup_orphaned_vpcs(),
            "keys_cleaned": self.cleanup_orphaned_key_pairs(),
            "eips_cleaned": self.cleanup_orphaned_eips(),
        }


def cleanup_failed_deployment(region: str = "us-east-1") -> dict:
    """
    Convenience function to cleanup after a failed deployment.
    
    This should be called when Terraform destroy fails or leaves orphaned resources.
    """
    cleaner = AWSResourceCleaner(region=region)
    return cleaner.full_cleanup()

