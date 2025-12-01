#!/usr/bin/env python3
"""CLI entry point for autodeploy."""

import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

from autodeploy.core.orchestrator import DeploymentOrchestrator
from autodeploy.analyzer.repo_analyzer import RepoAnalyzer
from autodeploy.utils.logger import logger

app = typer.Typer(
    name="autodeploy",
    help="Automated deployment from natural language + repository",
    add_completion=False,
)
console = Console()


@app.command()
def deploy(
    description: str = typer.Option(
        ...,
        "--desc", "-d",
        help="Natural language description of deployment requirements"
    ),
    repo: Optional[str] = typer.Option(
        None,
        "--repo", "-r",
        help="GitHub repository URL or local directory path"
    ),
    zip_file: Optional[Path] = typer.Option(
        None,
        "--zip", "-z",
        help="Path to zip file containing the repository"
    ),
    use_docker: bool = typer.Option(
        False,
        "--docker",
        help="Force deployment using Docker containers"
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Only analyze and plan, don't provision infrastructure"
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose", "-v",
        help="Enable verbose output"
    ),
):
    """
    Deploy an application from a repository.
    
    Examples:
    
        autodeploy deploy -d "Deploy this Flask app on AWS" -r https://github.com/user/repo
        
        autodeploy deploy -d "Deploy with a small instance" -z ./my-app.zip
    """
    if not repo and not zip_file:
        console.print("[red]Error:[/red] Either --repo or --zip must be provided")
        raise typer.Exit(1)
    
    console.print(Panel(
        f"[bold blue]Autodeploy[/bold blue]\n\n"
        f"Description: {description}\n"
        f"Repository: {repo or str(zip_file)}",
        title="Starting Deployment",
    ))
    
    orchestrator = DeploymentOrchestrator()
    
    logs = []
    
    def on_log(message: str):
        logs.append(message)
        if verbose:
            console.print(f"  → {message}")
    
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        transient=True,
    ) as progress:
        task = progress.add_task("Deploying...", total=None)
        
        # Add Docker hint to description if --docker flag is used
        full_description = description
        if use_docker:
            full_description = f"{description}. Use Docker containers for deployment."
        
        result = orchestrator.deploy(
            description=full_description,
            repo_url=repo,
            zip_path=str(zip_file) if zip_file else None,
            on_log=on_log,
            dry_run=dry_run,
            use_docker=use_docker,
        )
    
    if result.status == "success":
        console.print(Panel(
            f"[bold green]✓ Deployment Successful![/bold green]\n\n"
            f"[bold]URL:[/bold] {result.url}\n"
            f"[bold]Public IP:[/bold] {result.public_ip}\n"
            f"[bold]Port:[/bold] {result.port}\n"
            f"[bold]Provider:[/bold] {result.cloud_provider}\n"
            f"[bold]Region:[/bold] {result.region}\n"
            f"[bold]Duration:[/bold] {result.duration_seconds:.1f}s",
            title="Deployment Complete",
            border_style="green",
        ))
    elif result.status == "dry_run":
        console.print(Panel(
            f"[bold yellow]Dry Run Complete[/bold yellow]\n\n"
            f"[bold]Provider:[/bold] {result.cloud_provider}\n"
            f"[bold]Region:[/bold] {result.region}\n"
            f"[bold]Port:[/bold] {result.port}\n\n"
            "No infrastructure was provisioned.",
            title="Dry Run Results",
            border_style="yellow",
        ))
    else:
        console.print(Panel(
            f"[bold red]✗ Deployment Failed[/bold red]\n\n"
            f"Error: {result.error_message}",
            title="Deployment Error",
            border_style="red",
        ))
        raise typer.Exit(1)


@app.command()
def analyze(
    path: Path = typer.Argument(
        ...,
        help="Path to the repository to analyze"
    ),
):
    """
    Analyze a repository without deploying.
    
    Shows detected language, framework, port, and other configuration.
    """
    if not path.exists():
        console.print(f"[red]Error:[/red] Path does not exist: {path}")
        raise typer.Exit(1)
    
    analyzer = RepoAnalyzer()
    
    with console.status("Analyzing repository..."):
        result = analyzer.analyze(str(path))
    
    console.print(Panel(
        f"[bold]Repository:[/bold] {result.repo_name}\n"
        f"[bold]Language:[/bold] {result.language.value}\n"
        f"[bold]Framework:[/bold] {result.framework.value}\n"
        f"[bold]Port:[/bold] {result.port}\n"
        f"[bold]Start Command:[/bold] {result.start_command or 'N/A'}\n\n"
        f"[bold]Docker:[/bold] {'✓' if result.docker.has_dockerfile else '✗'} Dockerfile, "
        f"{'✓' if result.docker.has_compose else '✗'} Compose\n"
        f"[bold]Kubernetes:[/bold] {'✓' if result.kubernetes.has_k8s else '✗'} K8s config, "
        f"{'✓' if result.kubernetes.has_helm else '✗'} Helm\n"
        f"[bold]Database:[/bold] {result.database.type.value}\n\n"
        f"[bold]Confidence:[/bold] {result.confidence:.0%}",
        title="Analysis Results",
        border_style="blue",
    ))
    
    if result.warnings:
        console.print("\n[yellow]Warnings:[/yellow]")
        for warning in result.warnings:
            console.print(f"  ⚠ {warning}")
    
    if result.env_vars:
        console.print("\n[bold]Environment Variables:[/bold]")
        for env_var in result.env_vars[:10]:  # Limit to 10
            secret_indicator = "🔒" if env_var.is_secret else ""
            console.print(f"  • {env_var.name} {secret_indicator}")


