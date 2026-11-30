"""Bounded, silent local MP4 playback for the Tk launcher background."""
import logging
import queue
import threading
import time
import tkinter as tk


class _Decoder:
    def __init__(self, path, compose):
        self.path=path;self.compose=compose
        self.frames=queue.Queue(maxsize=1)
        self.stop_event=threading.Event();self.active=threading.Event()
        self.error=None;self.loops=0

    def _decode(self):
        try:
            import av
            with av.open(str(self.path)) as container:
                stream=container.streams.video[0]
                stream.codec_context.thread_count=2
                rate=float(stream.average_rate or 30)
                while not self.stop_event.is_set():
                    origin=time.monotonic();first=None;count=0
                    for count,frame in enumerate(container.decode(video=0),1):
                        if self.stop_event.is_set():return
                        if not self.active.is_set():
                            paused=time.monotonic()
                            while not self.active.is_set():
                                if self.stop_event.wait(0.05):return
                            origin+=time.monotonic()-paused
                        stamp=float(frame.time) if frame.time is not None else (count-1)/rate
                        if first is None:first=stamp
                        deadline=origin+max(0.0,stamp-first)
                        if self.stop_event.wait(max(0.0,deadline-time.monotonic())):return
                        # Skip frames when the UI was busy; never grow a backlog.
                        if time.monotonic()-deadline>0.15:continue
                        image=self.compose(frame.to_image())
                        try:self.frames.put_nowait(image)
                        except queue.Full:
                            try:self.frames.get_nowait()
                            except queue.Empty:pass
                            try:self.frames.put_nowait(image)
                            except queue.Full:pass
                    if not count:raise ValueError('No video frames')
                    self.loops+=1
                    container.seek(0,stream=stream)
        except Exception as error:
            self.error=type(error).__name__
            logging.getLogger(__name__).warning('Launcher video unavailable: %s',self.error)



class VideoBackground:
    def __init__(self, window, path, compose, present, is_active, on_error=None):
        self.window=window
        self.present=present;self.is_active=is_active;self.on_error=on_error
        self.decoder=_Decoder(path,compose)
        self.frames=self.decoder.frames;self.stop_event=self.decoder.stop_event;self.active=self.decoder.active
        self.thread=None;self.job=None;self.closed=False;self.presented=0
        window.bind('<Destroy>',self._destroyed,add='+')

    @property
    def error(self):return self.decoder.error

    @property
    def loops(self):return self.decoder.loops

    def start(self):
        if self.closed or self.thread is not None:return
        self.thread=threading.Thread(target=self.decoder._decode,name='launcher-background',daemon=True)
        self.thread.start();self._tick()

    def _tick(self):
        self.job=None
        if self.closed:return
        enabled=bool(self.is_active())
        if enabled:self.active.set()
        else:self.active.clear()
        if self.error is not None:
            self.active.clear()
            if self.on_error:self.on_error()
            return
        if enabled:
            try:frame=self.frames.get_nowait()
            except queue.Empty:pass
            else:self.present(frame);self.presented+=1
        self.job=self.window.after(30 if enabled else 150,self._tick)

    def _destroyed(self,event):
        if event.widget is self.window:self.close()

    def close(self):
        if self.closed:return
        self.closed=True;self.stop_event.set();self.active.set()
        if self.job:
            try:self.window.after_cancel(self.job)
            except tk.TclError:pass
        self.job=None
        # FFmpeg may still be inside a native read/decode call. The daemon owns
        # only the decoder/PIL state, never Tk objects; do not join it on the UI
        # thread or a stalled codec can strand an unresponsive blank window.
        self.present=None;self.is_active=None;self.on_error=None
        while not self.frames.empty():
            try:self.frames.get_nowait()
            except queue.Empty:break
