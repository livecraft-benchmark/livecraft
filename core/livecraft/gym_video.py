"""Host-only episode recording: one video frame and one action record per game tick."""
import json
from pathlib import Path


class EpisodeRecorder:
    """Stream frames to MP4 as they arrive, so long realtime episodes stay out of RAM.

    The video plays at game speed (fps == tick_rate). Ticks without an agent
    action (realtime no-ops while the agent thinks) are recorded with no keys.
    """
    def __init__(self, directory, episode_id, fps, container_options=None):
        import av
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        self.video_path = directory / f"{episode_id}.mp4"
        self.actions_path = directory / f"{episode_id}.actions.jsonl"
        self._container = av.open(str(self.video_path), mode="w", options=container_options)
        self._actions = self.actions_path.open("w", buffering=1)  # line-buffered: tail -f while running
        self._fps = fps
        self._stream = None
        self.frames = 0

    def write(self, frame, tick, action=None):
        import av
        if self._stream is None:
            self._stream = self._container.add_stream("libx264", rate=round(self._fps))
            # yuv420p requires even dimensions; drop a trailing odd row/column.
            self._stream.height, self._stream.width = frame.shape[0] & ~1, frame.shape[1] & ~1
            self._stream.pix_fmt = "yuv420p"
        frame = frame[:self._stream.height, :self._stream.width]
        for packet in self._stream.encode(av.VideoFrame.from_ndarray(frame, format="rgb24")):
            self._container.mux(packet)
        record = {"tick": tick, "agent": action is not None}
        if action is not None:
            record["keys"] = [k for k, v in action.items()
                              if k not in {"camera", "dwheel", "frames", "cursor"} and v]
            record["camera"] = [float(x) for x in action["camera"]]
            if "cursor" in action and min(action["cursor"]) >= 0:
                record["cursor"] = [float(x) for x in action["cursor"]]
            record["dwheel"] = float(action["dwheel"][0])
        self._actions.write(json.dumps(record) + "\n")
        self.frames += 1

    def close(self):
        try:
            if self._stream is not None:
                for packet in self._stream.encode():
                    self._container.mux(packet)
        finally:
            self._container.close()
            self._actions.close()
