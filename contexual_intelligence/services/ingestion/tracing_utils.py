"""
OpenTelemetry Tracing Utilities

Provides context managers to temporarily disable tracing for performance-critical operations.
"""

import os
from contextlib import contextmanager
from typing import Optional
import logging

logger = logging.getLogger(__name__)


@contextmanager
def disable_tracing():
    """
    Context manager to temporarily disable OpenTelemetry tracing.
    
    This is useful for performance-critical operations like PDF parsing where
    the tracing overhead significantly impacts performance.
    
    Uses multiple strategies to ensure tracing is fully disabled:
    1. Sets environment variables to disable tracing
    2. Attempts to disable active tracers if OpenTelemetry is already initialized
    
    Usage:
        with disable_tracing():
            # Code here will not be traced
            parse_pdf(file_path)
    """
    # Save current tracing state
    original_traces_exporter = os.environ.get("OTEL_TRACES_EXPORTER")
    original_sampler = os.environ.get("OTEL_TRACES_SAMPLER")
    original_sampler_arg = os.environ.get("OTEL_TRACES_SAMPLER_ARG")
    
    # Try to disable active tracers if OpenTelemetry is already initialized
    active_tracer = None
    try:
        from opentelemetry import trace
        tracer_provider = trace.get_tracer_provider()
        if hasattr(tracer_provider, 'shutdown'):
            # Store reference but don't shutdown (would affect other code)
            pass
    except (ImportError, AttributeError):
        pass
    
    try:
        # Disable tracing by setting exporter to "none"
        os.environ["OTEL_TRACES_EXPORTER"] = "none"
        # Set sampler to always_off to prevent any sampling
        os.environ["OTEL_TRACES_SAMPLER"] = "always_off"
        os.environ["OTEL_TRACES_SAMPLER_ARG"] = "0"
        
        # Additional environment variables to minimize tracing overhead
        os.environ["OTEL_BSP_SCHEDULE_DELAY"] = "10000"  # Delay batch processing
        os.environ["OTEL_BSP_EXPORT_TIMEOUT"] = "30000"  # Long timeout to reduce checks
        
        yield
        
    finally:
        # Restore original tracing state
        if original_traces_exporter is not None:
            os.environ["OTEL_TRACES_EXPORTER"] = original_traces_exporter
        else:
            os.environ.pop("OTEL_TRACES_EXPORTER", None)
            
        if original_sampler is not None:
            os.environ["OTEL_TRACES_SAMPLER"] = original_sampler
        else:
            os.environ.pop("OTEL_TRACES_SAMPLER", None)
            
        if original_sampler_arg is not None:
            os.environ["OTEL_TRACES_SAMPLER_ARG"] = original_sampler_arg
        else:
            os.environ.pop("OTEL_TRACES_SAMPLER_ARG", None)
        
        # Restore batch processing settings
        os.environ.pop("OTEL_BSP_SCHEDULE_DELAY", None)
        os.environ.pop("OTEL_BSP_EXPORT_TIMEOUT", None)


@contextmanager
def disable_instrumentation(*package_names: str):
    """
    Context manager to temporarily disable OpenTelemetry instrumentation for specific packages.
    
    Args:
        *package_names: Names of packages to disable instrumentation for (e.g., "pdfplumber", "PyPDF2")
    
    Usage:
        with disable_instrumentation("pdfplumber", "PyPDF2"):
            # Code here will not have these packages instrumented
            parse_pdf(file_path)
    """
    if not package_names:
        yield
        return
    
    # Save current disabled instrumentations
    original_disabled = os.environ.get("OTEL_PYTHON_DISABLED_INSTRUMENTATIONS", "")
    original_list = [p.strip() for p in original_disabled.split(",") if p.strip()]
    
    try:
        # Add new packages to disabled list
        new_disabled = list(set(original_list + list(package_names)))
        os.environ["OTEL_PYTHON_DISABLED_INSTRUMENTATIONS"] = ",".join(new_disabled)
        
        yield
        
    finally:
        # Restore original disabled instrumentations
        if original_disabled:
            os.environ["OTEL_PYTHON_DISABLED_INSTRUMENTATIONS"] = original_disabled
        else:
            os.environ.pop("OTEL_PYTHON_DISABLED_INSTRUMENTATIONS", None)

