"""Hugging Face Spaces ZeroGPU support, without making it a hard dependency.

The `spaces` package only exists on a ZeroGPU Space. Everywhere else (this
dev machine, Docker, a plain GPU/CPU host) it isn't installed, so `gpu()`
degrades to a no-op decorator and the exact same code path runs unchanged.
"""
try:
    import spaces

    def gpu(duration: int = 60):
        return spaces.GPU(duration=duration)

except ImportError:

    def gpu(duration: int = 60):
        return lambda fn: fn
