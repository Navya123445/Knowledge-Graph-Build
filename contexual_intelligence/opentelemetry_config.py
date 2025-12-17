"""
OpenTelemetry Configuration for QLaws Contextual Intelligence Pipeline

This module provides programmatic configuration for OpenTelemetry instrumentation.
It can be imported and initialized before starting the application to enable
observability across the entire pipeline.

Usage:
    from opentelemetry_config import setup_opentelemetry
    setup_opentelemetry()
    
    # Then start your application normally
    uvicorn.run("api.main:app", host="0.0.0.0", port=8000)
"""

import os
import logging
from typing import Optional

logger = logging.getLogger(__name__)


def setup_opentelemetry(
    service_name: Optional[str] = None,
    traces_exporter: Optional[str] = None,
    metrics_exporter: Optional[str] = None,
    logs_exporter: Optional[str] = None,
    otlp_endpoint: Optional[str] = None,
    otlp_protocol: Optional[str] = None,
    environment: Optional[str] = None,
    enable_console: bool = False
) -> None:
    """
    Programmatically configure OpenTelemetry instrumentation.
    
    This function sets up OpenTelemetry environment variables that will be
    picked up by the opentelemetry-instrument command or when importing
    instrumentation libraries.
    
    Args:
        service_name: Service name for telemetry (default: from env or "qlaws-contextual-intelligence")
        traces_exporter: Traces exporter (default: "otlp" or "console,otlp" if enable_console)
        metrics_exporter: Metrics exporter (default: "otlp" or "console,otlp" if enable_console)
        logs_exporter: Logs exporter (default: "otlp" or "console,otlp" if enable_console)
        otlp_endpoint: OTLP endpoint URL (default: from env or "http://localhost:4317")
        otlp_protocol: OTLP protocol ("grpc" or "http/protobuf", default: "grpc")
        environment: Environment name (default: from env or "development")
        enable_console: Whether to enable console exporter alongside OTLP
    """
    # Get values from environment or use defaults
    service_name = service_name or os.getenv("OTEL_SERVICE_NAME", "qlaws-contextual-intelligence")
    environment = environment or os.getenv("OTEL_ENVIRONMENT", os.getenv("ENVIRONMENT", "development"))
    
    # OTLP Configuration (defaults to Jaeger endpoint)
    otlp_endpoint = otlp_endpoint or os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")
    otlp_protocol = otlp_protocol or os.getenv("OTEL_EXPORTER_OTLP_PROTOCOL", "grpc")
    
    # Jaeger-specific configuration
    # Jaeger accepts OTLP on port 4317 (gRPC) or 4318 (HTTP)
    # Using gRPC by default for better performance
    
    # Exporter configuration
    if enable_console:
        traces_exporter = traces_exporter or "console,otlp"
        metrics_exporter = metrics_exporter or "console,otlp"
        logs_exporter = logs_exporter or "console,otlp"
    else:
        traces_exporter = traces_exporter or os.getenv("OTEL_TRACES_EXPORTER", "otlp")
        metrics_exporter = metrics_exporter or os.getenv("OTEL_METRICS_EXPORTER", "otlp")
        logs_exporter = logs_exporter or os.getenv("OTEL_LOGS_EXPORTER", "otlp")
    
    # Set environment variables for OpenTelemetry
    os.environ["OTEL_SERVICE_NAME"] = service_name
    os.environ["OTEL_SERVICE_VERSION"] = os.getenv("OTEL_SERVICE_VERSION", "1.0.0")
    os.environ["OTEL_RESOURCE_ATTRIBUTES"] = (
        f"service.name={service_name},"
        f"service.version={os.getenv('OTEL_SERVICE_VERSION', '1.0.0')},"
        f"deployment.environment={environment}"
    )
    
    # Exporter configuration
    os.environ["OTEL_TRACES_EXPORTER"] = traces_exporter
    os.environ["OTEL_METRICS_EXPORTER"] = metrics_exporter
    os.environ["OTEL_LOGS_EXPORTER"] = logs_exporter
    
    # OTLP Configuration
    os.environ["OTEL_EXPORTER_OTLP_ENDPOINT"] = otlp_endpoint
    os.environ["OTEL_EXPORTER_OTLP_PROTOCOL"] = otlp_protocol
    
    # Traces configuration
    os.environ["OTEL_TRACES_SAMPLER"] = os.getenv("OTEL_TRACES_SAMPLER", "traceidratio")
    os.environ["OTEL_TRACES_SAMPLER_ARG"] = os.getenv("OTEL_TRACES_SAMPLER_ARG", "1.0")  # 100% sampling
    
    # Instrumentation configuration
    # Enable auto-instrumentation for common libraries
    os.environ["OTEL_PYTHON_DISABLED_INSTRUMENTATIONS"] = os.getenv(
        "OTEL_PYTHON_DISABLED_INSTRUMENTATIONS", 
        ""  # Enable all instrumentations by default
    )
    
    logger.info(f"✅ OpenTelemetry configured:")
    logger.info(f"   Service: {service_name}")
    logger.info(f"   Environment: {environment}")
    logger.info(f"   Traces Exporter: {traces_exporter}")
    logger.info(f"   Metrics Exporter: {metrics_exporter}")
    logger.info(f"   Logs Exporter: {logs_exporter}")
    logger.info(f"   OTLP Endpoint: {otlp_endpoint}")
    logger.info(f"   OTLP Protocol: {otlp_protocol}")
    
    # If using OTLP exporter, inform about Jaeger UI
    if "otlp" in traces_exporter.lower():
        logger.info(f"   📊 View traces in Jaeger UI: http://localhost:16686")
        logger.info(f"   🔍 Search for service: {service_name}")


def get_opentelemetry_config() -> dict:
    """
    Get current OpenTelemetry configuration as a dictionary.
    
    Returns:
        Dictionary with current OpenTelemetry configuration
    """
    return {
        "service_name": os.getenv("OTEL_SERVICE_NAME", "qlaws-contextual-intelligence"),
        "service_version": os.getenv("OTEL_SERVICE_VERSION", "1.0.0"),
        "environment": os.getenv("OTEL_ENVIRONMENT", os.getenv("ENVIRONMENT", "development")),
        "traces_exporter": os.getenv("OTEL_TRACES_EXPORTER", "otlp"),
        "metrics_exporter": os.getenv("OTEL_METRICS_EXPORTER", "otlp"),
        "logs_exporter": os.getenv("OTEL_LOGS_EXPORTER", "otlp"),
        "otlp_endpoint": os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317"),
        "otlp_protocol": os.getenv("OTEL_EXPORTER_OTLP_PROTOCOL", "grpc"),
        "traces_sampler": os.getenv("OTEL_TRACES_SAMPLER", "traceidratio"),
        "traces_sampler_arg": os.getenv("OTEL_TRACES_SAMPLER_ARG", "1.0"),
    }

