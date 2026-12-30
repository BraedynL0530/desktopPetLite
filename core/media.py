import os
import shutil
import stat
import subprocess
import sys
import webbrowser
from urllib.parse import urlparse

from core.workspace import resolve_workspace_path


VIDEO_EXTENSIONS = {".avi", ".m4v", ".mkv", ".mov", ".mp4", ".webm"}
VIDEO_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "youtu.be",
    "m.youtube.com",
    "vimeo.com",
    "www.vimeo.com",
    "player.vimeo.com",
}


def open_video(target: str, workspace_root: str) -> str:
    target = (target or "").strip()
    if not target:
        raise ValueError("Provide a project-relative video path or a YouTube/Vimeo HTTPS URL.")

    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc:
        if (
            parsed.scheme != "https"
            or parsed.hostname not in VIDEO_HOSTS
            or parsed.username
            or parsed.password
        ):
            raise ValueError("Only HTTPS YouTube and Vimeo video links are allowed.")
        if not webbrowser.open(target):
            raise RuntimeError("Could not open the video link in a browser.")
        return "Opened the video link in your browser."

    if os.path.isabs(target):
        raise ValueError("Local video paths must be relative to the selected project.")
    video_path = resolve_workspace_path(workspace_root, target)
    current = os.path.realpath(workspace_root)
    for part in target.replace("\\", "/").split("/"):
        current = os.path.join(current, part)
        if os.path.islink(current) or getattr(os.path, "isjunction", lambda _path: False)(current):
            raise ValueError("Refusing to open a linked video path.")
    if os.path.splitext(video_path)[1].lower() not in VIDEO_EXTENSIONS:
        raise ValueError("That file type is not allowed as a video.")
    details = os.stat(video_path, follow_symlinks=False)
    if not stat.S_ISREG(details.st_mode) or details.st_nlink != 1:
        raise ValueError("Refusing to open a linked or non-regular file.")

    if sys.platform == "win32":
        os.startfile(video_path)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", video_path], close_fds=True, start_new_session=True)
    else:
        opener = shutil.which("xdg-open")
        if not opener:
            raise RuntimeError("xdg-open is not installed.")
        subprocess.Popen(
            [opener, video_path], close_fds=True, start_new_session=True
        )
    return f"Opened {os.path.basename(video_path)} in your default video player."
