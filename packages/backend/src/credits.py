"""Credit/token calculation for upscaling jobs."""

# No processor implements face enhancement yet (issue #9), so the option is
# hidden in the apps and never charged. Set to True only together with a real
# face-restoration step in the worker.
FACE_ENHANCE_AVAILABLE = False


def calculate_job_credits(
    file_size_mb: float,
    scale: float,
    file_type: str,
    denoise_enabled: bool = False,
    sharpening_enabled: bool = False,
    face_enhance_enabled: bool = False,
) -> float:
    """
    Calculate credits required for an upscaling job.

    Args:
        file_size_mb: File size in megabytes
        scale: Upscaling factor actually applied (output width / source width; 2, 3, 4, 8 unless the 4K cap lowered it)
        file_type: 'image' or 'video'
        denoise_enabled: Whether denoising is enabled
        sharpening_enabled: Whether sharpening is enabled
        face_enhance_enabled: Whether face enhancement is enabled

    Returns:
        Total credits required (float)

    Formula:
        Base(10)
        + FileSize(MB × 0.5)
        + Scale(scale × 2)
        + Denoise(1 if enabled)
        + Sharpening(1 if enabled)
        + FaceEnhance(2 if enabled)
        + FileTypeMultiplier(1.0 for image, 1.5 for video)
    """

    # Base cost
    credits = 10.0

    # File size cost (0.5 credits per MB)
    file_size_cost = file_size_mb * 0.5
    credits += file_size_cost

    # Scale factor cost (2 credits per scale point)
    scale_cost = scale * 2.0
    credits += scale_cost

    # Enhancement costs
    if denoise_enabled:
        credits += 1.0

    if sharpening_enabled:
        credits += 1.0

    if face_enhance_enabled and FACE_ENHANCE_AVAILABLE:
        credits += 2.0

    # File type multiplier (video is more expensive)
    if file_type == "video":
        credits *= 1.5

    # Round to 2 decimal places
    return round(credits, 2)


def format_credits_breakdown(
    file_size_mb: float,
    scale: float,
    file_type: str,
    denoise_enabled: bool = False,
    sharpening_enabled: bool = False,
    face_enhance_enabled: bool = False,
) -> dict:
    """
    Get detailed breakdown of credit calculation.

    Returns:
        dict with 'total' and 'breakdown' (list of items)
    """

    breakdown = []

    # Base cost
    breakdown.append({"item": "Base cost", "credits": 10.0})

    # File size cost
    file_size_cost = round(file_size_mb * 0.5, 2)
    breakdown.append({"item": f"File size ({file_size_mb}MB × 0.5)", "credits": file_size_cost})

    # Scale cost
    scale_cost = round(scale * 2.0, 2)
    breakdown.append({"item": f"Upscaling ({scale:g}× × 2)", "credits": scale_cost})

    # Enhancements
    if denoise_enabled:
        breakdown.append({"item": "Denoising", "credits": 1.0})

    if sharpening_enabled:
        breakdown.append({"item": "Sharpening", "credits": 1.0})

    if face_enhance_enabled and FACE_ENHANCE_AVAILABLE:
        breakdown.append({"item": "Face Enhancement", "credits": 2.0})

    # Calculate subtotal
    subtotal = sum(item["credits"] for item in breakdown)

    # Apply file type multiplier
    multiplier = 1.5 if file_type == "video" else 1.0
    if file_type == "video":
        breakdown.append({"item": "Video multiplier (×1.5)", "credits": round(subtotal * 0.5, 2)})

    total = round(subtotal * multiplier, 2)

    return {
        "total": total,
        "file_type": file_type,
        "breakdown": breakdown,
    }
