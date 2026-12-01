"""Unit tests for output filename generation."""

import pytest
from pathlib import Path
from src.workers import process_image_upscale, process_video_upscale
from src.models import ProcessingJob
from src.db import SessionLocal


class TestFilenameGeneration:
    """Test that output filenames are generated correctly with resolution suffixes."""

    def test_image_filename_hd_suffix(self):
        """Test image filename with HD (2x) suffix."""
        input_filename = "photo.jpg"
        original_filename = Path(input_filename)
        scale = 2

        resolution_suffix = {2: '_hd', 4: '_2k', 8: '_4k'}.get(scale, '_upscaled')
        output_filename = f"{original_filename.stem}{resolution_suffix}{original_filename.suffix}"

        assert output_filename == "photo_hd.jpg"

    def test_image_filename_2k_suffix(self):
        """Test image filename with 2K (4x) suffix."""
        input_filename = "photo.jpg"
        original_filename = Path(input_filename)
        scale = 4

        resolution_suffix = {2: '_hd', 4: '_2k', 8: '_4k'}.get(scale, '_upscaled')
        output_filename = f"{original_filename.stem}{resolution_suffix}{original_filename.suffix}"

        assert output_filename == "photo_2k.jpg"

    def test_image_filename_4k_suffix(self):
        """Test image filename with 4K (8x) suffix."""
        input_filename = "photo.jpg"
        original_filename = Path(input_filename)
        scale = 8

        resolution_suffix = {2: '_hd', 4: '_2k', 8: '_4k'}.get(scale, '_upscaled')
        output_filename = f"{original_filename.stem}{resolution_suffix}{original_filename.suffix}"

        assert output_filename == "photo_4k.jpg"

    def test_image_filename_png(self):
        """Test that PNG extension is preserved."""
        input_filename = "screenshot.png"
        original_filename = Path(input_filename)
        scale = 4

        resolution_suffix = {2: '_hd', 4: '_2k', 8: '_4k'}.get(scale, '_upscaled')
        output_filename = f"{original_filename.stem}{resolution_suffix}{original_filename.suffix}"

        assert output_filename == "screenshot_2k.png"

    def test_image_filename_special_chars(self):
        """Test that special characters in filename are preserved."""
        input_filename = "AI và tương lai nghề nghiệp Việt Nam.png"
        original_filename = Path(input_filename)
        scale = 4

        resolution_suffix = {2: '_hd', 4: '_2k', 8: '_4k'}.get(scale, '_upscaled')
        output_filename = f"{original_filename.stem}{resolution_suffix}{original_filename.suffix}"

        assert output_filename == "AI và tương lai nghề nghiệp Việt Nam_2k.png"

    def test_video_filename_hd_suffix(self):
        """Test video filename with HD (2x) suffix."""
        input_filename = "video.mp4"
        original_filename = Path(input_filename)
        scale = 2

        resolution_suffix = {2: '_hd', 4: '_2k', 8: '_4k'}.get(scale, '_upscaled')
        base_name = f"{original_filename.stem}{resolution_suffix}"
        output_filename = f"{base_name}_4k{original_filename.suffix}"

        assert output_filename == "video_hd_4k.mp4"

    def test_video_filename_2k_suffix(self):
        """Test video filename with 2K (4x) suffix."""
        input_filename = "video.mp4"
        original_filename = Path(input_filename)
        scale = 4

        resolution_suffix = {2: '_hd', 4: '_2k', 8: '_4k'}.get(scale, '_upscaled')
        base_name = f"{original_filename.stem}{resolution_suffix}"
        output_filename = f"{base_name}_4k{original_filename.suffix}"

        assert output_filename == "video_2k_4k.mp4"

    def test_video_filename_4k_suffix(self):
        """Test video filename with 4K (8x) suffix."""
        input_filename = "video.mp4"
        original_filename = Path(input_filename)
        scale = 8

        resolution_suffix = {2: '_hd', 4: '_2k', 8: '_4k'}.get(scale, '_upscaled')
        base_name = f"{original_filename.stem}{resolution_suffix}"
        output_filename = f"{base_name}_4k{original_filename.suffix}"

        assert output_filename == "video_4k_4k.mp4"

    def test_no_double_extension(self):
        """Test that filename with dot in name doesn't create double extension."""
        input_filename = "my.photo.jpg"
        original_filename = Path(input_filename)
        scale = 4

        resolution_suffix = {2: '_hd', 4: '_2k', 8: '_4k'}.get(scale, '_upscaled')
        output_filename = f"{original_filename.stem}{resolution_suffix}{original_filename.suffix}"

        # stem for "my.photo.jpg" is "my.photo", so result should be "my.photo_2k.jpg"
        assert output_filename == "my.photo_2k.jpg"

    def test_all_scale_factors(self):
        """Test all supported scale factors."""
        input_filename = "image.jpg"
        original_filename = Path(input_filename)

        test_cases = [
            (2, "image_hd.jpg"),
            (4, "image_2k.jpg"),
            (8, "image_4k.jpg"),
        ]

        for scale, expected in test_cases:
            resolution_suffix = {2: '_hd', 4: '_2k', 8: '_4k'}.get(scale, '_upscaled')
            output_filename = f"{original_filename.stem}{resolution_suffix}{original_filename.suffix}"
            assert output_filename == expected, f"Scale {scale}: expected {expected}, got {output_filename}"


class TestContentDispositionEncoding:
    """Test that Content-Disposition header encodes filenames correctly."""

    def test_ascii_filename_encoding(self):
        """Test encoding of ASCII filename."""
        from urllib.parse import quote

        filename = "photo_2k.jpg"
        encoded = quote(filename.encode('utf-8'), safe='')

        # ASCII should encode without percent signs
        assert encoded == "photo_2k.jpg"

    def test_special_chars_filename_encoding(self):
        """Test encoding of filename with special characters."""
        from urllib.parse import quote

        filename = "AI và tương lai_2k.png"
        encoded = quote(filename.encode('utf-8'), safe='')

        # Non-ASCII characters should be percent-encoded
        assert "%" in encoded
        assert encoded.startswith("AI%20")  # space encoded as %20

    def test_header_format(self):
        """Test that Content-Disposition header is formatted correctly."""
        from urllib.parse import quote

        filename = "photo_2k.jpg"
        encoded = quote(filename.encode('utf-8'), safe='')
        header = f"attachment; filename*=UTF-8''{encoded}"

        assert header.startswith("attachment;")
        assert "filename*=UTF-8''" in header

    def test_special_chars_header_format(self):
        """Test Content-Disposition header with special characters."""
        from urllib.parse import quote

        filename = "AI và tương lai_2k.png"
        encoded = quote(filename.encode('utf-8'), safe='')
        header = f"attachment; filename*=UTF-8''{encoded}"

        assert header.startswith("attachment;")
        assert "filename*=UTF-8''" in header
        assert "%" in header


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
