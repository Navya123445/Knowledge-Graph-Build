#!/usr/bin/env python
"""
Enhanced Pipeline Test with OpenTelemetry - Shows detailed timing breakdown

This script:
1. Loads environment variables from root .env
2. Runs test_any_document.py with OpenTelemetry instrumentation
3. Shows detailed timing breakdown for each pipeline stage
4. Provides clean, readable terminal output

Usage:
    python test_pipeline_with_otel_enhanced.py "test_docs/Zephyr - SPA.pdf"
"""

import os
import sys
import subprocess
import json
import re
import socket
import shutil
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any, Optional

# Fix Unicode encoding for Windows console
if sys.platform == 'win32':
    import io
    # Set stdout/stderr to UTF-8
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    else:
        # Fallback for older Python versions
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
    # Set console code page to UTF-8
    os.system('chcp 65001 >nul 2>&1')

def safe_print(text):
    """Print text safely handling Unicode encoding errors."""
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode('ascii', 'replace').decode('ascii'))

# Try to import dotenv, but don't fail if not available
try:
    from dotenv import load_dotenv
    HAS_DOTENV = True
except ImportError:
    HAS_DOTENV = False

# Get root directory
ROOT_DIR = Path(__file__).parent
VENV_PYTHON = ROOT_DIR / "venv" / "Scripts" / "python.exe"

# Load .env from root
env_file = ROOT_DIR / ".env"
if env_file.exists():
    if HAS_DOTENV:
        load_dotenv(env_file, override=True)
        safe_print("[OK] Loaded .env from root folder")
    else:
        safe_print("[WARN] python-dotenv not available, using system environment variables")
else:
    safe_print("[WARN] .env file not found in root folder")

# Check if venv exists
if not VENV_PYTHON.exists():
    safe_print(f"[ERROR] Virtual environment not found at: {VENV_PYTHON}")
    safe_print("   Please ensure venv is in the root folder")
    sys.exit(1)

# Parse arguments
if len(sys.argv) < 2:
    safe_print(__doc__)
    safe_print("\nUsage:")
    safe_print(f"  python {sys.argv[0]} <document_path>")
    safe_print("\nExample:")
    safe_print(f'  python {sys.argv[0]} "test_docs/Zephyr - SPA.pdf"')
    sys.exit(1)

document_path = sys.argv[1]

# Set OpenTelemetry environment variables for better console output
os.environ.setdefault("OTEL_SERVICE_NAME", "qlaws-pipeline-test")
os.environ.setdefault("OTEL_SERVICE_VERSION", "1.0.0")
os.environ.setdefault("OTEL_ENVIRONMENT", "development")

# Check if Jaeger is available
jaeger_available = False
try:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(1)
    result = sock.connect_ex(('localhost', 4317))
    sock.close()
    jaeger_available = (result == 0)
except:
    jaeger_available = False

if jaeger_available:
    # Export to Jaeger via OTLP (Jaeger is running on localhost:4317)
    os.environ["OTEL_TRACES_EXPORTER"] = "otlp"  # Export traces to Jaeger
    safe_print("[OK] Jaeger detected - OpenTelemetry tracing enabled")
else:
    # Fallback to console exporter if Jaeger is not available
    os.environ["OTEL_TRACES_EXPORTER"] = "console"  # Fallback to console
    safe_print("[WARN] Jaeger not available - Using console exporter for traces")
    safe_print("   To enable Jaeger: docker compose -f docker-compose.jaeger.yml up -d")

os.environ["OTEL_METRICS_EXPORTER"] = "none"  # Disable metrics - too verbose
os.environ["OTEL_LOGS_EXPORTER"] = "none"  # Disable logs - too verbose
os.environ["OTEL_EXPORTER_OTLP_ENDPOINT"] = "http://localhost:4317"  # Jaeger OTLP endpoint

# Disable instrumentation for PDF parsing libraries to reduce overhead
# PDF parsing has many small operations that create excessive trace overhead
os.environ["OTEL_PYTHON_DISABLED_INSTRUMENTATIONS"] = "pdfplumber,PyPDF2"

# Optimize console output
os.environ["OTEL_BSP_SCHEDULE_DELAY"] = "100"  # Flush faster
os.environ["OTEL_BSP_EXPORT_TIMEOUT"] = "1000"  # 1 second timeout
os.environ["OTEL_EXPORTER_OTLP_PROTOCOL"] = "grpc"
os.environ["OTEL_TRACES_SAMPLER"] = "traceidratio"
os.environ["OTEL_TRACES_SAMPLER_ARG"] = "1.0"  # 100% sampling