@app.command()
def destroy(
    deployment_id: str = typer.Argument(
        ...,
        help="Deployment ID to destroy"
    ),
    force: bool = typer.Option(
        False,
        "--force", "-f",
        help="Skip confirmation prompt"
    ),
):
    """
    Destroy a deployed infrastructure.
    
    This will run terraform destroy to remove all provisioned resources.
    """
    from autodeploy.config import config
    from autodeploy.deployer.terraform_runner import TerraformRunner
    
    work_dir = config.deployment.work_dir / deployment_id / "terraform"
    
    if not work_dir.exists():
        console.print(f"[red]Error:[/red] Deployment not found: {deployment_id}")
        raise typer.Exit(1)
    
    if not force:
        confirm = typer.confirm(
            f"Are you sure you want to destroy deployment {deployment_id}?"
        )
        if not confirm:
            console.print("Aborted.")
            raise typer.Abort()
    
    console.print(f"Destroying deployment {deployment_id}...")
    
    try:
        tf = TerraformRunner(work_dir)
        tf.destroy()
        console.print("[green]✓ Infrastructure destroyed successfully[/green]")
    except Exception as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)


@app.command()
def version():
    """Show version information."""
    console.print("autodeploy version 0.1.0")


@app.command()
def cleanup(
    region: str = typer.Option(
        "us-east-1",
        "--region", "-r",
        help="AWS region to cleanup"
    ),
    vpc_name: str = typer.Option(
        "repo-vpc",
        "--vpc-name",
        help="VPC name pattern to cleanup"
    ),
    key_prefix: str = typer.Option(
        "repo-",
        "--key-prefix",
        help="Key pair prefix to cleanup"
    ),
):
    """
    Cleanup orphaned AWS resources from failed deployments.
    
    This command removes VPCs, subnets, security groups, and key pairs
    that were left behind by failed deployments.
    """
    from autodeploy.utils.aws_cleanup import AWSResourceCleaner
    
    console.print(f"[bold]Cleaning up orphaned resources in {region}...[/bold]")
    
    cleaner = AWSResourceCleaner(region=region)
    
    with console.status("Cleaning up VPCs..."):
        vpcs = cleaner.cleanup_orphaned_vpcs(name_pattern=vpc_name)
    
    with console.status("Cleaning up key pairs..."):
        keys = cleaner.cleanup_orphaned_key_pairs(prefix=key_prefix)
    
    with console.status("Cleaning up Elastic IPs..."):
        eips = cleaner.cleanup_orphaned_eips()
    
    console.print(Panel(
        f"[green]Cleanup Complete[/green]\n\n"
        f"• VPCs removed: {vpcs}\n"
        f"• Key pairs removed: {keys}\n"
        f"• Elastic IPs released: {eips}",
        title="AWS Cleanup",
        border_style="green",
    ))


@app.command()
def diagnose(
    host: str = typer.Argument(
        ...,
        help="IP address or hostname of the deployed instance"
    ),
    ports: str = typer.Option(
        "3000,8000",
        "--ports", "-p",
        help="Comma-separated list of ports to check"
    ),
    key_path: str = typer.Option(
        "~/.ssh/id_rsa",
        "--key", "-k",
        help="Path to SSH private key"
    ),
):
    """
    Run diagnostics on a deployed instance.
    
    Checks SSH connectivity, Docker status, container health, 
    and application logs to help identify deployment issues.
    """
    from autodeploy.utils.diagnostics import RemoteDiagnostics
    
    port_list = [int(p.strip()) for p in ports.split(",") if p.strip()]
    
    console.print(f"[bold]Running diagnostics on {host}...[/bold]\n")
    
    diag = RemoteDiagnostics(host, key_path=key_path)
    results = diag.run_full_diagnostics(expected_ports=port_list)
    suggestions = diag.get_suggested_fixes(results)
    
    # Display results
    console.print("[bold]Diagnostic Results:[/bold]")
    for name, result in results.items():
        status = "[green]✓[/green]" if result.passed else "[red]✗[/red]"
        console.print(f"  {status} {result.check_name}: {result.message}")
        if not result.passed and result.details:
            # Show truncated details
            details = result.details[:300]
            if len(result.details) > 300:
                details += "..."
            console.print(f"      [dim]{details}[/dim]")
    
    console.print()
    
    # Show suggestions
    if suggestions:
        console.print("[bold yellow]Suggested Fixes:[/bold yellow]")
        for suggestion in suggestions:
            console.print(f"  → {suggestion}")
    else:
        console.print("[green]All checks passed![/green]")
    
    # Summary
    passed = sum(1 for r in results.values() if r.passed)
    total = len(results)
    
    if passed == total:
        console.print(Panel(
            f"[green]All {total} checks passed![/green]",
            border_style="green"
        ))
    else:
        console.print(Panel(
            f"[yellow]{passed}/{total} checks passed[/yellow]\n"
            f"Review the failed checks above.",
            border_style="yellow"
        ))


def main():
    """Main entry point."""
    app()


if __name__ == "__main__":
    main()

