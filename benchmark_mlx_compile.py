import argparse
import time
import numpy as np
import mlx.core as mx

from realesrgan_mlx.pipeline_mlx import make_upsampler


parser = argparse.ArgumentParser()
parser.add_argument("--height", type=int, default=1080)
parser.add_argument("--width", type=int, default=1920)
parser.add_argument("--runs", type=int, default=3)
args = parser.parse_args()

print("MLX version: 0.32.4")
print(f"Input frame: {args.width}x{args.height}")
print("Loading Real-ESRGAN model...")

upsampler = make_upsampler(
    variant="realesr-general-x4v3",
    denoise_strength=0.5,
    tile=0,
    pre_pad=10,
)

# Simulate the current pipeline's float32 input and reflection padding.
rng = np.random.default_rng(42)
frame = rng.random(
    (1, args.height + 20, args.width + 20, 3),
    dtype=np.float32,
)
x = mx.array(frame)

def infer_normal(x):
    y = upsampler.model(x)
    mx.eval(y)
    return np.array(y)

def timed_runs(fn, count):
    results = []
    output = None

    for i in range(count):
        start = time.perf_counter()
        output = fn(x)
        elapsed = time.perf_counter() - start
        results.append(elapsed)
        print(f"  Run {i + 1}: {elapsed:.3f}s")

    return results, output

print("\n[1/2] Normal inference")
normal_times, normal_output = timed_runs(
    infer_normal, args.runs
)

print("\n[2/2] Compiling model...")
compile_start = time.perf_counter()

compiled_model = mx.compile(
    lambda input_array: upsampler.model(input_array)
)

try:
    compiled_output = compiled_model(x)
    mx.eval(compiled_output)
    compile_elapsed = time.perf_counter() - compile_start
    print(f"Compilation + first execution: {compile_elapsed:.3f}s")

    print("\nCompiled inference")
    compiled_times, compiled_output = timed_runs(
        lambda input_array: (
            mx.eval(y := compiled_model(input_array)),
            np.array(y),
        )[1],
        args.runs,
    )

    max_diff = np.max(
        np.abs(normal_output - compiled_output)
    )
    mean_diff = np.mean(
        np.abs(normal_output - compiled_output)
    )

    normal_avg = np.mean(normal_times)
    compiled_avg = np.mean(compiled_times)

    print("\n========== RESULTS ==========")
    print(f"Normal average:   {normal_avg:.3f}s/frame")
    print(f"Compiled average: {compiled_avg:.3f}s/frame")
    print(f"Speed improvement: {normal_avg / compiled_avg:.2f}x")
    print(f"Maximum output difference: {max_diff:.8f}")
    print(f"Mean output difference:    {mean_diff:.8f}")
    print("=============================")

except Exception:
    print("\nCompilation failed. Your normal inference path is unchanged.")
    raise