# Set resource attributes
os.environ["OTEL_RESOURCE_ATTRIBUTES"] = (
    f"service.name={os.environ['OTEL_SERVICE_NAME']},"
    f"service.version={os.environ['OTEL_SERVICE_VERSION']},"
    f"deployment.environment={os.environ['OTEL_ENVIRONMENT']}"
)

def safe_print(text):
    """Print text safely handling Unicode encoding errors."""
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode('ascii', 'replace').decode('ascii'))

safe_print("\n" + "="*80)
safe_print("TESTING PIPELINE WITH OPENTELEMETRY")
safe_print("="*80)
safe_print(f"Document: {document_path}")
safe_print(f"Service: {os.environ['OTEL_SERVICE_NAME']}")
safe_print(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
safe_print("="*80 + "\n")

# Set up OpenTelemetry configuration
try:
    sys.path.insert(0, str(ROOT_DIR / "contexual_intelligence"))
    from opentelemetry_config import setup_opentelemetry
    setup_opentelemetry(
        service_name=os.environ["OTEL_SERVICE_NAME"],
        traces_exporter=os.environ["OTEL_TRACES_EXPORTER"],
        metrics_exporter=os.environ["OTEL_METRICS_EXPORTER"],
        logs_exporter="none",
        otlp_endpoint=os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317"),
        otlp_protocol=os.environ.get("OTEL_EXPORTER_OTLP_PROTOCOL", "grpc"),
        environment=os.environ.get("OTEL_ENVIRONMENT", "development"),
        enable_console=False
    )
except ImportError:
    # Fallback: environment variables are already set above
    pass

# Build command to run test_any_document.py with OpenTelemetry
# Ensure document_path is absolute and properly formatted
if not os.path.isabs(document_path):
    document_path = str(Path(ROOT_DIR) / document_path)
document_path = os.path.normpath(document_path)

# Verify document exists
if not os.path.exists(document_path):
    safe_print(f"[ERROR] Document not found: {document_path}")
    sys.exit(1)

# Try using opentelemetry-instrument if available, otherwise run directly
# NOTE: opentelemetry-instrument can have issues with paths containing spaces on Windows
# So we'll run directly and let the script handle OpenTelemetry setup
otel_instrument = shutil.which("opentelemetry-instrument")

# For now, run directly - OpenTelemetry is already configured above
# This avoids issues with opentelemetry-instrument and path handling
safe_print("[INFO] Running test_any_document.py directly (OpenTelemetry already configured)")
cmd = [str(VENV_PYTHON), "test_any_document.py", document_path]

# Track timing from log output
stage_timings = {}
current_stage = None
start_time = datetime.now()
otel_error_shown = False  # Track if we've already shown OTEL error message

def parse_log_line(line: str) -> Optional[Dict[str, Any]]:
    """Parse log line for timing information."""
    # Match: "COMPLETED: STAGE 1: Document Ingestion (Duration: 5.08s)" or with emoji
    # Match with or without emoji prefix (emoji in regex is for matching subprocess output, not printed)
    match = re.search(r'(?:[^\s]+\s+)?COMPLETED: STAGE (\d+): (.+?) \(Duration: ([\d.]+)s\)', line)
    if match:
        return {
            "stage_num": match.group(1),
            "stage_name": match.group(2),
            "duration": float(match.group(3))
        }
    
    # Match: "Slow substeps detected:" (with or without emoji)
    if "Slow substeps detected" in line:
        return {"type": "slow_substeps"}
    
    # Match: "- Build graph from document: 31.58s"
    match = re.search(r'      - (.+?): ([\d.]+)s', line)
    if match:
        return {
            "type": "substep",
            "name": match.group(1),
            "duration": float(match.group(2))
        }
    
    # Match: "TOTAL PIPELINE TIME: 39.11s"
    match = re.search(r'TOTAL PIPELINE TIME:\s+([\d.]+)s', line)
    if match:
        return {
            "type": "total",
            "duration": float(match.group(1))
        }
    
    return None

# Run the test and capture output
safe_print("[INFO] Starting pipeline test...\n")
safe_print("-" * 80)

try:
    # Run subprocess and capture output line by line
    # Set encoding to UTF-8 with error handling to prevent UnicodeEncodeError
    # Create environment with UTF-8 encoding for subprocess
    subprocess_env = os.environ.copy()
    # Pass OpenTelemetry environment variables to subprocess
    for key in ['OTEL_SERVICE_NAME', 'OTEL_SERVICE_VERSION', 'OTEL_ENVIRONMENT', 
                'OTEL_TRACES_EXPORTER', 'OTEL_METRICS_EXPORTER', 'OTEL_LOGS_EXPORTER',
                'OTEL_EXPORTER_OTLP_ENDPOINT', 'OTEL_EXPORTER_OTLP_PROTOCOL']:
        if key in os.environ:
            subprocess_env[key] = os.environ[key]
    
    subprocess_env['PYTHONIOENCODING'] = 'utf-8'
    subprocess_env['PYTHONUTF8'] = '1'  # Enable UTF-8 mode in Python 3.7+
    subprocess_env['PYTHONUNBUFFERED'] = '1'  # Unbuffered output
    # Set console code page to UTF-8 for Windows
    if sys.platform == 'win32':
        subprocess_env['PYTHONIOENCODING'] = 'utf-8:replace'
        subprocess_env['PYTHONLEGACYWINDOWSSTDIO'] = '0'
    
    # Use communicate() with timeout to capture all output, including errors
    safe_print(f"[DEBUG] Running command: {' '.join(cmd)}")
    safe_print(f"[DEBUG] Document path: {document_path}")
    
    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,  # Capture stderr separately
        text=True,
        encoding='utf-8',
        errors='replace',  # Replace Unicode errors with replacement characters
        bufsize=0,  # Unbuffered
        cwd=str(ROOT_DIR),
        env=subprocess_env
    )
    
    slow_substeps = []
    capturing_slow_substeps = False
    total_time = None  # Will be set from log file or calculated from stages
    
    # Process output - use communicate to get all output including errors
    output_lines = []  # Store all output for debugging
    
    # Wait for process and get all output
    return_code = None
    try:
        stdout_data, stderr_data = process.communicate(timeout=3600)  # 1 hour timeout
        return_code = process.returncode  # Get return code after communicate()
        
        # Combine stdout and stderr
        if stdout_data:
            output_lines.extend(stdout_data.splitlines(keepends=True))
        if stderr_data:
            # Add stderr lines with prefix
            for line in stderr_data.splitlines(keepends=True):
                output_lines.append(f"[STDERR] {line}")
        
        # Process all collected lines (they're already decoded from communicate())
        # Create a copy for processing to avoid modifying the list we're iterating
        processed_lines = []
        for line in output_lines:
            # Handle encoding issues when reading from subprocess
            if not line:
                continue
            try:
                # Ensure line is properly decoded (should already be decoded from communicate())
                if isinstance(line, bytes):
                    line = line.decode('utf-8', errors='replace')
                processed_lines.append(line)  # Keep original for debugging
            except Exception as e:
                # Skip lines that can't be decoded
                processed_lines.append(f"[ENCODING ERROR] {e}\n")
                continue
        
        # Now process the lines for display
        for line in processed_lines:
            
            # Filter out debug noise and internal logging
            try:
                line_stripped = line.strip()
            except:
                continue
            
            # Always show errors and tracebacks (but check case-insensitive)
            line_lower = line_stripped.lower()
            if any(keyword in line_lower for keyword in ["traceback", "error", "exception", "failed", "cannot", "can't", "missing", "not found", "import", "unicodeencodeerror"]):
                # Don't filter these - always show
                safe_print(line.rstrip())
                continue
            
            # Skip debug/internal messages
            if any(skip in line_stripped for skip in [
                "self.logger.", "Message:", "logger.info(f", "logger.debug(f",
                "logger.warning(f", "logger.error(f", "with timer.substep_timer",
                "DEBUG    | neo4j.io", "DEBUG    | neo4j.pool", "DEBUG    | neo4j |",
                "DEBUG    | httpcore", "DEBUG    | openai._base_client",
                "DEBUG    | httpx", "DEBUG    | pdfminer"
            ]):
                continue
            
            # Show stage completions prominently
            if "COMPLETED: STAGE" in line_stripped or " COMPLETED: STAGE" in line_stripped:
                safe_print(f"\n{line_stripped}")
                parsed = parse_log_line(line_stripped)
                if parsed:
                    stage_timings[parsed["stage_num"]] = {
                        "name": parsed["stage_name"],
                        "duration": parsed["duration"]
                    }
            
            # Show slow substeps
            elif "Slow substeps detected" in line_stripped or "  Slow substeps detected" in line_stripped:
                capturing_slow_substeps = True
                safe_print(f"\n{line_stripped}")
            
            elif capturing_slow_substeps and line_stripped.startswith("-"):
                safe_print(line_stripped)
                parsed = parse_log_line(line_stripped)
                if parsed and parsed.get("type") == "substep":
                    slow_substeps.append(parsed)
            
            elif "TOTAL PIPELINE TIME" in line_stripped:
                safe_print(f"\n{line_stripped}")
                parsed = parse_log_line(line_stripped)
                if parsed:
                    total_time = parsed["duration"]
            
            # Show other important info (filtered)
            elif any(keyword in line_stripped for keyword in [
            "STARTING: STAGE", " STARTING: STAGE", "Graph built successfully", "Nodes created:",
            "Edges created:", "Decision Atoms:", "Extracted", "Decision Atoms from clause",
            "Pipeline test completed", "PHASE 1 Complete", "PHASE 2 Complete"
            ]) and not any(skip in line_stripped for skip in ["DEBUG", "self.", "Message:"]):
                # Only show INFO level messages, not DEBUG
                if "| INFO" in line_stripped or "| WARNING" in line_stripped or "COMPLETED" in line_stripped or "STARTING" in line_stripped:
                    safe_print(line_stripped)
            
            # Show errors prominently (but filter out OpenTelemetry export errors - they're non-critical)
            elif ("ERROR" in line_stripped or "Traceback" in line_stripped or "IndentationError" in line_stripped or "SyntaxError" in line_stripped or "ImportError" in line_stripped) and "DEBUG" not in line_stripped:
                # Filter out OTEL export errors - they're non-critical and don't affect test execution
                if "Failed to export traces" in line_stripped or "StatusCode.UNAVAILABLE" in line_stripped:
                    # Only show once, not repeatedly
                    if not otel_error_shown:
                        if not jaeger_available:
                            safe_print("[WARN] Note: OpenTelemetry traces cannot be exported (Jaeger not available)")
                            safe_print("   Test will continue normally. To enable tracing: docker compose -f docker-compose.jaeger.yml up -d")
                        otel_error_shown = True
                    continue  # Skip these errors - they don't affect test execution
                safe_print(f"\n[ERROR] {line_stripped}")
    except subprocess.TimeoutExpired:
        safe_print("[ERROR] Process timed out after 1 hour")
        process.kill()
        return_code = -1
    except (UnicodeDecodeError, UnicodeEncodeError) as e:
        # Handle encoding errors when reading subprocess output
        safe_print(f"[WARN] Encoding error reading subprocess output: {type(e).__name__}")
        safe_print("[INFO] Continuing with available output...")
        return_code = process.returncode if process.returncode is not None else -1
    except Exception as e:
        # Log but don't crash on other errors
        safe_print(f"[WARN] Error reading subprocess output: {type(e).__name__}: {str(e)[:100]}")
        return_code = process.returncode if process.returncode is not None else -1
    
    # Ensure we have a return code
    if return_code is None:
        return_code = process.returncode if process.returncode is not None else -1
    
    if return_code != 0:
        safe_print(f"\n[ERROR] Test failed with exit code: {return_code}")
        safe_print(f"Command executed: {' '.join(cmd)}")
        safe_print(f"Working directory: {ROOT_DIR}")
        
        # Show last 50 lines of output for debugging
        if 'output_lines' in locals() and output_lines:
            safe_print(f"\nLast 50 lines of output (total {len(output_lines)} lines captured):")
            safe_print("-" * 80)
            for line in output_lines[-50:]:
                try:
                    safe_print(line.rstrip())
                except:
                    pass
        else:
            safe_print("\n[WARN] No output was captured. This might indicate:")
            safe_print("   - The process failed to start")
            safe_print("   - The script file doesn't exist")
            safe_print("   - There was an import error")
            # Check if test_any_document.py exists
            test_script = ROOT_DIR / "test_any_document.py"
            if not test_script.exists():
                safe_print(f"   - test_any_document.py not found at: {test_script}")
            else:
                safe_print(f"   - test_any_document.py exists at: {test_script}")
        sys.exit(return_code)
    
    # Find log file and parse it for accurate timing data
    log_files = sorted((ROOT_DIR / "contexual_intelligence" / "output").glob("test_pipeline_*.log"), reverse=True)
    latest_log = None
    if log_files:
        latest_log = log_files[0]
        # Verify the log file is recent (created within last 5 minutes)
        log_age = (datetime.now().timestamp() - latest_log.stat().st_mtime) / 60
        if log_age > 5:
            safe_print(f"\n[WARN] Warning: Latest log file is {log_age:.1f} minutes old. This may be from a previous run.")
            safe_print(f"   Log file: {latest_log.name}")
            safe_print(f"   If the test just ran, a new log file should have been created.")
    else:
        safe_print(f"\n[WARN] Warning: No log files found in {ROOT_DIR / 'contexual_intelligence' / 'output'}")
        safe_print(f"   The test may not have created a log file, or it failed silently.")
        # Parse log file for accurate timing data (read line by line to handle large files)
        try:
            with open(latest_log, 'r', encoding='utf-8', errors='ignore') as f:
                # Read last 10000 lines to find timing info (avoids reading entire huge file)
                lines = []
                try:
                    # Try to read last N lines efficiently
                    f.seek(0, 2)  # Seek to end
                    file_size = f.tell()
                    # Read last 2MB of file (should contain all timing info)
                    read_size = min(2 * 1024 * 1024, file_size)
                    f.seek(max(0, file_size - read_size))
                    lines = f.readlines()
                except:
                    # Fallback: read entire file if seek fails
                    f.seek(0)
                    lines = f.readlines()
                
                # Parse from beginning to end to capture all stages in order
                for line in lines:
                    parsed = parse_log_line(line)
                    if parsed and "stage_num" in parsed:
                        # Update stage timing (will overwrite if duplicate, keeping last occurrence)
                        stage_timings[parsed["stage_num"]] = {
                            "name": parsed["stage_name"],
                            "duration": parsed["duration"]
                        }
                    elif parsed and parsed.get("type") == "substep":
                        # Add to slow_substeps if not already present (check by name)
                        if not any(s.get("name") == parsed.get("name") for s in slow_substeps):
                            slow_substeps.append(parsed)
                    elif parsed and parsed.get("type") == "total":
                        total_time = parsed["duration"]
        except Exception as e:
            safe_print(f"[WARN] Could not parse log file: {e}")
    
    # Print summary
    end_time = datetime.now()
    script_elapsed = (end_time - start_time).total_seconds()  # Script execution time (includes overhead)
    
    safe_print("\n" + "="*80)
    safe_print("PIPELINE PERFORMANCE SUMMARY")
    safe_print("="*80)
    
    # Calculate actual pipeline time from stage timings or log file
    if stage_timings:
        total_duration = sum(s["duration"] for s in stage_timings.values())
        # Use total_time from log if available (more accurate), otherwise use sum of stages
        actual_pipeline_time = total_time if total_time is not None else total_duration
        
        safe_print("\nSTAGE TIMING BREAKDOWN:")
        safe_print("-" * 80)
        for stage_num in sorted(stage_timings.keys()):
            stage = stage_timings[stage_num]
            duration = stage["duration"]
            percentage = (duration / actual_pipeline_time * 100) if actual_pipeline_time > 0 else 0
            bar_length = int(percentage / 2)  # Scale to 50 chars max
            bar = "█" * bar_length
            safe_print(f"  Stage {stage_num:2s} - {stage['name']:40s} {duration:7.2f}s ({percentage:5.1f}%) {bar}")
        safe_print("-" * 80)
        safe_print(f"  {'TOTAL':45s} {actual_pipeline_time:7.2f}s (100.0%)")
    else:
        # Fallback if no stage timings found
        actual_pipeline_time = total_time if total_time is not None else script_elapsed
    
    if slow_substeps:
        safe_print("\nSLOWEST OPERATIONS:")
        safe_print("-" * 80)
        for i, substep in enumerate(slow_substeps[:10], 1):
            safe_print(f"  {i:2d}. {substep['name']:50s} {substep['duration']:7.2f}s")
    
    safe_print("\n" + "="*80)
    safe_print("[OK] Pipeline test completed successfully!")
    safe_print(f"Total pipeline time: {actual_pipeline_time:.2f}s")
    if script_elapsed > actual_pipeline_time * 1.1:  # Show script overhead if significant
        overhead = script_elapsed - actual_pipeline_time
        safe_print(f"[INFO] Script overhead: {overhead:.2f}s (total script time: {script_elapsed:.2f}s)")
        safe_print("="*80 + "\n")
    
    if latest_log:
        safe_print(f"[INFO] Detailed log saved to: {latest_log}")
        safe_print(f"[INFO] Run 'python analyze_otel_traces.py --log-file \"{latest_log}\"' for detailed analysis\n")

except KeyboardInterrupt:
    safe_print("\n\n[STOP] Test interrupted by user")
    sys.exit(1)
except Exception as e:
    safe_print(f"\n[ERROR] Error running test: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

