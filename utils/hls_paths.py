import os


HLS_DIR_ENV = "IPTV_API_HLS_DIR"


def resolve_hls_paths(default_dir: str) -> tuple[str, str]:
    """Return the HLS directory and its nginx root, honoring IPTV_API_HLS_DIR."""
    configured = os.environ.get(HLS_DIR_ENV, "").strip()
    hls_dir = os.path.abspath(os.path.expanduser(configured or default_dir))
    return hls_dir, os.path.dirname(hls_dir)
