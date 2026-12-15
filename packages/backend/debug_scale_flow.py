#!/usr/bin/env python3
"""
Debug script to trace scale value through the entire flow
Run this to see exactly what happens to the scale parameter
"""

import sys
from pathlib import Path
from uuid import uuid4

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from src.processors.base import ImageUpscaleConfig

print("=" * 80)
print("SCALE VALUE TRACING DEBUG SCRIPT")
print("=" * 80)

# Simulate what happens in the backend

print("\n[1] FRONTEND SENDS")
frontend_scale_str = "2x"
print(f"    scale (from UI): {repr(frontend_scale_str)}")

print("\n[2] API RECEIVES (Form parameter)")
api_scale = int(frontend_scale_str.replace('x', ''))
print(f"    scale (after replace): {repr(api_scale)}")
print(f"    type: {type(api_scale).__name__}")

print("\n[3] JOB CREATION - Config stored in DB")
job_config = {
    "scale": api_scale,
    "denoise_strength": 0.5,
    "sharpening": 0.0,
    "output_format": "png",
}
print(f"    job.config: {job_config}")
print(f"    job.config['scale']: {job_config.get('scale', 'NOT FOUND')}")

print("\n[4] WORKERS - Config read from DB")
scale_from_config = job_config.get('scale', 4)
print(f"    scale_from_config: {scale_from_config}")
print(f"    type: {type(scale_from_config).__name__}")

print("\n[5] WORKERS - ImageUpscaleConfig created")
try:
    config = ImageUpscaleConfig(
        scale_factor=scale_from_config,
        denoise_strength=job_config.get('denoise_strength', 0.0),
        sharpening=job_config.get('sharpening', 0.0)
    )
    print(f"    ✅ ImageUpscaleConfig created successfully")
    print(f"    config.scale_factor: {config.scale_factor}")
    print(f"    type: {type(config.scale_factor).__name__}")
except Exception as e:
    print(f"    ❌ ERROR creating config: {e}")
    sys.exit(1)

print("\n[6] UPSCALER - Config passed to upscale()")
print(f"    config.scale_factor being sent: {config.scale_factor}")

print("\n[7] UPSCALE SCRIPT - Command line args")
cmd_scale = str(config.scale_factor)
print(f"    --scale {cmd_scale}")

print("\n" + "=" * 80)
print("VERIFICATION")
print("=" * 80)

print(f"\nExpected scale at each step: 2")
print(f"Actual scale at each step:")
print(f"  1. Frontend: {frontend_scale_str} ✓")
print(f"  2. API: {api_scale} {'✓' if api_scale == 2 else '❌'}")
print(f"  3. Config: {job_config['scale']} {'✓' if job_config['scale'] == 2 else '❌'}")
print(f"  4. From DB: {scale_from_config} {'✓' if scale_from_config == 2 else '❌'}")
print(f"  5. ImageUpscaleConfig: {config.scale_factor} {'✓' if config.scale_factor == 2 else '❌'}")
print(f"  6. Script arg: {cmd_scale} {'✓' if int(cmd_scale) == 2 else '❌'}")

if api_scale == 2 and config.scale_factor == 2:
    print("\n✅ SCALE VALUE IS CORRECT THROUGH THE CHAIN")
    print("   If output is still wrong, the bug is in the upscale script itself!")
else:
    print("\n❌ SCALE VALUE IS LOST/CHANGED SOMEWHERE")
    print("   BUG FOUND IN THE CHAIN!")

print("\n" + "=" * 80)
